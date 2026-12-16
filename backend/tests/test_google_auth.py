import hashlib
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
from google.auth.exceptions import GoogleAuthError
from httpx import ASGITransport, AsyncClient

from app.config import settings
from app.database import get_db
from app.main import app
from app.rate_limit import category_for
from app.services import google_auth_service


def _configure_google(monkeypatch):
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_ID", "test-google-client-id.apps.googleusercontent.com")
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_SECRET", "test-google-client-secret")
    monkeypatch.setattr(settings, "GOOGLE_REDIRECT_URI", None)
    monkeypatch.setattr(settings, "GOOGLE_ALLOWED_REDIRECT_URIS", "")


async def _start_google_flow(ac: AsyncClient, redirect_to: str = "/") -> tuple[str, str]:
    start = await ac.post(
        "/api/v1/auth/google/start",
        json={"age_band": "adult", "policy_version": "2026-12-16.preview.2", "redirect_to": redirect_to},
        headers={"Origin": "http://test"},
    )
    assert start.status_code == 200
    auth_url = start.json()["authorization_url"]
    parsed = urlsplit(auth_url)
    params = parse_qs(parsed.query)
    assert parsed.scheme == "https"
    assert parsed.netloc == "accounts.google.com"
    assert params["client_id"] == ["test-google-client-id.apps.googleusercontent.com"]
    assert params["code_challenge_method"] == ["S256"]
    assert params["redirect_uri"] == ["http://test/auth/google/callback"]
    return params["state"][0], params["nonce"][0]


def _mock_google_exchange_and_verify(monkeypatch, claims_factory):
    async def fake_exchange(code: str, code_verifier: str, redirect_uri: str) -> str:
        assert code
        assert code_verifier
        assert redirect_uri
        return "mock-google-id-token"

    def fake_verify(raw_id_token: str, _request_adapter, audience: str) -> dict:
        assert raw_id_token == "mock-google-id-token"
        return claims_factory(audience)

    monkeypatch.setattr("app.routers.auth.exchange_google_code", fake_exchange)
    monkeypatch.setattr(
        google_auth_service.google_id_token,
        "verify_oauth2_token",
        fake_verify,
    )


@pytest.mark.asyncio
async def test_google_config_endpoint_reflects_configuration(monkeypatch):
    _configure_google(monkeypatch)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        res = await ac.get("/api/v1/auth/google/config")
        assert res.status_code == 200
        assert res.json() == {
            "enabled": True,
            "client_id": "test-google-client-id.apps.googleusercontent.com",
        }

        monkeypatch.setattr(settings, "GOOGLE_CLIENT_SECRET", None)
        res_disabled = await ac.get("/api/v1/auth/google/config")
        assert res_disabled.status_code == 200
        assert res_disabled.json() == {"enabled": False, "client_id": None}


@pytest.mark.asyncio
async def test_google_state_cookie_is_secure_on_vercel_preview(monkeypatch):
    _configure_google(monkeypatch)
    monkeypatch.setattr(settings, "APP_ENV", "development")
    monkeypatch.setattr(settings, "VERCEL_ENV", "preview")
    origin = "https://preview.example.com"
    async with AsyncClient(transport=ASGITransport(app=app), base_url=origin) as ac:
        start = await ac.post("/api/v1/auth/google/start", json={"age_band": "adult", "policy_version": "2026-12-16.preview.2"}, headers={"Origin": origin})
        assert start.status_code == 200
        attributes = start.headers["set-cookie"].lower().split("; ")[1:]
        assert {"secure", "httponly", "samesite=lax"}.issubset(attributes)


@pytest.mark.asyncio
async def test_google_new_user_registration_protected_routes_and_logout(monkeypatch):
    _configure_google(monkeypatch)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        state, nonce = await _start_google_flow(ac, redirect_to="/lessons")
        assert ac.cookies.get(google_auth_service.OAUTH_STATE_COOKIE_NAME)

        _mock_google_exchange_and_verify(
            monkeypatch,
            lambda client_id: {
                "iss": "https://accounts.google.com",
                "aud": client_id,
                "sub": "google-sub-1001",
                "email": "Anna.Mueller@Example.com",
                "email_verified": True,
                "name": "Anna Müller",
                "picture": "https://lh3.googleusercontent.com/a/example",
                "nonce": nonce,
            },
        )

        cb = await ac.post(
            "/api/v1/auth/google/callback",
            json={"code": "auth-code-123", "state": state},
            headers={"Origin": "http://test"},
        )
        assert cb.status_code == 200
        body = cb.json()
        assert body["is_new_user"] is True
        assert body["redirect_to"] == "/lessons"
        assert body["email"] == "anna.mueller@example.com"
        assert body["email_verified"] is True
        assert body["auth_provider"] == "google"
        assert body["name"] == "Anna Müller"
        assert body["role"] == "learner"
        assert body["current_level"] == "A1"
        assert ac.cookies.get(settings.SESSION_COOKIE_NAME)
        assert body["csrf_token"]

        account = await get_db().accounts.find_one({"google_sub": "google-sub-1001"})
        assert account is not None
        assert account["auth_providers"] == ["google"]
        assert "password_hash" not in account

        # Protected endpoints work with the issued session + same-origin POST without CORS allowlist
        ac.headers["X-CSRF-Token"] = body["csrf_token"]
        me = await ac.get("/api/v1/auth/me")
        assert me.status_code == 200
        assert me.json()["email"] == "anna.mueller@example.com"

        dash = await ac.get("/api/v1/dashboard")
        assert dash.status_code == 200
        assert dash.json()["learner_name"] == "Anna Müller"

        monkeypatch.setattr(settings, "CORS_ORIGINS", "")
        level_update = await ac.post(
            "/api/v1/dashboard/level",
            json={"cefr_level": "A2"},
            headers={"Origin": "http://test"},
        )
        assert level_update.status_code == 200

        # Google-only user cannot authenticate via password login
        pw_attempt = await ac.post(
            "/api/v1/auth/login",
            json={"username": account["username"], "password": "Some-Long-Passphrase-123!"},
        )
        assert pw_attempt.status_code == 401

        # Logout revokes session
        logged_out = await ac.post("/api/v1/auth/logout", headers={"Origin": "http://test"})
        assert logged_out.status_code == 200
        assert (await ac.get("/api/v1/dashboard")).status_code == 401
        assert (await ac.get("/api/v1/auth/me")).status_code == 401


@pytest.mark.asyncio
async def test_google_existing_user_login_preserves_progress_and_avoids_duplicates(monkeypatch):
    _configure_google(monkeypatch)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        state1, nonce1 = await _start_google_flow(ac)
        _mock_google_exchange_and_verify(
            monkeypatch,
            lambda client_id: {
                "iss": "accounts.google.com",
                "aud": client_id,
                "sub": "google-sub-returning",
                "email": "returning@example.com",
                "email_verified": True,
                "name": "Returning Learner",
                "nonce": nonce1,
            },
        )
        first = await ac.post("/api/v1/auth/google/callback", json={"code": "c1", "state": state1})
        assert first.status_code == 200
        user_id = first.json()["id"]
        ac.headers["X-CSRF-Token"] = first.json()["csrf_token"]

        # Create learner progress & vocabulary
        await ac.post("/api/v1/dashboard/level", json={"cefr_level": "B1"})
        vocab = await ac.post("/api/v1/vocabulary", json={
            "word": "die Sprache",
            "meaning_en": "language",
            "cefr_level": "B1",
        })
        assert vocab.status_code == 201
        await ac.post("/api/v1/auth/logout")
        ac.headers.pop("X-CSRF-Token", None)

        # Second login with Google should reuse same account and keep B1 + vocabulary
        state2, nonce2 = await _start_google_flow(ac)
        _mock_google_exchange_and_verify(
            monkeypatch,
            lambda client_id: {
                "iss": "https://accounts.google.com",
                "aud": client_id,
                "sub": "google-sub-returning",
                "email": "returning@example.com",
                "email_verified": True,
                "name": "Changed Display Name Should Not Overwrite",
                "nonce": nonce2,
            },
        )
        second = await ac.post("/api/v1/auth/google/callback", json={"code": "c2", "state": state2})
        assert second.status_code == 200
        assert second.json()["is_new_user"] is False
        assert second.json()["id"] == user_id
        assert second.json()["current_level"] == "B1"
        assert second.json()["name"] == "Returning Learner"
        assert await get_db().accounts.count_documents({"email": "returning@example.com"}) == 1
        assert await get_db().vocabulary.count_documents({"user_id": user_id, "word": "die Sprache"}) == 1


@pytest.mark.asyncio
async def test_google_secure_account_linking_and_unverified_account_protection(monkeypatch):
    _configure_google(monkeypatch)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        reg = await ac.post("/api/v1/auth/register", json={"age_band": "adult", "policy_version": "2026-12-16.preview.2",
            "username": "verified_local",
            "password": "Local-Strong-Password-99!",
            "name": "Local Verified",
        })
        assert reg.status_code == 201
        local_id = reg.json()["id"]
        ac.headers["X-CSRF-Token"] = reg.json()["csrf_token"]
        await ac.post("/api/v1/dashboard/level", json={"cefr_level": "A2"})
        await get_db().accounts.update_one(
            {"username": "verified_local"},
            {"$set": {"email": "shared@example.com", "email_verified": True}},
        )
        await ac.post("/api/v1/auth/logout")
        ac.headers.pop("X-CSRF-Token", None)

        state, nonce = await _start_google_flow(ac)
        _mock_google_exchange_and_verify(
            monkeypatch,
            lambda client_id: {
                "iss": "https://accounts.google.com",
                "aud": client_id,
                "sub": "google-sub-linked",
                "email": "shared@example.com",
                "email_verified": True,
                "name": "Google Name",
                "nonce": nonce,
            },
        )
        linked = await ac.post("/api/v1/auth/google/callback", json={"code": "c-link", "state": state})
        assert linked.status_code == 200
        assert linked.json()["id"] == local_id
        assert linked.json()["is_new_user"] is False
        assert linked.json()["current_level"] == "A2"
        assert linked.json()["auth_provider"] == "local"

        linked_doc = await get_db().accounts.find_one({"username": "verified_local"})
        assert linked_doc["google_sub"] == "google-sub-linked"
        assert set(linked_doc["auth_providers"]) == {"local", "google"}
        assert "password_hash" in linked_doc

        # Different Google sub attempting to claim the already-linked email is blocked
        await ac.post("/api/v1/auth/logout")
        state_conflict, nonce_conflict = await _start_google_flow(ac)
        _mock_google_exchange_and_verify(
            monkeypatch,
            lambda client_id: {
                "iss": "https://accounts.google.com",
                "aud": client_id,
                "sub": "different-google-sub",
                "email": "shared@example.com",
                "email_verified": True,
                "nonce": nonce_conflict,
            },
        )
        conflict = await ac.post("/api/v1/auth/google/callback", json={"code": "c-conf", "state": state_conflict})
        assert conflict.status_code == 409

        # Unverified local account must NEVER be auto-linked
        await ac.post("/api/v1/auth/register", json={"age_band": "adult", "policy_version": "2026-12-16.preview.2",
            "username": "unverified_local",
            "password": "Local-Strong-Password-88!",
        })
        await get_db().accounts.update_one(
            {"username": "unverified_local"},
            {"$set": {"email": "unverified-local@example.com", "email_verified": False}},
        )
        state_unverified, nonce_unverified = await _start_google_flow(ac)
        _mock_google_exchange_and_verify(
            monkeypatch,
            lambda client_id: {
                "iss": "https://accounts.google.com",
                "aud": client_id,
                "sub": "google-sub-999",
                "email": "unverified-local@example.com",
                "email_verified": True,
                "nonce": nonce_unverified,
            },
        )
        refused = await ac.post("/api/v1/auth/google/callback", json={"code": "c-unv", "state": state_unverified})
        assert refused.status_code == 409
        doc_unverified = await get_db().accounts.find_one({"username": "unverified_local"})
        assert "google_sub" not in doc_unverified


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "scenario,expected_status",
    [
        ("invalid_signature", 401),
        ("expired_token", 401),
        ("wrong_audience", 401),
        ("wrong_issuer", 401),
        ("wrong_nonce", 401),
        ("unverified_email", 403),
        ("missing_sub", 400),
        ("missing_email", 400),
    ],
)
async def test_google_id_token_validation_rejects_invalid_claims(monkeypatch, scenario, expected_status):
    _configure_google(monkeypatch)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        state, nonce = await _start_google_flow(ac)

        async def fake_exchange(code: str, code_verifier: str, redirect_uri: str) -> str:
            return "mock-id-token"

        def fake_verify(_raw_token: str, _request_adapter, audience: str) -> dict:
            if scenario == "invalid_signature":
                raise GoogleAuthError("Invalid signature")
            if scenario == "expired_token":
                raise ValueError("Token expired")
            claims = {
                "iss": "https://accounts.google.com",
                "aud": audience,
                "sub": "sub-123",
                "email": "learner@example.com",
                "email_verified": True,
                "nonce": nonce,
            }
            if scenario == "wrong_audience":
                claims["aud"] = "other-client.apps.googleusercontent.com"
            elif scenario == "wrong_issuer":
                claims["iss"] = "https://evil.example"
            elif scenario == "wrong_nonce":
                claims["nonce"] = "tampered-nonce"
            elif scenario == "unverified_email":
                claims["email_verified"] = False
            elif scenario == "missing_sub":
                claims["sub"] = ""
            elif scenario == "missing_email":
                claims["email"] = ""
            return claims

        monkeypatch.setattr("app.routers.auth.exchange_google_code", fake_exchange)
        monkeypatch.setattr(google_auth_service.google_id_token, "verify_oauth2_token", fake_verify)

        res = await ac.post("/api/v1/auth/google/callback", json={"code": "code-1", "state": state})
        assert res.status_code == expected_status
        assert not ac.cookies.get(settings.SESSION_COOKIE_NAME)
        assert await get_db().accounts.count_documents({}) == 0


@pytest.mark.asyncio
async def test_google_state_csrf_cancellation_and_redirect_security(monkeypatch):
    _configure_google(monkeypatch)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        # Open redirect & disallowed callback URI checks
        bad_redirect = await ac.post("/api/v1/auth/google/start", json={"age_band": "adult", "policy_version": "2026-12-16.preview.2", "redirect_to": "https://evil.example"})
        assert bad_redirect.status_code == 400
        bad_proto_rel = await ac.post("/api/v1/auth/google/start", json={"age_band": "adult", "policy_version": "2026-12-16.preview.2", "redirect_to": "//evil.example"})
        assert bad_proto_rel.status_code == 400
        bad_cb = await ac.post(
            "/api/v1/auth/google/start",
            json={"age_band": "adult", "policy_version": "2026-12-16.preview.2", "redirect_uri": "https://evil.example/auth/google/callback"},
        )
        assert bad_cb.status_code == 400

        # Cancelled flow returns helpful message and consumes one-time state
        state_cancel, _ = await _start_google_flow(ac)
        cancelled = await ac.post(
            "/api/v1/auth/google/callback",
            json={"state": state_cancel, "error": "access_denied"},
        )
        assert cancelled.status_code == 400
        assert "cancelled" in cancelled.json()["detail"].lower()

        # Replaying the same state fails
        replay = await ac.post(
            "/api/v1/auth/google/callback",
            json={"state": state_cancel, "code": "code-replay"},
        )
        assert replay.status_code == 400

        # Missing browser binding cookie fails even if state exists in DB
        state_no_cookie, _ = await _start_google_flow(ac)
        ac.cookies.delete(google_auth_service.OAUTH_STATE_COOKIE_NAME)
        missing_cookie = await ac.post(
            "/api/v1/auth/google/callback",
            json={"state": state_no_cookie, "code": "code-no-cookie"},
        )
        assert missing_cookie.status_code == 400
        stored = await get_db().oauth_states.find_one({"state_hash": hashlib.sha256(state_no_cookie.encode()).hexdigest()})
        assert stored is not None


@pytest.mark.asyncio
async def test_google_exchange_handles_google_network_error(monkeypatch):
    _configure_google(monkeypatch)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        state, _ = await _start_google_flow(ac)

        class FailingAsyncClient:
            def __init__(self, *args, **kwargs):
                pass

            async def __aenter__(self):
                return self

            async def __aexit__(self, *args):
                return False

            async def post(self, *args, **kwargs):
                raise httpx.ConnectError("network unreachable")

        monkeypatch.setattr(google_auth_service.httpx, "AsyncClient", FailingAsyncClient)
        res = await ac.post("/api/v1/auth/google/callback", json={"code": "code-net", "state": state})
        assert res.status_code == 502


def test_google_auth_routes_are_rate_limited():
    assert category_for("/api/v1/auth/google/start") == "auth"
    assert category_for("/api/v1/auth/google/callback") == "auth"
