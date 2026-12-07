import logging

import pytest

from app import database
from app.config import settings


@pytest.mark.asyncio
async def test_mongodb_startup_logs_safe_auth_diagnostic_without_exception_message(monkeypatch, caplog):
    class FakeOperationFailure(Exception):
        code = 18
        code_name = "AuthenticationFailed"

    class FakeAdmin:
        async def command(self, _command):
            raise FakeOperationFailure("Authentication failed for secret-user and secret-host")

    class FakeClient:
        admin = FakeAdmin()

    monkeypatch.setattr(database, "AsyncIOMotorClient", lambda *_args, **_kwargs: FakeClient())
    monkeypatch.setattr(settings, "APP_ENV", "preview")
    caplog.set_level(logging.ERROR, logger="german_app.database")

    await database.connect_to_mongo()

    assert "stage=authentication_and_ping" in caplog.text
    assert "exception=FakeOperationFailure code=18 code_name=AuthenticationFailed" in caplog.text
    assert "secret-user" not in caplog.text
    assert "secret-host" not in caplog.text
