"""Server-authoritative Premium pricing, access, and subscription lifecycle."""
from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
import logging
from typing import Optional
from uuid import uuid4

import httpx
from babel.numbers import get_currency_precision, get_territory_currencies
from fastapi import HTTPException
from pymongo.errors import DuplicateKeyError

from app.database import get_db

PLAN_ID = "premium_90_days"
PLAN_DAYS = 90
INDIA_PRICE = {"currency": "INR", "amount_minor": 9900, "amount_major": 99}
INTERNATIONAL_BASE_USD = Decimal("10.00")
FX_API_BASE = "https://api.frankfurter.dev/v2"
FX_CACHE_SECONDS = 6 * 60 * 60
PAYPAL_CHECKOUT_CURRENCIES = {
    "AUD", "CAD", "CHF", "CZK", "DKK", "EUR", "GBP", "HKD", "HUF", "ILS", "JPY",
    "MXN", "NOK", "NZD", "PHP", "PLN", "SEK", "SGD", "THB", "TWD", "USD",
}
_fx_cache: dict[str, dict] = {}
COUNTRY_CODES = set("AD AE AF AG AI AL AM AO AQ AR AS AT AU AW AX AZ BA BB BD BE BF BG BH BI BJ BL BM BN BO BQ BR BS BT BV BW BY BZ CA CC CD CF CG CH CI CK CL CM CN CO CR CU CV CW CX CY CZ DE DJ DK DM DO DZ EC EE EG EH ER ES ET FI FJ FK FM FO FR GA GB GD GE GF GG GH GI GL GM GN GP GQ GR GS GT GU GW GY HK HM HN HR HT HU ID IE IL IM IN IO IQ IR IS IT JE JM JO JP KE KG KH KI KM KN KP KR KW KY KZ LA LB LC LI LK LR LS LT LU LV LY MA MC MD ME MF MG MH MK ML MM MN MO MP MQ MR MS MT MU MV MW MX MY MZ NA NC NE NF NG NI NL NO NP NR NU NZ OM PA PE PF PG PH PK PL PM PN PR PS PT PW PY QA RE RO RS RU RW SA SB SC SD SE SG SH SI SJ SK SL SM SN SO SR SS ST SV SX SY SZ TC TD TF TG TH TJ TK TL TM TN TO TR TT TV TW TZ UA UG UM US UY UZ VA VC VE VG VI VN VU WF WS XK YE YT ZA ZM ZW".split())


def _as_utc(value: Optional[datetime]) -> Optional[datetime]:
    """Normalize MongoDB UTC datetimes, decoded as naive by default."""
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


async def _usd_exchange_rate(currency: str) -> dict:
    if currency == "USD":
        return {"rate": Decimal("1"), "date": datetime.now(timezone.utc).date().isoformat(), "source": "USD base currency"}
    cached = _fx_cache.get(currency)
    if cached and (datetime.now(timezone.utc) - cached["cached_at"]).total_seconds() < FX_CACHE_SECONDS:
        return cached
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(6.0, connect=3.0)) as client:
            response = await client.get(f"{FX_API_BASE}/rate/usd/{currency.lower()}")
            response.raise_for_status()
            body = response.json()
        rate = Decimal(str(body["rate"]))
        if rate <= 0 or body.get("base", "USD").upper() != "USD" or body.get("quote", currency).upper() != currency:
            raise ValueError("Unexpected exchange-rate response")
        result = {"rate": rate, "date": body["date"], "source": "Frankfurter reference rate"}
        _fx_cache[currency] = {**result, "cached_at": datetime.now(timezone.utc)}
        return result
    except (httpx.HTTPError, KeyError, ValueError, ArithmeticError) as exc:
        logging.getLogger("german_app.subscription").warning(
            "Exchange rate lookup failed (currency=%s error=%s).", currency, type(exc).__name__
        )
        raise HTTPException(status_code=503, detail=f"The current {currency} exchange rate is unavailable. Please try again shortly.") from exc


async def price_for_country(country_code: str) -> dict:
    code = (country_code or "").strip().upper()
    if code not in COUNTRY_CODES:
        raise HTTPException(status_code=422, detail="Select a valid billing country using its two-letter country code.")
    if code == "IN":
        return {
            "plan_id": PLAN_ID, "days": PLAN_DAYS, "country_code": code, "region": "IN",
            "payment_provider": "razorpay", "exchange_rate": None, "exchange_rate_date": None,
            "exchange_rate_source": None, **INDIA_PRICE,
        }
    try:
        currencies = get_territory_currencies(code, tender=True)
        currency = currencies[0] if currencies else None
    except (KeyError, ValueError):
        currency = None
    if not currency or currency not in PAYPAL_CHECKOUT_CURRENCIES:
        raise HTTPException(status_code=422, detail="PayPal does not support checkout in this billing country's local currency. Please contact support before purchasing.")
    fx = await _usd_exchange_rate(currency)
    precision = get_currency_precision(currency)
    amount_major_decimal = (INTERNATIONAL_BASE_USD * fx["rate"]).quantize(
        Decimal(1).scaleb(-precision), rounding=ROUND_HALF_UP
    )
    amount_minor = int(amount_major_decimal.scaleb(precision))
    return {
        "plan_id": PLAN_ID, "days": PLAN_DAYS, "country_code": code, "region": "OTHER",
        "currency": currency, "amount_major": float(amount_major_decimal), "amount_minor": amount_minor,
        "payment_provider": "paypal", "base_amount_usd": 10, "exchange_rate": float(fx["rate"]),
        "exchange_rate_date": fx["date"], "exchange_rate_source": fx["source"],
    }


async def has_active_subscription(user_id: str) -> bool:
    now = datetime.now(timezone.utc)
    return bool(await get_db().subscription_access.find_one({
        "_id": user_id,
        "active": True,
        "revoked": {"$ne": True},
        "expires_at": {"$gt": now},
    }, {"_id": 1}))


async def require_active_subscription():
    from fastapi import HTTPException
    from app.security import current_user_id

    if not await has_active_subscription(current_user_id()):
        raise HTTPException(
            status_code=403,
            detail={"code": "premium_required", "message": "This feature is available with Premium. Choose Premium Access to unlock it."},
        )


async def current_subscription_status(user_id: str) -> dict:
    db = get_db()
    now = datetime.now(timezone.utc)
    access = await db.subscription_access.find_one({"_id": user_id})
    latest = await db.subscriptions.find_one({"user_id": user_id}, sort=[("created_at", -1)])
    expires_at = _as_utc(access.get("expires_at")) if access else None
    started_at = _as_utc(access.get("last_grant_started_at")) if access else None
    is_active = bool(access and access.get("active") and not access.get("revoked") and expires_at and expires_at > now)
    status = "active" if is_active else ("revoked" if access and access.get("revoked") else "expired" if access and access.get("expires_at") else (latest or {}).get("status", "free"))
    days_remaining = max(0, (expires_at - now).days) if is_active else 0
    return {
        "plan_id": PLAN_ID if is_active or latest else None,
        "status": status,
        "is_active": is_active,
        "country_code": (latest or {}).get("country_code") or (access or {}).get("country_code"),
        "currency": (latest or {}).get("currency") or (access or {}).get("currency"),
        "amount_major": (latest or {}).get("amount_major") or (access or {}).get("amount_major"),
        "payment_provider": (latest or {}).get("provider") or (access or {}).get("provider"),
        "started_at": started_at.isoformat() if started_at else None,
        "expires_at": expires_at.isoformat() if expires_at else None,
        "days_remaining": days_remaining,
        "payment_verified": bool((latest or {}).get("payment_verified") or (access or {}).get("manual_grant")),
        "latest_payment_status": (latest or {}).get("status"),
    }


async def apply_access_grant(user_id: str, grant_id: str, *, country_code: Optional[str], currency: Optional[str], amount_major: Optional[int], provider: Optional[str], manual: bool = False, days: int = PLAN_DAYS) -> dict:
    """Atomically append one verified grant and extend the user's access."""
    db = get_db()
    now = datetime.now(timezone.utc)
    grant_start = {"$cond": [{"$or": [
        {"$eq": ["$revoked", True]},
        {"$eq": [{"$ifNull": ["$expires_at", None]}, None]},
        {"$lt": [{"$ifNull": ["$expires_at", now]}, now]},
    ]}, now, "$expires_at"]}
    update_pipeline = [{"$set": {
        "expires_at": {"$add": [grant_start, days * 24 * 60 * 60 * 1000]},
        "last_grant_started_at": grant_start,
        "applied_grant_ids": {"$concatArrays": [{"$ifNull": ["$applied_grant_ids", []]}, [grant_id]]},
        "active": True,
        "revoked": False,
        "manual_grant": manual,
        "country_code": country_code,
        "currency": currency,
        "amount_major": amount_major,
        "provider": provider,
        "updated_at": now,
    }}]
    try:
        result = await db.subscription_access.update_one(
            {"_id": user_id, "applied_grant_ids": {"$ne": grant_id}}, update_pipeline, upsert=True,
        )
    except DuplicateKeyError:
        # A concurrent duplicate grant may have inserted the user's singleton document.
        result = await db.subscription_access.update_one(
            {"_id": user_id, "applied_grant_ids": {"$ne": grant_id}}, update_pipeline,
        )
    access = await db.subscription_access.find_one({"_id": user_id})
    if not result.modified_count and grant_id not in (access or {}).get("applied_grant_ids", []):
        raise RuntimeError("Subscription grant could not be applied.")
    return access or {}


async def activate_verified_payment(payment: dict, provider_payment_id: str, *, payment_method: Optional[str] = None) -> dict:
    """Activate a locally known pending order after provider verification."""
    db = get_db()
    now = datetime.now(timezone.utc)
    existing = await db.payments.find_one({"_id": payment["_id"]})
    if not existing:
        raise HTTPException(status_code=404, detail="Payment order was not found.")
    if existing.get("status") == "captured" and existing.get("provider_payment_id") == provider_payment_id:
        grant = await db.subscriptions.find_one({"_id": existing["subscription_id"], "status": "active"})
        if grant and grant.get("expires_at"):
            # A replay must not replace this grant's original end with a later renewal.
            return {"status": "active", "expires_at": _as_utc(grant["expires_at"]).isoformat()}
    if existing.get("status") == "refunded":
        raise HTTPException(status_code=409, detail="This payment has already been refunded.")
    prior_refund = await db.provider_refunds.find_one({"provider": existing["provider"], "provider_payment_id": provider_payment_id})
    if prior_refund:
        now = datetime.now(timezone.utc)
        await db.payments.update_one({"_id": existing["_id"]}, {"$set": {
            "status": "refunded", "provider_payment_id": provider_payment_id,
            "refund_status": "refunded", "provider_refund_id": prior_refund.get("refund_id"), "updated_at": now,
        }})
        await db.subscriptions.update_one({"_id": existing["subscription_id"]}, {"$set": {"status": "refunded", "revoked_at": now, "updated_at": now}})
        return {"status": "refunded"}
    await db.payments.update_one({"_id": existing["_id"]}, {"$set": {
        "status": "captured", "provider_payment_id": provider_payment_id,
        "payment_method": payment_method, "verified_at": now, "updated_at": now,
    }})
    grant_id = f"{existing['provider']}:{provider_payment_id}"
    access = await apply_access_grant(
        existing["user_id"], grant_id,
        country_code=existing.get("country_code"), currency=existing.get("currency"),
        amount_major=existing.get("amount_major"), provider=existing.get("provider"),
    )
    await db.subscriptions.update_one({"_id": existing["subscription_id"]}, {"$set": {
        "status": "active", "payment_verified": True, "payment_id": provider_payment_id,
        "started_at": access.get("last_grant_started_at"), "expires_at": access.get("expires_at"), "updated_at": now,
    }})
    return {"status": "active", "expires_at": access["expires_at"].isoformat()}


async def record_payment_failure(payment: dict, reason: Optional[str] = None) -> None:
    db = get_db()
    now = datetime.now(timezone.utc)
    await db.payments.update_one({"_id": payment["_id"], "status": {"$nin": ["captured", "refunded"]}}, {"$set": {
        "status": "failed", "failure_reason": (reason or "Payment did not complete")[:160], "updated_at": now,
    }})
    await db.subscriptions.update_one({"_id": payment["subscription_id"], "status": {"$ne": "active"}}, {"$set": {"status": "payment_failed", "updated_at": now}})


async def mark_refunded(provider: str, provider_payment_id: str, refund_id: Optional[str] = None) -> bool:
    db = get_db()
    payment = await db.payments.find_one({"provider": provider, "provider_payment_id": provider_payment_id})
    if not payment:
        await db.provider_refunds.update_one(
            {"provider": provider, "provider_payment_id": provider_payment_id},
            {"$setOnInsert": {"provider": provider, "provider_payment_id": provider_payment_id, "refund_id": refund_id, "received_at": datetime.now(timezone.utc)}},
            upsert=True,
        )
        return False
    now = datetime.now(timezone.utc)
    await db.payments.update_one({"_id": payment["_id"]}, {"$set": {
        "status": "refunded", "refund_status": "refunded", "provider_refund_id": refund_id, "updated_at": now,
    }})
    await db.subscriptions.update_one({"_id": payment["subscription_id"]}, {"$set": {"status": "refunded", "revoked_at": now, "updated_at": now}})
    # A refund can arrive twice or after another renewal. Only remove unused
    # time from this grant and leave the original grant ID as a replay guard.
    grant = f"{provider}:{provider_payment_id}"
    sub = await db.subscriptions.find_one({"_id": payment["subscription_id"]})
    end = _as_utc((sub or {}).get("expires_at"))
    # MongoDB stores UTC dates with millisecond precision.
    now = now.replace(microsecond=(now.microsecond // 1000) * 1000)
    if end and end > now:
        unused_ms = min(PLAN_DAYS * 86400000, round((end - now).total_seconds() * 1000))
        await db.subscription_access.update_one(
            {"_id": payment["user_id"], "applied_grant_ids": grant,
             "refunded_grant_ids": {"$ne": grant}, "expires_at": {"$gt": now}, "revoked": {"$ne": True}},
            [{"$set": {
                "expires_at": {"$subtract": ["$expires_at", unused_ms]},
                "refunded_grant_ids": {"$concatArrays": [{"$ifNull": ["$refunded_grant_ids", []]}, [grant]]},
                "updated_at": now,
            }}, {"$set": {"active": {"$gt": ["$expires_at", now]}, "revoked": {"$lte": ["$expires_at", now]}}}],
        )
    return True


async def mark_webhook_received(provider: str, event_id: str, event_type: str) -> tuple[bool, object]:
    db = get_db()
    now = datetime.now(timezone.utc)
    try:
        result = await db.webhook_events.insert_one({
            "provider": provider, "event_id": event_id, "event_type": event_type,
            "processing_status": "processing", "received_at": now,
        })
        return True, result.inserted_id
    except DuplicateKeyError:
        event = await db.webhook_events.find_one({"provider": provider, "event_id": event_id})
        if event and event.get("processing_status") == "failed":
            await db.webhook_events.update_one({"_id": event["_id"]}, {"$set": {"processing_status": "processing", "received_at": now}, "$unset": {"error_summary": ""}})
            return True, event["_id"]
        return False, event["_id"] if event else None


async def finish_webhook(event_id, *, error: Optional[str] = None) -> None:
    await get_db().webhook_events.update_one({"_id": event_id}, {"$set": {
        "processing_status": "failed" if error else "processed",
        "processed_at": datetime.now(timezone.utc),
        **({"error_summary": error[:180]} if error else {}),
    }})


def new_id() -> str:
    return uuid4().hex
