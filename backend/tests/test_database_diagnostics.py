import logging

import pytest
from pymongo.errors import ServerSelectionTimeoutError

from app import database
from app.config import settings


@pytest.fixture(autouse=True)
def restore_database_singleton():
    state = (
        database.db_instance.client,
        database.db_instance.db,
        database.db_instance.index_initialization,
        database.db_instance.connection_diagnostic,
    )
    yield
    (
        database.db_instance.client,
        database.db_instance.db,
        database.db_instance.index_initialization,
        database.db_instance.connection_diagnostic,
    ) = state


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

    database.db_instance.client = None
    database.db_instance.db = None
    monkeypatch.setattr(database, "AsyncIOMotorClient", lambda *_args, **_kwargs: FakeClient())
    monkeypatch.setattr(settings, "APP_ENV", "preview")
    caplog.set_level(logging.ERROR, logger="german_app.database")

    await database.connect_to_mongo()

    assert "stage=authentication_and_ping" in caplog.text
    assert "exception=FakeOperationFailure code=18 code_name=AuthenticationFailed" in caplog.text
    assert "secret-user" not in caplog.text
    assert "secret-host" not in caplog.text


@pytest.mark.asyncio
async def test_mongodb_timeout_is_classified_without_logging_topology_details(monkeypatch, caplog):
    class FakeAdmin:
        async def command(self, _command):
            raise ServerSelectionTimeoutError(
                "secret-host.mongodb.net:27017: timed out; credential=secret-value"
            )

    class FakeClient:
        admin = FakeAdmin()
        closed = False

        def close(self):
            self.closed = True

    fake_client = FakeClient()
    database.db_instance.client = None
    database.db_instance.db = None
    monkeypatch.setattr(database, "AsyncIOMotorClient", lambda *_args, **_kwargs: fake_client)
    monkeypatch.setattr(settings, "APP_ENV", "preview")
    caplog.set_level(logging.ERROR, logger="german_app.database")

    await database.connect_to_mongo()

    assert "stage=authentication_and_ping" in caplog.text
    assert "exception=ServerSelectionTimeoutError" in caplog.text
    assert "category=network_timeout_or_atlas_ip_access_list" in caplog.text
    assert "secret-host" not in caplog.text
    assert "secret-value" not in caplog.text
    assert fake_client.closed is True
    assert database.db_instance.connection_diagnostic["category"] == "network_timeout_or_atlas_ip_access_list"


@pytest.mark.asyncio
async def test_mongodb_connection_pool_is_reused_in_warm_worker(monkeypatch, caplog):
    class FakeAdmin:
        async def command(self, _command):
            return {"ok": 1}

    class FakeClient:
        admin = FakeAdmin()

    original_client = database.db_instance.client
    original_db = database.db_instance.db
    original_indexes = database.db_instance.index_initialization
    original_diagnostic = database.db_instance.connection_diagnostic
    fake_client = FakeClient()
    database.db_instance.client = fake_client
    database.db_instance.db = object()
    database.db_instance.index_initialization = {"status": "initialized"}
    monkeypatch.setattr(
        database,
        "AsyncIOMotorClient",
        lambda *_args, **_kwargs: pytest.fail("warm worker should reuse its connection pool"),
    )
    caplog.set_level(logging.INFO, logger="german_app.database")
    try:
        await database.connect_to_mongo()
        assert "Reusing cached MongoDB connection pool" in caplog.text
        assert database.db_instance.client is fake_client
    finally:
        database.db_instance.client = original_client
        database.db_instance.db = original_db
        database.db_instance.index_initialization = original_indexes
        database.db_instance.connection_diagnostic = original_diagnostic
