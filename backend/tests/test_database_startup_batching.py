import asyncio

import pytest

from app import database


class FakeIndexCollection:
    def __init__(self, shared_state, fail_first=False):
        self.shared_state = shared_state
        self.fail_first = fail_first
        self.calls = 0
        self.in_flight = 0
        self.max_in_flight = 0

    async def create_index(self, *_args, **_kwargs):
        self.calls += 1
        self.in_flight += 1
        self.max_in_flight = max(self.max_in_flight, self.in_flight)
        self.shared_state["in_flight"] += 1
        self.shared_state["max_in_flight"] = max(
            self.shared_state["max_in_flight"], self.shared_state["in_flight"],
        )
        try:
            await asyncio.sleep(0.002)
            if self.fail_first:
                self.fail_first = False
                raise RuntimeError("safe failure")
        finally:
            self.in_flight -= 1
            self.shared_state["in_flight"] -= 1


class FakeIndexDatabase:
    def __init__(self):
        self.shared_state = {"in_flight": 0, "max_in_flight": 0}
        self.collections = {
            name: FakeIndexCollection(self.shared_state, fail_first=name == "accounts")
            for name in {index.collection for index in database.REQUIRED_INDEXES}
        }

    def __getitem__(self, name):
        return self.collections[name]


class FakeCursor:
    def __init__(self, documents):
        self.documents = documents

    async def to_list(self, length=None):
        return self.documents


class FakeCurriculumCollection:
    def __init__(self, key):
        self.key = key
        self.documents = []
        self.operations = []
        self.archive_query = None

    def find(self, query, _projection):
        active_ids = query[self.key]["$in"]
        docs = [doc for doc in self.documents if doc[self.key] in active_ids]
        return FakeCursor(docs)

    async def bulk_write(self, operations, ordered=False):
        assert ordered is False
        self.operations.extend(operations)

    async def update_many(self, query, _update):
        self.archive_query = query


class FakeCurriculumDatabase:
    def __init__(self, manifest):
        self.collections = {}
        for name, key, records in (
            ("curriculum_modules", "module_id", manifest["modules"]),
            ("curriculum_topics", "topic_id", manifest["topics"]),
            ("curriculum_lessons", "lesson_id", manifest["lessons"]),
        ):
            collection = FakeCurriculumCollection(key)
            collection.documents = [
                {key: records[0][key], "is_manually_edited": True},
                {key: records[1][key], "is_manually_edited": False},
            ]
            self.collections[name] = collection

    def __getattr__(self, name):
        return self.collections[name]

    def __getitem__(self, name):
        return self.collections[name]


@pytest.mark.asyncio
async def test_index_initialization_runs_across_collections_concurrently_and_isolates_failures(monkeypatch):
    fake_db = FakeIndexDatabase()
    monkeypatch.setattr(database, "get_db", lambda: fake_db)

    result = await database.init_db_indexes()

    assert result["status"] == "failed"
    assert result["required"] == len(database.REQUIRED_INDEXES)
    assert result["initialized"] == len(database.REQUIRED_INDEXES) - 1
    assert result["failed"] == 1
    assert result["failures"] == [{"index": "accounts.username_unique", "exception": "RuntimeError"}]
    assert 1 < fake_db.shared_state["max_in_flight"] <= 10
    assert max(collection.max_in_flight for collection in fake_db.collections.values()) <= 1
    assert sum(collection.calls for collection in fake_db.collections.values()) == len(database.REQUIRED_INDEXES)


@pytest.mark.asyncio
async def test_curriculum_seed_batches_writes_and_preserves_manually_edited_records(monkeypatch):
    from app.data.curriculum_manifest import get_curriculum_manifest

    fake_db = FakeCurriculumDatabase(get_curriculum_manifest())
    monkeypatch.setattr(database, "get_db", lambda: fake_db)

    await database.seed_initial_data_if_empty()

    for collection_name, key in (
        ("curriculum_modules", "module_id"),
        ("curriculum_topics", "topic_id"),
        ("curriculum_lessons", "lesson_id"),
    ):
        collection = fake_db.collections[collection_name]
        assert collection.archive_query is not None
        records_key = {
            "curriculum_modules": "modules",
            "curriculum_topics": "topics",
            "curriculum_lessons": "lessons",
        }[collection_name]
        assert len(collection.operations) == len(get_curriculum_manifest()[records_key]) - 1
        manual_id = collection.documents[0][key]
        assert all(operation._filter[key] != manual_id for operation in collection.operations)
        existing_operation = next(
            operation for operation in collection.operations
            if operation._filter[key] == collection.documents[1][key]
        )
        assert existing_operation._upsert is not True
        assert existing_operation._filter["is_manually_edited"] == {"$ne": True}
