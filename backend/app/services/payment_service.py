"""Razorpay and PayPal one-time checkout adapters with server-side verification."""
import hashlib
import hmac
import logging
import os
import time
from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional
from urllib.parse import urlencode

import httpx
from babel.numbers import get_currency_precision
from fastapi import HTTPException
from pymongo.errors import DuplicateKeyError

from app.config import settings
from app.database import get_db
from app.services.subscription_service import (
    activate_verified_payment, mark_refunded, new_id, price_for_country,
    record_payment_failure,
)

logger = logging.getLogger("german_app.payments")
HTTP_TIMEOUT = httpx.Timeout(15.0, connect=5.0)
RAZORPAY_ORDER_TIMEOUT = httpx.Timeout(15.0, connect=5.0)


def _razorpay_order_payload(payment: dict) -> dict:
    return {
        "payment_id": str(payment["_id"]),
        "subscription_id": payment["subscription_id"],
        "provider": "razorpay",
        "provider_order_id": payment["provider_order_id"],
        "key_id": settings.RAZORPAY_KEY_ID,
        "amount_minor": payment["amount_minor"],
        "currency": payment["currency"],
        "country_code": payment["country_code"],
        "name": "Deutsch Lernen AI Premium",
    }


def _ensure_preview_uses_test_credentials() -> None:
    if os.environ.get("VERCEL_ENV", "").lower() != "preview":
        return
    if settings.RAZORPAY_MODE.strip().lower() != "test" or not (settings.RAZORPAY_KEY_ID or "").startswith("rzp_test_"):
        logger.error("Razorpay checkout is disabled because Preview credentials are not verified Test Mode credentials.")
        raise HTTPException(status_code=503, detail="Preview checkout is unavailable because Test Mode is not configured.")


async def _recover_razorpay_order(db, user_id: str, quote_id: str) -> dict:
    existing = await db.payments.find_one({
        "provider": "razorpay", "user_id": user_id, "quote_id": quote_id,
    })
    if existing and existing.get("status") == "pending" and existing.get("provider_order_id"):
        logger.info("Reusing existing Razorpay order for the same price quote.")
        return _razorpay_order_payload(existing)
    raise HTTPException(
        status_code=409,
        detail="Checkout is still being prepared or could not be confirmed. Please wait a moment and retry; no second order was created.",
    )


def _paypal_amount(value, currency: str) -> str:
    digits = get_currency_precision(currency)
    return f"{Decimal(str(value)):.{digits}f}"


def _paypal_base_url() -> str:
    live = settings.PAYPAL_MODE.strip().lower() == "live"
    if live and os.environ.get("VERCEL_ENV", "").lower() == "preview":
        raise HTTPException(status_code=503, detail="Preview PayPal checkout requires Sandbox Mode.")
    return "https://api-m.paypal.com" if live else "https://api-m.sandbox.paypal.com"


def _frontend_base(origin: Optional[str]) -> str:
    configured = (settings.FRONTEND_BASE_URL or "").strip().rstrip("/")
    return configured or (origin or "http://localhost:5173").rstrip("/")


async def _paypal_access_token() -> str:
    if not settings.PAYPAL_CLIENT_ID or not settings.PAYPAL_CLIENT_SECRET:
        raise HTTPException(status_code=503, detail="PayPal checkout is not configured on this server.")
    try:
        async with httpx.AsyncClient(timeout=HTTP_TIMEOUT) as client:
            response = await client.post(
                f"{_paypal_base_url()}/v1/oauth2/token",
                auth=(settings.PAYPAL_CLIENT_ID, settings.PAYPAL_CLIENT_SECRET),
                data={"grant_type": "client_credentials"},
            )
            response.raise_for_status()
            return response.json()["access_token"]
    except (httpx.HTTPError, KeyError, ValueError) as exc:
        logger.warning("PayPal OAuth request failed (%s).", type(exc).__name__)
        raise HTTPException(status_code=502, detail="PayPal is temporarily unavailable.") from exc


async def _paypal_request(method: str, path: str, *, idempotency_key: Optional[str] = None, json_body: Optional[dict] = None) -> dict:
    token = await _paypal_access_token()
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    if idempotency_key:
        headers["PayPal-Request-Id"] = idempotency_key
    try:
        async with httpx.AsyncClient(timeout=HTTP_TIMEOUT) as client:
            response = await client.request(method, f"{_paypal_base_url()}{path}", headers=headers, json=json_body)
            response.raise_for_status()
            return response.json() if response.content else {}
    except httpx.HTTPStatusError as exc:
        logger.warning("PayPal API request failed (status=%s path=%s).", exc.response.status_code, path)
        raise HTTPException(status_code=502, detail="PayPal could not complete the payment request.") from exc
    except httpx.HTTPError as exc:
        logger.warning("PayPal API request failed (%s path=%s).", type(exc).__name__, path)
        raise HTTPException(status_code=502, detail="PayPal is temporarily unavailable.") from exc


async def create_payment_order(user_id: str, country_code: str, frontend_origin: Optional[str] = None, pricing: Optional[dict] = None) -> dict:
    request_started = time.perf_counter()
    pricing = pricing or await price_for_country(country_code)
    provider = "razorpay" if pricing["currency"] == "INR" else "paypal"
    if provider == "razorpay":
        _ensure_preview_uses_test_credentials()
    now = datetime.now(timezone.utc)
    subscription_id = new_id()
    local_reference = new_id()
    db = get_db()
    quote_id = str(pricing.get("_id")) if pricing.get("_id") is not None else None
    if provider == "razorpay" and quote_id:
        existing = await db.payments.find_one({
            "provider": provider, "user_id": user_id, "quote_id": quote_id,
        })
        if existing:
            return await _recover_razorpay_order(db, user_id, quote_id)
    subscription = {
        "_id": subscription_id, "user_id": user_id, "plan_id": pricing["plan_id"],
        "status": "pending", "country_code": pricing["country_code"], "currency": pricing["currency"],
        "amount_minor": pricing["amount_minor"], "amount_major": pricing["amount_major"],
        "provider": provider, "payment_verified": False, "created_at": now, "updated_at": now,
        "base_amount_usd": pricing.get("base_amount_usd"), "exchange_rate": pricing.get("exchange_rate"),
        "exchange_rate_date": pricing.get("exchange_rate_date"), "exchange_rate_source": pricing.get("exchange_rate_source"),
    }
    payment = {
        "policy_acceptance": pricing.get("policy_acceptance"),
        "user_id": user_id, "subscription_id": subscription_id, "provider": provider,
        "provider_order_id": None, "provider_payment_id": None, "local_reference": local_reference,
        "amount_minor": pricing["amount_minor"], "amount_major": pricing["amount_major"],
        "currency": pricing["currency"], "country_code": pricing["country_code"],
        "base_amount_usd": pricing.get("base_amount_usd"), "exchange_rate": pricing.get("exchange_rate"),
        "exchange_rate_date": pricing.get("exchange_rate_date"), "exchange_rate_source": pricing.get("exchange_rate_source"),
        "status": "pending", "refund_status": None, "created_at": now, "updated_at": now,
    }
    if provider == "razorpay" and quote_id:
        payment["quote_id"] = quote_id
    try:
        inserted = await db.payments.insert_one(payment)
    except DuplicateKeyError:
        if provider == "razorpay" and quote_id:
            return await _recover_razorpay_order(db, user_id, quote_id)
        raise
    payment_id = str(inserted.inserted_id)
    await db.subscriptions.insert_one(subscription)

    try:
        if provider == "razorpay":
            if not settings.RAZORPAY_KEY_ID or not settings.RAZORPAY_KEY_SECRET:
                raise HTTPException(status_code=503, detail="Razorpay checkout is not configured on this server.")
            provider_started = time.perf_counter()
            async with httpx.AsyncClient(timeout=RAZORPAY_ORDER_TIMEOUT, auth=(settings.RAZORPAY_KEY_ID, settings.RAZORPAY_KEY_SECRET)) as client:
                response = await client.post("https://api.razorpay.com/v1/orders", json={
                    "amount": pricing["amount_minor"], "currency": pricing["currency"],
                    "receipt": local_reference[:40],
                    "notes": {"user_id": user_id, "subscription_id": subscription_id, "payment_id": payment_id},
                })
                response.raise_for_status()
                provider_order = response.json()
            logger.info("Razorpay order API completed (duration_ms=%d status=%s).", int((time.perf_counter() - provider_started) * 1000), response.status_code)
            provider_order_id = provider_order.get("id")
            if not provider_order_id or provider_order.get("amount") != pricing["amount_minor"] or provider_order.get("currency") != pricing["currency"]:
                raise HTTPException(status_code=502, detail="Razorpay returned an unexpected order.")
            await db.payments.update_one({"_id": inserted.inserted_id}, {"$set": {"provider_order_id": provider_order_id, "updated_at": datetime.now(timezone.utc)}})
            await db.subscriptions.update_one({"_id": subscription_id}, {"$set": {"provider_order_id": provider_order_id, "updated_at": datetime.now(timezone.utc)}})
            logger.info("Razorpay checkout order prepared (duration_ms=%d).", int((time.perf_counter() - request_started) * 1000))
            return _razorpay_order_payload({**payment, "_id": inserted.inserted_id, "provider_order_id": provider_order_id})

        base = _frontend_base(frontend_origin)
        order = await _paypal_request("POST", "/v2/checkout/orders", idempotency_key=local_reference, json_body={
            "intent": "CAPTURE",
            "purchase_units": [{
                "reference_id": subscription_id,
                "custom_id": payment_id,
                "description": "Deutsch Lernen AI Premium Access (90 days)",
                "amount": {"currency_code": pricing["currency"], "value": _paypal_amount(pricing["amount_major"], pricing["currency"])},
            }],
            "application_context": {
                "brand_name": "Deutsch Lernen AI", "user_action": "PAY_NOW",
                "return_url": f"{base}/payment/pending?{urlencode({'provider': 'paypal', 'payment_id': payment_id})}",
                "cancel_url": f"{base}/payment/failed?{urlencode({'provider': 'paypal', 'payment_id': payment_id, 'cancelled': '1'})}",
            },
        })
        order_id = order.get("id")
        approve_url = next((link.get("href") for link in order.get("links", []) if link.get("rel") == "approve"), None)
        if not order_id or not approve_url:
            raise HTTPException(status_code=502, detail="PayPal did not return an approval link.")
        await db.payments.update_one({"_id": inserted.inserted_id}, {"$set": {"provider_order_id": order_id, "updated_at": datetime.now(timezone.utc)}})
        await db.subscriptions.update_one({"_id": subscription_id}, {"$set": {"provider_order_id": order_id, "updated_at": datetime.now(timezone.utc)}})
        return {
            "payment_id": payment_id, "subscription_id": subscription_id, "provider": provider,
            "provider_order_id": order_id, "approval_url": approve_url,
            "client_id": settings.PAYPAL_CLIENT_ID, "amount_minor": pricing["amount_minor"],
            "currency": pricing["currency"], "country_code": pricing["country_code"],
        }
    except HTTPException:
        await db.payments.update_one({"_id": inserted.inserted_id}, {"$set": {"status": "failed", "updated_at": datetime.now(timezone.utc)}})
        await db.subscriptions.update_one({"_id": subscription_id}, {"$set": {"status": "payment_failed", "updated_at": datetime.now(timezone.utc)}})
        raise
    except (httpx.HTTPError, KeyError, ValueError) as exc:
        logger.warning("Payment order creation failed (%s provider=%s).", type(exc).__name__, provider)
        await db.payments.update_one({"_id": inserted.inserted_id}, {"$set": {"status": "failed", "updated_at": datetime.now(timezone.utc)}})
        await db.subscriptions.update_one({"_id": subscription_id}, {"$set": {"status": "payment_failed", "updated_at": datetime.now(timezone.utc)}})
        raise HTTPException(status_code=502, detail="The payment provider could not create an order.") from exc


async def _get_payment_for_user(provider: str, order_id: str, user_id: Optional[str] = None) -> dict:
    query = {"provider": provider, "provider_order_id": order_id}
    if user_id:
        query["user_id"] = user_id
    payment = await get_db().payments.find_one(query)
    if not payment:
        raise HTTPException(status_code=404, detail="Payment order was not found.")
    return payment


async def verify_razorpay_payment(user_id: str, order_id: str, payment_id: str, signature: str) -> dict:
    if not settings.RAZORPAY_KEY_SECRET:
        raise HTTPException(status_code=503, detail="Razorpay verification is not configured.")
    payment = await _get_payment_for_user("razorpay", order_id, user_id)
    signed_text = f"{order_id}|{payment_id}".encode("utf-8")
    expected = hmac.new(settings.RAZORPAY_KEY_SECRET.encode("utf-8"), signed_text, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, signature):
        raise HTTPException(status_code=400, detail="Razorpay payment signature is invalid.")
    try:
        async with httpx.AsyncClient(timeout=HTTP_TIMEOUT, auth=(settings.RAZORPAY_KEY_ID or "", settings.RAZORPAY_KEY_SECRET)) as client:
            response = await client.get(f"https://api.razorpay.com/v1/payments/{payment_id}")
            response.raise_for_status()
            verified = response.json()
    except httpx.HTTPError as exc:
        logger.warning("Razorpay payment lookup failed (%s).", type(exc).__name__)
        raise HTTPException(status_code=502, detail="Razorpay payment verification is temporarily unavailable.") from exc
    if (verified.get("order_id") != order_id or verified.get("status") != "captured"
            or verified.get("amount") != payment["amount_minor"] or verified.get("currency") != payment["currency"]):
        raise HTTPException(status_code=409, detail="Razorpay has not confirmed the expected captured payment.")
    try:
        return await activate_verified_payment(payment, payment_id, payment_method=verified.get("method"))
    except DuplicateKeyError as exc:
        raise HTTPException(status_code=409, detail="This payment has already been associated with another order.") from exc


async def capture_paypal_order(user_id: str, order_id: str) -> dict:
    payment = await _get_payment_for_user("paypal", order_id, user_id)
    return await _capture_paypal_payment(payment)


async def _capture_paypal_payment(payment: dict) -> dict:
    order_id = payment["provider_order_id"]
    order = await _paypal_request("GET", f"/v2/checkout/orders/{order_id}")
    if order.get("status") != "COMPLETED":
        try:
            order = await _paypal_request("POST", f"/v2/checkout/orders/{order_id}/capture", idempotency_key=f"capture-{payment['local_reference']}", json_body={})
        except HTTPException:
            # A webhook and browser callback may race. Re-read the provider's final state before failing.
            order = await _paypal_request("GET", f"/v2/checkout/orders/{order_id}")
    purchase_units = order.get("purchase_units", [])
    captures = [capture for unit in purchase_units for capture in unit.get("payments", {}).get("captures", [])]
    capture = next((item for item in captures if item.get("status") == "COMPLETED"), None)
    amount = (capture or {}).get("amount", {})
    if not capture or amount.get("currency_code") != payment["currency"] or amount.get("value") != _paypal_amount(payment["amount_major"], payment["currency"]):
        if order.get("status") in {"APPROVED", "CREATED"}:
            raise HTTPException(status_code=202, detail="PayPal payment is still pending approval or capture.")
        if capture is None:
            await record_payment_failure(payment, "PayPal capture was not completed")
            raise HTTPException(status_code=409, detail="PayPal did not confirm a completed capture.")
        raise HTTPException(status_code=409, detail="PayPal capture amount or currency does not match this order.")
    try:
        return await activate_verified_payment(payment, capture["id"], payment_method="paypal")
    except DuplicateKeyError as exc:
        raise HTTPException(status_code=409, detail="This PayPal capture has already been associated with another order.") from exc


async def process_razorpay_webhook(event: dict) -> None:
    db = get_db()
    event_type = event.get("event")
    payload = event.get("payload", {})
    if event_type in {"payment.captured", "order.paid"}:
        if event_type == "payment.captured":
            entity = (payload.get("payment", {}) or {}).get("entity", {})
            order_id = entity.get("order_id")
            payment_id = entity.get("id")
            details = entity
        else:
            entity = (payload.get("order", {}) or {}).get("entity", {})
            order_id = entity.get("id")
            payment_id = None
            details = entity
            if order_id:
                if not settings.RAZORPAY_KEY_SECRET or not settings.RAZORPAY_KEY_ID:
                    raise RuntimeError("Razorpay API credentials are not configured")
                async with httpx.AsyncClient(timeout=HTTP_TIMEOUT, auth=(settings.RAZORPAY_KEY_ID, settings.RAZORPAY_KEY_SECRET)) as client:
                    response = await client.get(f"https://api.razorpay.com/v1/orders/{order_id}/payments")
                    response.raise_for_status()
                    rows = response.json().get("items", [])
                paid = next((item for item in rows if item.get("status") == "captured"), None)
                if paid:
                    payment_id, details = paid.get("id"), paid
        payment = await db.payments.find_one({"provider": "razorpay", "provider_order_id": order_id}) if order_id else None
        if payment and payment_id and details.get("status") == "captured" and details.get("amount") == payment["amount_minor"] and details.get("currency") == payment["currency"]:
            await activate_verified_payment(payment, payment_id, payment_method=details.get("method"))
        return
    if event_type == "payment.failed":
        entity = (payload.get("payment", {}) or {}).get("entity", {})
        payment = await db.payments.find_one({"provider": "razorpay", "provider_order_id": entity.get("order_id")})
        if payment:
            await record_payment_failure(payment, entity.get("error_description"))
        return
    if event_type in {"payment.refunded", "refund.processed"}:
        entity = (payload.get("payment", {}) or {}).get("entity", {}) if event_type == "payment.refunded" else (payload.get("refund", {}) or {}).get("entity", {})
        payment_id = entity.get("id") if event_type == "payment.refunded" else entity.get("payment_id")
        await mark_refunded("razorpay", payment_id or "", entity.get("id") if event_type == "refund.processed" else None)


async def verify_paypal_webhook(headers, event: dict) -> bool:
    if not settings.PAYPAL_WEBHOOK_ID:
        raise HTTPException(status_code=503, detail="PayPal webhook verification is not configured.")
    verification = {
        "auth_algo": headers.get("paypal-auth-algo"),
        "cert_url": headers.get("paypal-cert-url"),
        "transmission_id": headers.get("paypal-transmission-id"),
        "transmission_sig": headers.get("paypal-transmission-sig"),
        "transmission_time": headers.get("paypal-transmission-time"),
        "webhook_id": settings.PAYPAL_WEBHOOK_ID,
        "webhook_event": event,
    }
    if any(not verification.get(key) for key in ("auth_algo", "cert_url", "transmission_id", "transmission_sig", "transmission_time")):
        return False
    try:
        result = await _paypal_request("POST", "/v1/notifications/verify-webhook-signature", json_body=verification)
        return result.get("verification_status") == "SUCCESS"
    except HTTPException as exc:
        if exc.status_code >= 500:
            raise
        return False


async def process_paypal_webhook(event: dict) -> None:
    db = get_db()
    event_type = event.get("event_type")
    resource = event.get("resource", {})
    if event_type == "CHECKOUT.ORDER.APPROVED":
        order_id = resource.get("id")
        payment = await db.payments.find_one({"provider": "paypal", "provider_order_id": order_id}) if order_id else None
        if payment:
            await _capture_paypal_payment(payment)
        return
    if event_type == "PAYMENT.CAPTURE.COMPLETED":
        order_id = ((resource.get("supplementary_data") or {}).get("related_ids") or {}).get("order_id")
        payment = await db.payments.find_one({"provider": "paypal", "provider_order_id": order_id}) if order_id else None
        amount = resource.get("amount", {})
        if payment and resource.get("status") == "COMPLETED" and amount.get("currency_code") == payment["currency"] and amount.get("value") == _paypal_amount(payment["amount_major"], payment["currency"]):
            await activate_verified_payment(payment, resource.get("id"), payment_method="paypal")
        return
    if event_type in {"PAYMENT.CAPTURE.DENIED", "CHECKOUT.PAYMENT-APPROVAL.REVERSED"}:
        related = ((resource.get("supplementary_data") or {}).get("related_ids") or {})
        order_id = resource.get("id") if event_type.startswith("CHECKOUT") else related.get("order_id")
        payment = await db.payments.find_one({"provider": "paypal", "provider_order_id": order_id}) if order_id else None
        if payment:
            await record_payment_failure(payment, "PayPal capture was denied")
        return
    if event_type in {"PAYMENT.CAPTURE.REFUNDED", "PAYMENT.CAPTURE.REVERSED"}:
        await mark_refunded("paypal", resource.get("id") or "", resource.get("id"))
