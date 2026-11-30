import logging

import pytest

from app import database


class FakeIndexCollection:
    def __init__(self, name: str, fail_first: bool = False):
        self.name = name
        self.fail_first = fail_first
        self.calls = []

    async def create_index(self, keys, **options):
        self.calls.append((keys, options))
        if self.fail_first:
            self.fail_first = False
            raise RuntimeError("mongodb://private-user:private-password@host/private-db")
        return "index_name"


class FakeIndexDatabase:
    def __init__(self, fail_collection: str | None = None):
        self.collections = {
            name: FakeIndexCollection(name, fail_first=name == fail_collection)
            for name in {index.collection for index in database.REQUIRED_INDEXES}
        }

    def __getitem__(self, name: str) -> FakeIndexCollection:
        return self.collections[name]


@pytest.mark.asyncio
async def test_all_required_indexes_are_created_and_reinitialization_is_idempotent():
    db = database.get_db()

    first_status = await database.init_db_indexes()
    first_information = {
        collection: await db[collection].index_information()
        for collection in {index.collection for index in database.REQUIRED_INDEXES}
    }
    second_status = await database.init_db_indexes()
    second_information = {
        collection: await db[collection].index_information()
        for collection in {index.collection for index in database.REQUIRED_INDEXES}
    }

    assert first_status["status"] == "initialized"
    assert second_status["status"] == "initialized"
    assert first_status["required"] == len(database.REQUIRED_INDEXES)
    assert first_status["initialized"] == len(database.REQUIRED_INDEXES)
    assert first_information == second_information

    for index in database.REQUIRED_INDEXES:
        expected_keys = [(index.keys, 1)] if isinstance(index.keys, str) else index.keys
        matches = [
            info for info in second_information[index.collection].values()
            if info.get("key") == expected_keys
        ]
        assert len(matches) == 1, index.identifier
        for option, expected in index.options.items():
            assert matches[0].get(option) == expected, index.identifier


@pytest.mark.asyncio
async def test_one_index_failure_does_not_stop_later_indexes_or_log_sensitive_error(caplog, monkeypatch):
    fake_db = FakeIndexDatabase(fail_collection="accounts")
    monkeypatch.setattr(database, "get_db", lambda: fake_db)
    caplog.set_level(logging.ERROR, logger="german_app.database")

    result = await database.init_db_indexes()

    assert result["status"] == "failed"
    assert result["required"] == len(database.REQUIRED_INDEXES)
    assert result["initialized"] == len(database.REQUIRED_INDEXES) - 1
    assert result["failed"] == 1
    assert result["failures"] == [{"index": "accounts.username_unique", "exception": "RuntimeError"}]
    assert fake_db.collections["sessions"].calls
    assert fake_db.collections["speaking_sessions"].calls
    assert "private-password" not in caplog.text
    assert "private-user" not in caplog.text
    assert "private-db" not in caplog.text
    assert "mongodb://" not in caplog.text


@pytest.mark.asyncio
async def test_index_initialization_retry_clears_previous_failure(monkeypatch):
    fake_db = FakeIndexDatabase(fail_collection="accounts")
    monkeypatch.setattr(database, "get_db", lambda: fake_db)

    first_result = await database.init_db_indexes()
    second_result = await database.init_db_indexes()

    assert first_result["status"] == "failed"
    assert second_result["status"] == "initialized"
    assert second_result["failed"] == 0
    assert second_result["failures"] == []
    expected_accounts_indexes = sum(1 for index in database.REQUIRED_INDEXES if index.collection == "accounts")
    assert len(fake_db.collections["accounts"].calls) == 2 * expected_accounts_indexes
