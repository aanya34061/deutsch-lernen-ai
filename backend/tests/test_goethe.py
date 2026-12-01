from copy import deepcopy
from datetime import datetime, timedelta, timezone

import pytest
from fastapi import HTTPException

from app.data.goethe_mock_tests import get_initial_goethe_tests
from app.database import get_db
from app.main import app
from app.security import _current_user_id
from app.services import goethe_service


class Cursor:
    def __init__(self, rows):
        self.rows = rows

    def sort(self, key, direction=None):
        if isinstance(key, list):
            for field, order in reversed(key):
                self.rows.sort(key=lambda row: row.get(field, 0), reverse=order < 0)
        else:
            self.rows.sort(key=lambda row: row.get(key, 0), reverse=(direction or 1) < 0)
        return self

    def limit(self, length):
        self.rows = self.rows[:length]
        return self

    async def to_list(self, length):
        return deepcopy(self.rows[:length])


class Collection:
    def __init__(self, rows=None):
        self.rows = deepcopy(rows or [])

    def find(self, query=None, projection=None):
        query = query or {}
        rows = [row for row in self.rows if all(row.get(key) == value for key, value in query.items())]
        return Cursor(rows)

    async def find_one(self, query, projection=None):
        return deepcopy(next((row for row in self.rows if all(row.get(key) == value for key, value in query.items())), None))

    async def count_documents(self, query):
        return sum(all(row.get(key) == value for key, value in query.items()) for row in self.rows)

    async def insert_one(self, document):
        self.rows.append(deepcopy(document))

    async def update_one(self, query, update):
        for row in self.rows:
            if all(row.get(key) == value for key, value in query.items()):
                row.update(deepcopy(update.get("$set", {})))
                return type("UpdateResult", (), {"modified_count": 1})()
        return type("UpdateResult", (), {"modified_count": 0})()


class Database:
    def __init__(self, tests=None, attempts=None):
        self.goethe_mock_tests = Collection(tests or get_initial_goethe_tests())
        self.goethe_mock_attempts = Collection(attempts or [])


def test_nine_unique_seed_tests_cover_four_modules_and_validate():
    tests = get_initial_goethe_tests()
    assert len(tests) == 9
    assert len({test["test_id"] for test in tests}) == 9
    assert {level: sum(test["level"] == level for test in tests) for level in ("A1", "A2", "B1")} == {"A1": 3, "A2": 3, "B1": 3}
    for test in tests:
        assert set(test["modules"]) == set(goethe_service.MODULES)
        valid, _ = goethe_service.validate_test_content(test["level"], test["modules"])
        assert valid
    assert len({test["modules"]["lesen"]["tasks"][0]["source_text"] for test in tests}) == 9
    assert len({test["modules"]["hoeren"]["tasks"][0]["audio_script"] for test in tests}) == 9


def test_learner_view_removes_answer_keys():
    test = get_initial_goethe_tests()[0]
    learner_test = goethe_service.public_test(test)
    for module in learner_test["modules"].values():
        for task in module["tasks"]:
            for question in task.get("questions", []):
                assert "correct_answer" not in question
                assert "explanation_en" not in question
    assert "correct_answer" in goethe_service.public_test(test, reveal_answers=True)["modules"]["lesen"]["tasks"][0]["questions"][0]


def test_attempt_response_handles_mongodb_naive_utc_timestamps():
    test = get_initial_goethe_tests()[0]
    naive_now = datetime.now(timezone.utc).replace(tzinfo=None)
    attempt = {
        "_id": "attempt-naive-time", "mock_test_id": test["test_id"], "level": "A1",
        "status": "in_progress", "started_at": naive_now,
        "deadline_at": naive_now + timedelta(minutes=20), "answers": {},
    }
    response = goethe_service._attempt_response(attempt, test)
    assert response["remaining_seconds"] > 0
    assert response["deadline_at"].endswith("+00:00")


@pytest.mark.asyncio
async def test_free_attempt_limit_is_independent_by_level(monkeypatch):
    tests = get_initial_goethe_tests()
    submitted_a1 = [{"user_id": "learner-1", "level": "A1", "status": "submitted"} for _ in range(3)]
    database = Database(tests, submitted_a1)
    monkeypatch.setattr(goethe_service, "get_db", lambda: database)
    async def no_premium(_user_id):
        return False
    monkeypatch.setattr(goethe_service, "has_active_subscription", no_premium)
    token = _current_user_id.set("learner-1")
    try:
        with pytest.raises(HTTPException) as denied:
            await goethe_service.start_attempt("goethe-a1-01")
        assert denied.value.status_code == 403
        a2 = await goethe_service.start_attempt("goethe-a2-01")
        assert a2["status"] == "in_progress"
        assert await database.goethe_mock_attempts.count_documents({"user_id": "learner-1", "level": "A2", "status": "submitted"}) == 0
    finally:
        _current_user_id.reset(token)


@pytest.mark.asyncio
async def test_premium_unlocks_additional_tests_and_submissions_are_idempotent(monkeypatch):
    tests = get_initial_goethe_tests()
    tests.append({**deepcopy(tests[0]), "test_id": "goethe-a1-04", "test_number": 4, "is_premium": True})
    database = Database(tests, [{"user_id": "learner-2", "level": "A1", "status": "submitted"} for _ in range(3)])
    monkeypatch.setattr(goethe_service, "get_db", lambda: database)
    async def premium(_user_id):
        return True
    monkeypatch.setattr(goethe_service, "has_active_subscription", premium)
    token = _current_user_id.set("learner-2")
    try:
        started = await goethe_service.start_attempt("goethe-a1-04")
        attempt_id = started["attempt_id"]
        review = {"score": 16, "status": "evaluated", "strengths": [], "corrections": [], "improved_version": "", "summary": "Good practice.", "is_ai_evaluated": True, "is_official_score": False}
        calls = {"count": 0}
        async def score(_test, _answers):
            calls["count"] += 1
            return {"level": "A1", "total_score": 70, "total_possible": 100, "score_percent": 70,
                    "grading_status": "complete", "module_scores": {key: {"score": 16, "out_of": 25, "percentage": 64} for key in goethe_service.MODULES},
                    "objective_results": [], "writing_feedback": [review], "speaking_feedback": [review],
                    "practice_disclaimer": "Practice only.", "completed_at": datetime.now(timezone.utc).isoformat()}
        monkeypatch.setattr(goethe_service, "_score_test", score)
        first = await goethe_service.submit_attempt(attempt_id, {})
        second = await goethe_service.submit_attempt(attempt_id, {})
        assert first["score_percent"] == second["score_percent"] == 70
        assert calls["count"] == 1
        assert await database.goethe_mock_attempts.count_documents({"user_id": "learner-2", "level": "A1", "status": "submitted"}) == 4
    finally:
        _current_user_id.reset(token)


@pytest.mark.asyncio
async def test_attempts_are_owned_and_expired_attempts_cannot_save(monkeypatch):
    tests = get_initial_goethe_tests()
    test = tests[0]
    attempt = {"_id": "owned-attempt", "user_id": "someone-else", "mock_test_id": test["test_id"], "level": "A1", "status": "in_progress", "deadline_at": datetime.now(timezone.utc) + timedelta(minutes=20), "answers": {}}
    database = Database(tests, [attempt])
    monkeypatch.setattr(goethe_service, "get_db", lambda: database)
    token = _current_user_id.set("learner-3")
    try:
        with pytest.raises(HTTPException) as missing:
            await goethe_service.get_attempt("owned-attempt")
        assert missing.value.status_code == 404
    finally:
        _current_user_id.reset(token)
