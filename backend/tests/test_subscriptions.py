import hashlib
import hmac
import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from unittest.mock import AsyncMock, Mock, patch

import pytest
from fastapi import HTTPException
from httpx import AsyncClient, ASGITransport

from app.config import settings
from app.database import get_db
from app.main import app
from app.services.payment_service import verify_razorpay_payment, capture_paypal_order
from app.services.subscription_service import has_active_subscription, price_for_country


@pytest.mark.asyncio
async def test_server_prices_use_fixed_india_price_and_usd_equivalent_local_price():
    india = await price_for_country("in")
    assert (india["amount_major"], india["currency"], india["days"]) == (99, "INR", 90)
    with patch("app.services.subscription_service._usd_exchange_rate", new=AsyncMock(side_effect=[
        {"rate": Decimal("0.92"), "date": "2026-12-01", "source": "Frankfurter reference rate"},
        {"rate": Decimal("150"), "date": "2026-12-01", "source": "Frankfurter reference rate"},
    ])):
        germany = await price_for_country("DE")
        japan = await price_for_country("JP")
    assert (germany["amount_major"], germany["currency"], germany["days"]) == (9.2, "EUR", 90)
    assert (japan["amount_major"], japan["currency"]) == (1500, "JPY")
    assert germany["base_amount_usd"] == 10
    assert germany["exchange_rate_date"] == "2026-12-01"
    with pytest.raises(HTTPException) as invalid:
        await price_for_country("ZZ")
    assert invalid.value.status_code == 422


@pytest.mark.asyncio
async def test_premium_api_gate_denies_free_user_and_keeps_free_lessons(client: AsyncClient):
    assert (await client.get("/api/v1/study/notes")).status_code == 403
    assert (await client.get("/api/v1/study/questions")).status_code == 403
    assert (await client.get("/api/v1/tutor/status")).status_code == 403
    assert (await client.get("/api/v1/lessons")).status_code == 200
    assert (await client.get("/api/v1/subscription/status")).json()["status"] == "free"


@pytest.mark.asyncio
async def test_price_quote_drives_paypal_local_currency_order(client: AsyncClient, monkeypatch):
    monkeypatch.setattr("app.routers.subscription.INTERNATIONAL_SALES", True)
    monkeypatch.setattr(settings, "PAYPAL_CLIENT_ID", "paypal-test-client")
    with patch("app.services.subscription_service._usd_exchange_rate", new=AsyncMock(return_value={
        "rate": Decimal("0.92"), "date": "2026-12-01", "source": "Frankfurter reference rate",
    })):
        quote_response = await client.get("/api/v1/subscription/pricing?country_code=DE")
    assert quote_response.status_code == 200
    quote = quote_response.json()
    assert (quote["amount_major"], quote["currency"], quote["base_amount_usd"]) == (9.2, "EUR", 10)
    assert quote["exchange_rate_date"] == "2026-12-01"

    provider_order = {"id": "paypal-order-local-currency", "links": [{"rel": "approve", "href": "https://paypal.invalid/approve"}]}
    with patch("app.services.payment_service._paypal_request", new=AsyncMock(return_value=provider_order)) as paypal:
        order_response = await client.post("/api/v1/subscription/orders", json={"age_band": "adult", "policy_version": "2026-12-17.rc1", "country_code": "DE", "quote_id": quote["quote_id"]})
    assert order_response.status_code == 201
    create_call = paypal.await_args
    assert create_call.args[:2] == ("POST", "/v2/checkout/orders")
    assert create_call.kwargs["json_body"]["purchase_units"][0]["amount"] == {"currency_code": "EUR", "value": "9.20"}
    stored = await get_db().payments.find_one({"provider_order_id": "paypal-order-local-currency"})
    assert (stored["currency"], stored["amount_major"], stored["base_amount_usd"]) == ("EUR", 9.2, 10)


@pytest.mark.asyncio
async def test_expired_and_refunded_access_are_denied(client: AsyncClient):
    now = datetime.now(timezone.utc)
    access = get_db().subscription_access
    await access.insert_one({"_id": client.user_id, "active": True, "expires_at": now - timedelta(seconds=1), "applied_grant_ids": ["old"]})
    assert not await has_active_subscription(client.user_id)
    await access.update_one({"_id": client.user_id}, {"$set": {"expires_at": now + timedelta(days=20), "revoked": True}})
    assert not await has_active_subscription(client.user_id)
    assert (await client.get("/api/v1/study/notes")).status_code == 403


@pytest.mark.asyncio
async def test_active_subscription_unlocks_notes_and_question_bank(client: AsyncClient):
    await get_db().subscription_access.insert_one({
        "_id": client.user_id, "active": True, "revoked": False,
        "expires_at": datetime.now(timezone.utc) + timedelta(days=89),
        "applied_grant_ids": ["razorpay:pay_test"], "manual_grant": False,
    })
    assert (await client.get("/api/v1/study/notes")).status_code == 200
    assert (await client.get("/api/v1/study/questions")).status_code == 200


@pytest.mark.asyncio
async def test_razorpay_signature_and_captured_payment_activate_once(client: AsyncClient, monkeypatch):
    monkeypatch.setattr(settings, "RAZORPAY_KEY_ID", "rzp_test_id")
    monkeypatch.setattr(settings, "RAZORPAY_KEY_SECRET", "rzp_test_secret")
    sub_id = "sub_test_razorpay"
    order_id = "order_test_razorpay"
    payment_id = "pay_test_razorpay"
    now = datetime.now(timezone.utc)
    await get_db().subscriptions.insert_one({"_id": sub_id, "user_id": client.user_id, "status": "pending", "created_at": now})
    inserted = await get_db().payments.insert_one({
        "user_id": client.user_id, "subscription_id": sub_id, "provider": "razorpay",
        "provider_order_id": order_id, "provider_payment_id": None, "local_reference": "local-rzp",
        "amount_minor": 9900, "amount_major": 99, "currency": "INR", "country_code": "IN", "status": "pending",
    })
    signature = hmac.new(b"rzp_test_secret", f"{order_id}|{payment_id}".encode(), hashlib.sha256).hexdigest()
    with pytest.raises(HTTPException) as invalid:
        await verify_razorpay_payment(client.user_id, order_id, payment_id, "bad-signature")
    assert invalid.value.status_code == 400

    provider_response = Mock(status_code=200)
    provider_response.raise_for_status = Mock()
    provider_response.json.return_value = {"id": payment_id, "order_id": order_id, "status": "captured", "amount": 9900, "currency": "INR", "method": "upi"}
    http_client = AsyncMock()
    http_client.get.return_value = provider_response
    context = AsyncMock()
    context.__aenter__.return_value = http_client
    with patch("app.services.payment_service.httpx.AsyncClient", return_value=context):
        first = await verify_razorpay_payment(client.user_id, order_id, payment_id, signature)
        expiry_first = (await get_db().subscription_access.find_one({"_id": client.user_id}))["expires_at"]
        second = await verify_razorpay_payment(client.user_id, order_id, payment_id, signature)
        expiry_second = (await get_db().subscription_access.find_one({"_id": client.user_id}))["expires_at"]
    assert first["status"] == second["status"] == "active"
    assert expiry_first == expiry_second
    assert (await get_db().payments.find_one({"_id": inserted.inserted_id}))["status"] == "captured"
    assert await has_active_subscription(client.user_id)


@pytest.mark.asyncio
async def test_payment_status_snapshot_reflects_capture_and_activation_after_refresh(client: AsyncClient):
    db = get_db()
    payment = await db.payments.insert_one({
        "user_id": client.user_id,
        "provider": "razorpay",
        "provider_order_id": "order_status_snapshot",
        "provider_payment_id": "pay_status_snapshot",
        "amount_minor": 9900,
        "amount_major": 99,
        "currency": "INR",
        "status": "captured",
        "created_at": datetime.now(timezone.utc),
    })

    # A capture can be persisted before the subscription grant is visible.
    pending = await client.get(f"/api/v1/subscription/payments/{payment.inserted_id}/status")
    assert pending.status_code == 200
    assert pending.json()["payment"]["status"] == "captured"
    assert pending.json()["subscription"]["is_active"] is False
    assert pending.json()["confirmed"] is False

    expires_at = datetime.now(timezone.utc) + timedelta(days=90)
    await db.subscription_access.insert_one({
        "_id": client.user_id,
        "active": True,
        "revoked": False,
        "expires_at": expires_at,
        "last_grant_started_at": datetime.now(timezone.utc),
        "applied_grant_ids": ["razorpay:pay_status_snapshot"],
    })
    refreshed = await client.get(f"/api/v1/subscription/payments/{payment.inserted_id}/status")
    assert refreshed.status_code == 200
    assert refreshed.json()["payment"]["status"] == "captured"
    assert refreshed.json()["subscription"]["is_active"] is True
    assert refreshed.json()["confirmed"] is True

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://other-user") as other_client:
        credentials = {"username": "other-payment-owner", "password": "Test-Passphrase-4921!", "name": "Other"}
        registered = await other_client.post("/api/v1/auth/register", json={"age_band": "adult", "policy_version": "2026-12-17.rc1", **credentials})
        assert registered.status_code == 201
        other_client.headers["X-CSRF-Token"] = registered.json()["csrf_token"]
        hidden = await other_client.get(f"/api/v1/subscription/payments/{payment.inserted_id}/status")
    assert hidden.status_code == 404


@pytest.mark.asyncio
async def test_duplicate_razorpay_webhook_does_not_extend_subscription(client: AsyncClient, monkeypatch):
    monkeypatch.setattr(settings, "RAZORPAY_WEBHOOK_SECRET", "webhook-test-secret")
    now = datetime.now(timezone.utc)
    sub_id = "sub_duplicate_webhook"
    order_id = "order_duplicate_webhook"
    payment_id = "pay_duplicate_webhook"
    await get_db().subscriptions.insert_one({"_id": sub_id, "user_id": client.user_id, "status": "pending", "created_at": now})
    await get_db().payments.insert_one({
        "user_id": client.user_id, "subscription_id": sub_id, "provider": "razorpay",
        "provider_order_id": order_id, "provider_payment_id": None, "local_reference": "duplicate-webhook",
        "amount_minor": 9900, "amount_major": 99, "currency": "INR", "country_code": "IN", "status": "pending",
    })
    body = json.dumps({"event": "payment.captured", "payload": {"payment": {"entity": {
        "id": payment_id, "order_id": order_id, "status": "captured", "amount": 9900,
        "currency": "INR", "method": "upi",
    }}}}).encode()
    signature = hmac.new(b"webhook-test-secret", body, hashlib.sha256).hexdigest()
    headers = {"x-razorpay-signature": signature, "x-razorpay-event-id": "evt_duplicate_delivery"}

    first = await client.post("/api/v1/subscription/webhooks/razorpay", content=body, headers=headers)
    expiry_first = (await get_db().subscription_access.find_one({"_id": client.user_id}))[
        "expires_at"
    ]
    duplicate = await client.post("/api/v1/subscription/webhooks/razorpay", content=body, headers=headers)
    expiry_duplicate = (await get_db().subscription_access.find_one({"_id": client.user_id}))[
        "expires_at"
    ]

    assert first.status_code == 200
    assert duplicate.status_code == 200
    assert duplicate.json()["duplicate"] is True
    assert expiry_first == expiry_duplicate


@pytest.mark.asyncio
async def test_paypal_capture_requires_exact_completed_amount(client: AsyncClient, monkeypatch):
    sub_id = "sub_test_paypal"
    order_id = "order_test_paypal"
    capture_id = "capture_test_paypal"
    await get_db().subscriptions.insert_one({"_id": sub_id, "user_id": client.user_id, "status": "pending", "created_at": datetime.now(timezone.utc)})
    await get_db().payments.insert_one({
        "user_id": client.user_id, "subscription_id": sub_id, "provider": "paypal",
        "provider_order_id": order_id, "provider_payment_id": None, "local_reference": "local-pp",
        "amount_minor": 1000, "amount_major": 10, "currency": "USD", "country_code": "US", "status": "pending",
    })
    completed = {"status": "COMPLETED", "purchase_units": [{"payments": {"captures": [{
        "id": capture_id, "status": "COMPLETED", "amount": {"currency_code": "USD", "value": "10.00"},
    }]}}]}
    with patch("app.services.payment_service._paypal_request", new=AsyncMock(return_value=completed)):
        result = await capture_paypal_order(client.user_id, order_id)
    assert result["status"] == "active"
    assert await has_active_subscription(client.user_id)


@pytest.mark.asyncio
async def test_non_admin_cannot_read_subscription_management(client: AsyncClient):
    response = await client.get("/api/v1/subscription/admin/overview")
    assert response.status_code == 403


@pytest.mark.asyncio
async def test_repeated_refund_preserves_previous_purchase(client):
    from app.services.subscription_service import activate_verified_payment, mark_refunded
    db = get_db()
    for key in ("first", "second"):
        await db.subscriptions.insert_one({"_id": key, "user_id": client.user_id, "status": "pending"})
        payment = {"provider": "razorpay", "provider_order_id": "order_"+key, "local_reference": key,
                   "user_id": client.user_id, "subscription_id": key, "status": "pending"}
        await db.payments.insert_one(payment)
        await activate_verified_payment(payment, "pay_"+key)
        if key == "first":
            expiry = (await db.subscription_access.find_one({"_id": client.user_id}))["expires_at"]
    for _ in range(2):
        await mark_refunded("razorpay", "pay_second")
        access = await db.subscription_access.find_one({"_id": client.user_id})
        assert access["active"] and access["expires_at"] == expiry
    await mark_refunded("razorpay", "pay_first")
    assert not (await db.subscription_access.find_one({"_id": client.user_id}))["active"]
