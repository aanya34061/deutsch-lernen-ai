from pathlib import Path
from datetime import datetime, timedelta, timezone
import hashlib
from bson import ObjectId

import pytest
from httpx import ASGITransport, AsyncClient

from app.config import settings
from app.database import get_db
from app.main import app
from app.services.storage_service import ObjectStorage


@pytest.mark.asyncio
async def test_api_requires_session_and_login_logout(client):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as anonymous:
        response = await anonymous.get("/api/v1/dashboard")
        assert response.status_code == 401

    account = await get_db().accounts.find_one({"username": client.username})
    assert account["password_hash"] != client.password
    assert "password" not in account
    assert account["password_iterations"] >= 310_000

    await client.post("/api/v1/auth/logout")
    assert (await client.get("/api/v1/dashboard")).status_code == 401

    logged_in = await client.post("/api/v1/auth/login", json={
        "username": client.username,
        "password": client.password,
    })
    assert logged_in.status_code == 200
    client.headers["X-CSRF-Token"] = logged_in.json()["csrf_token"]
    assert (await client.get("/api/v1/dashboard")).status_code == 200


@pytest.mark.asyncio
async def test_speaking_transcription_requires_authentication(client):
    client.cookies.clear()
    response = await client.post(
        "/api/v1/practice/speaking/transcribe",
        files={"file": ("sample.webm", b"not-sent-to-provider", "audio/webm")},
    )
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_invalid_and_expired_sessions_are_rejected(client):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as invalid:
        invalid.cookies.set(settings.SESSION_COOKIE_NAME, "not-a-valid-session")
        assert (await invalid.get("/api/v1/dashboard")).status_code == 401

    token = client.cookies.get(settings.SESSION_COOKIE_NAME)
    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    await get_db().sessions.update_one(
        {"token_hash": token_hash},
        {"$set": {"expires_at": datetime.now(timezone.utc) - timedelta(seconds=1)}},
    )
    assert (await client.get("/api/v1/dashboard")).status_code == 401


@pytest.mark.asyncio
async def test_same_origin_api_requests_are_allowed_without_cors_allowlist(client):
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
        headers={"Origin": "http://test"},
    ) as same_origin:
        assert (await same_origin.get("/api/v1/dashboard")).status_code == 401

    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
        headers={"Origin": "https://attacker.invalid"},
    ) as cross_origin:
        assert (await cross_origin.get("/api/v1/dashboard")).status_code == 403


@pytest.mark.asyncio
async def test_learner_records_and_material_files_are_owner_scoped(client):
    # This regression checks per-user isolation inside the premium APIs, so both
    # accounts need valid entitlement to reach the ownership checks.
    await get_db().subscription_access.insert_one({
        "_id": client.user_id, "active": True, "revoked": False,
        "expires_at": datetime.now(timezone.utc) + timedelta(days=30),
    })
    created = await client.post(
        "/api/v1/library/upload",
        files={"file": ("owned.txt", b"Ich lerne Deutsch.", "text/plain")},
    )
    assert created.status_code == 201
    material_id = created.json()["id"]

    own_word = await client.post("/api/v1/vocabulary", json={
        "word": "das Testwort", "meaning_en": "test word", "cefr_level": "A1",
    })
    assert own_word.status_code == 201
    vocab_id = own_word.json()["id"]

    note = await get_db().study_notes.insert_one({
        "user_id": client.user_id,
        "material_id": material_id,
        "is_current": True,
        "markdown": "private note",
        "content": {"introduction": "private"},
    })
    question_id = "private-question"
    await get_db().exercises.insert_one({
        "id": question_id,
        "user_id": client.user_id,
        "is_seeded": False,
        "origin": "ai_generated",
        "question": "Private question",
        "type": "true_false",
        "correct_answer": True,
    })
    completed_lesson = await get_db().progress.insert_one({
        "user_id": client.user_id,
        "is_seeded": False,
        "completed_lessons": ["a1-lesson-1"],
    })
    private_conversation_id = ObjectId()
    await get_db().conversations.insert_one({
        "_id": private_conversation_id,
        "user_id": client.user_id,
        "title": "Private tutor session",
        "cefr_level": "A1",
        "messages": [{"role": "user", "content": "private"}],
        "created_at": "2026-01-01T00:00:00+00:00",
        "updated_at": "2026-01-01T00:00:00+00:00",
    })
    draft_id = ObjectId()
    await get_db().writing_drafts.insert_one({
        "_id": draft_id,
        "user_id": client.user_id,
        "prompt_id": "cross-user-test-prompt",
        "content": "Private draft",
        "updated_at": "2026-01-01T00:00:00+00:00",
    })
    await get_db().writing_submissions.insert_one({
        "user_id": client.user_id,
        "prompt_id": "cross-user-test-prompt",
        "original_text": "Private submission",
        "corrected_text": "Private correction",
        "explanation_en": "Private feedback",
        "timestamp": "2026-01-01T00:00:00+00:00",
    })
    speaking_session_id = "spk_private_cross_user_test"
    await get_db().speaking_sessions.insert_one({
        "session_id": speaking_session_id,
        "user_id": client.user_id,
        "is_seeded": False,
        "messages": [],
        "turn_count": 1,
    })
    await get_db().exercise_attempts.insert_one({
        "user_id": client.user_id,
        "is_seeded": False,
        "exercise_id": "private-attempt",
        "skill": "reading",
        "score": 100,
        "timestamp": "2026-01-01T00:00:00+00:00",
    })
    await get_db().listening_resource_completions.insert_one({
        "user_id": client.user_id,
        "resource_id": "goethe-a1-model-listening",
        "completed_at": "2026-01-01T00:00:00+00:00",
    })
    custom_lesson = await get_db().lessons.insert_one({
        "user_id": client.user_id,
        "title": "Private custom lesson",
        "cefr_level": "A1",
        "topic": "Private",
        "exercises": [],
    })
    await get_db().knowledge_chunks.insert_one({
        "user_id": client.user_id,
        "material_id": material_id,
        "text": "Private RAG content",
        "embedding": [1.0, 0.0],
        "cefr_level": "A1",
    })

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as other:
        credentials = {"username": "other-learner", "password": "Different-Passphrase-7582!"}
        registered = await other.post("/api/v1/auth/register", json={"age_band": "adult", "policy_version": "2026-12-16.preview.2", **credentials})
        assert registered.status_code == 201
        other.headers["X-CSRF-Token"] = registered.json()["csrf_token"]
        await get_db().subscription_access.insert_one({
            "_id": registered.json()["id"], "active": True, "revoked": False,
            "expires_at": datetime.now(timezone.utc) + timedelta(days=30),
        })

        assert (await other.get(f"/api/v1/library/{material_id}")).status_code == 404
        assert (await other.get(f"/api/v1/library/{material_id}/file")).status_code == 404
        assert (await other.patch(f"/api/v1/library/{material_id}", json={"title": "stolen"})).status_code == 404
        assert (await other.delete(f"/api/v1/library/{material_id}")).status_code == 404
        other_vocabulary = (await other.get("/api/v1/vocabulary")).json()
        assert all(item["id"] != vocab_id for item in other_vocabulary)
        assert (await other.patch(f"/api/v1/vocabulary/{vocab_id}", json={"status": "mastered"})).status_code == 404
        assert (await other.get(f"/api/v1/study/notes/{note.inserted_id}")).status_code == 404
        assert (await other.get(f"/api/v1/exercises/{question_id}")).status_code == 404
        assert (await other.get("/api/v1/study/questions")).json() == []
        assert (await other.get(f"/api/v1/tutor/conversations?user_id={client.user_id}")).json() == []
        assert (await other.get(f"/api/v1/tutor/conversations/{private_conversation_id}")).status_code == 404
        assert (await other.delete(f"/api/v1/tutor/conversations/{private_conversation_id}")).status_code == 404
        assert (await other.get("/api/v1/practice/writing/drafts/cross-user-test-prompt")).json() is None
        assert (await other.delete(f"/api/v1/practice/writing/drafts/{draft_id}")).status_code == 404
        assert (await other.get("/api/v1/practice/writing/submissions")).json() == []
        assert (await other.get(f"/api/v1/practice/speaking/sessions/{speaking_session_id}")).status_code == 404
        assert (await other.get(f"/api/v1/lessons/{custom_lesson.inserted_id}")).status_code == 404
        assert (await other.get("/api/v1/lessons")).json()[0]["is_completed"] is False
        assert all(item["completed_at"] is None for item in (await other.get("/api/v1/practice/listening/resources?level=A1")).json())
        assert (await other.get("/api/v1/tutor/index/status")).json()["total_chunks"] == 0
        assert (await other.get("/api/v1/practice/progress")).json()["total_completed"] == 0

    assert (await client.get(f"/api/v1/library/{material_id}")).status_code == 200
    assert (await client.get(f"/api/v1/library/{material_id}/file")).status_code == 200
    assert (await client.get(f"/api/v1/study/notes/{note.inserted_id}")).status_code == 200
    own_vocabulary = (await client.get("/api/v1/vocabulary")).json()
    assert any(item["id"] == vocab_id for item in own_vocabulary)


@pytest.mark.asyncio
async def test_private_object_storage_survives_local_file_removal(monkeypatch, tmp_path):
    objects = {}

    class MemoryS3:
        def upload_file(self, filename, bucket, key, ExtraArgs=None):
            objects[(bucket, key)] = Path(filename).read_bytes()

        def download_file(self, bucket, key, filename):
            Path(filename).write_bytes(objects[(bucket, key)])

        def generate_presigned_url(self, operation, Params, ExpiresIn):
            return f"https://private-storage.invalid/{Params['Key']}?expires={ExpiresIn}"

        def delete_object(self, Bucket, Key):
            objects.pop((Bucket, Key), None)

    monkeypatch.setattr(ObjectStorage, "_client", staticmethod(lambda: MemoryS3()))
    monkeypatch.setattr(settings, "S3_BUCKET", "private-test-bucket")
    monkeypatch.setattr(settings, "S3_ACCESS_KEY_ID", "test-key")
    monkeypatch.setattr(settings, "S3_SECRET_ACCESS_KEY", "test-secret")

    source = tmp_path / "source.txt"
    source.write_bytes(b"durable German study file")
    await ObjectStorage.upload_file(source, "learner/material/source.txt", "source.txt")
    source.unlink()

    restored = await ObjectStorage.download_to_temp("learner/material/source.txt")
    try:
        assert restored.read_bytes() == b"durable German study file"
        signed_url = await ObjectStorage.presigned_download_url("learner/material/source.txt", "source.txt")
        assert "expires=" in signed_url
    finally:
        restored.unlink(missing_ok=True)

    await ObjectStorage.delete_file("learner/material/source.txt")
    assert not objects
