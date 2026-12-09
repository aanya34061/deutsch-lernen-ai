from unittest.mock import AsyncMock, Mock, patch

import pytest
from bson import ObjectId
from fastapi import HTTPException

from app import database
from app.config import settings
from app.services import payment_service


class FakeCollection:
    def __init__(self):
        self.items = []

    async def find_one(self, query):
        return next((item for item in self.items if all(item.get(key) == value for key, value in query.items())), None)

    async def insert_one(self, item):
        inserted = {**item, "_id": ObjectId()}
        self.items.append(inserted)
        return Mock(inserted_id=inserted["_id"])

    async def update_one(self, query, update):
        item = next((entry for entry in self.items if entry.get("_id") == query.get("_id")), None)
        if item:
            item.update(update.get("$set", {}))


class FakeDatabase:
    def __init__(self):
        self.payments = FakeCollection()
        self.subscriptions = FakeCollection()


@pytest.mark.asyncio
async def test_repeated_razorpay_order_request_reuses_order_for_same_quote(monkeypatch):
    fake_db = FakeDatabase()
    monkeypatch.setattr(payment_service, "get_db", lambda: fake_db)
    monkeypatch.setattr(settings, "RAZORPAY_KEY_ID", "rzp_test_example")
    monkeypatch.setattr(settings, "RAZORPAY_KEY_SECRET", "test-secret")
    quote = {
        "_id": ObjectId(), "plan_id": "premium-90-days", "country_code": "IN",
        "currency": "INR", "amount_minor": 9900, "amount_major": 99,
        "days": 90,
    }
    response = Mock(status_code=200)
    response.raise_for_status = Mock()
    response.json.return_value = {"id": "order_test_123", "amount": 9900, "currency": "INR"}
    http = AsyncMock()
    http.post.return_value = response
    client_context = AsyncMock()
    client_context.__aenter__.return_value = http

    with patch("app.services.payment_service.httpx.AsyncClient", return_value=client_context):
        first = await payment_service.create_payment_order("learner-1", "IN", pricing=quote)
        second = await payment_service.create_payment_order("learner-1", "IN", pricing=quote)

    assert first == second
    assert first["amount_minor"] == 9900
    assert first["currency"] == "INR"
    assert http.post.await_count == 1
    assert len(fake_db.payments.items) == len(fake_db.subscriptions.items) == 1


@pytest.mark.asyncio
async def test_inflight_razorpay_quote_never_creates_a_second_order(monkeypatch):
    fake_db = FakeDatabase()
    quote_id = str(ObjectId())
    fake_db.payments.items.append({
        "_id": ObjectId(), "provider": "razorpay", "user_id": "learner-1",
        "quote_id": quote_id, "status": "pending", "provider_order_id": None,
    })
    monkeypatch.setattr(payment_service, "get_db", lambda: fake_db)
    quote = {"_id": ObjectId(quote_id), "currency": "INR"}

    with pytest.raises(HTTPException) as error:
        await payment_service.create_payment_order("learner-1", "IN", pricing=quote)

    assert error.value.status_code == 409
    assert "no second order was created" in error.value.detail
    assert len(fake_db.payments.items) == 1


@pytest.mark.asyncio
async def test_preview_refuses_non_test_razorpay_credentials(monkeypatch):
    monkeypatch.setenv("VERCEL_ENV", "preview")
    monkeypatch.setattr(settings, "RAZORPAY_MODE", "live")
    monkeypatch.setattr(settings, "RAZORPAY_KEY_ID", "rzp_live_example")

    with pytest.raises(HTTPException) as error:
        await payment_service.create_payment_order("learner-1", "IN", pricing={"currency": "INR"})

    assert error.value.status_code == 503
    assert "Test Mode" in error.value.detail


@pytest.mark.asyncio
async def test_vercel_shutdown_keeps_warm_mongo_client(monkeypatch):
    original = (database.db_instance.client, database.db_instance.db, database.db_instance.connection_diagnostic)
    fake_client = Mock()
    database.db_instance.client = fake_client
    database.db_instance.db = object()
    monkeypatch.setenv("VERCEL", "1")
    try:
        await database.close_mongo_connection()
        fake_client.close.assert_not_called()
        assert database.db_instance.client is fake_client
    finally:
        database.db_instance.client, database.db_instance.db, database.db_instance.connection_diagnostic = original


def test_preview_paypal_base_url_requires_sandbox(monkeypatch):
    monkeypatch.setenv("VERCEL_ENV", "preview")
    monkeypatch.setattr(settings, "PAYPAL_MODE", "live")
    with pytest.raises(HTTPException) as error:
        payment_service._paypal_base_url()
    assert error.value.status_code == 503

    monkeypatch.setattr(settings, "PAYPAL_MODE", "sandbox")
    assert payment_service._paypal_base_url() == "https://api-m.sandbox.paypal.com"
