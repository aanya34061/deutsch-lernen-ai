"""One-time Premium checkout, status, verified webhooks, and admin management."""
import hashlib
import hmac
import json
import logging
import re
from datetime import datetime, timedelta, timezone
from typing import Optional

from bson import ObjectId
from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, Field

from app.config import settings
from app.database import get_db
from app.security import current_user, current_user_id
from app.services.payment_service import (
    capture_paypal_order, create_payment_order, process_paypal_webhook,
    process_razorpay_webhook, verify_paypal_webhook, verify_razorpay_payment,
)
from app.services.subscription_service import (
    PLAN_DAYS, PLAN_ID, _as_utc, activate_verified_payment, apply_access_grant,
    current_subscription_status, finish_webhook, mark_webhook_received,
    price_for_country,
)

logger = logging.getLogger("german_app.subscription")
router = APIRouter(prefix="/subscription", tags=["Subscription & Payments"])


from app.policy import PolicyVersion, acceptance


class OrderRequest(BaseModel):
    policy_version: PolicyVersion
    country_code: str = Field(min_length=2, max_length=2, pattern=r"^[A-Za-z]{2}$")
    quote_id: str = Field(min_length=24, max_length=24, pattern=r"^[a-fA-F0-9]{24}$")


class RazorpayVerifyRequest(BaseModel):
    order_id: str = Field(min_length=4, max_length=128)
    payment_id: str = Field(min_length=4, max_length=128)
    signature: str = Field(min_length=32, max_length=256)


class PayPalCaptureRequest(BaseModel):
    order_id: str = Field(min_length=4, max_length=128)


class AccessActionRequest(BaseModel):
    reason: str = Field(min_length=4, max_length=500)
    days: int = Field(default=PLAN_DAYS, ge=1, le=3650)


def _require_admin() -> dict:
    user = current_user()
    if user.get("username", "").lower() not in settings.admin_username_list:
        raise HTTPException(status_code=403, detail="Admin access is required.")
    return user


INTERNATIONAL_SALES = False


@router.get("/pricing")
async def pricing(country_code: str = Query(..., min_length=2, max_length=2)):
    if not INTERNATIONAL_SALES and country_code.upper() != "IN":
        raise HTTPException(403, "New purchases are available in India only.")
    price = await price_for_country(country_code)
    now = datetime.now(timezone.utc)
    quote = {**price, "user_id": current_user_id(), "created_at": now, "expires_at": now + timedelta(minutes=10)}
    inserted = await get_db().price_quotes.insert_one(quote)
    return {**price, "quote_id": str(inserted.inserted_id), "quote_expires_at": quote["expires_at"].isoformat(), "one_time": True, "auto_renew": False}


@router.get("/status")
async def get_subscription_status():
    return await current_subscription_status(current_user_id())


@router.post("/orders", status_code=201)
async def create_order(body: OrderRequest, request: Request):
    if not INTERNATIONAL_SALES and body.country_code.upper() != "IN":
        raise HTTPException(403, "New purchases are available in India only.")
    origin = request.headers.get("origin")
    quote = await get_db().price_quotes.find_one({
        "_id": ObjectId(body.quote_id), "user_id": current_user_id(),
        "country_code": body.country_code.upper(), "expires_at": {"$gt": datetime.now(timezone.utc)},
    })
    if not quote:
        raise HTTPException(status_code=409, detail="This price quote expired. Refresh the page to see the current price.")
    quote["policy_acceptance"] = acceptance(body.policy_version, "immediate_delivery")
    return await create_payment_order(current_user_id(), body.country_code, origin, quote)


@router.post("/razorpay/verify")
async def razorpay_verify(body: RazorpayVerifyRequest):
    return await verify_razorpay_payment(current_user_id(), body.order_id, body.payment_id, body.signature)


@router.post("/paypal/capture")
async def paypal_capture(body: PayPalCaptureRequest):
    return await capture_paypal_order(current_user_id(), body.order_id)


@router.get("/payments/{payment_id}")
async def get_own_payment(payment_id: str):
    if not ObjectId.is_valid(payment_id):
        raise HTTPException(status_code=404, detail="Payment record was not found.")
    payment = await get_db().payments.find_one({"_id": ObjectId(payment_id), "user_id": current_user_id()}, {"_id": 0, "user_id": 0})
    if not payment:
        raise HTTPException(status_code=404, detail="Payment record was not found.")
    for field in ("created_at", "updated_at", "verified_at"):
        if payment.get(field):
            payment[field] = payment[field].isoformat()
    return payment


@router.get("/payments/{payment_id}/status")
async def get_own_payment_status(payment_id: str):
    """Return the owned payment and effective Premium access as one snapshot."""
    if not ObjectId.is_valid(payment_id):
        raise HTTPException(status_code=404, detail="Payment record was not found.")
    payment = await get_db().payments.find_one(
        {"_id": ObjectId(payment_id), "user_id": current_user_id()},
        {"_id": 0, "user_id": 0},
    )
    if not payment:
        raise HTTPException(status_code=404, detail="Payment record was not found.")
    for field in ("created_at", "updated_at", "verified_at"):
        if payment.get(field):
            payment[field] = payment[field].isoformat()
    subscription = await current_subscription_status(current_user_id())
    confirmed = payment.get("status") == "captured" and subscription.get("is_active") is True
    return {"payment": payment, "subscription": subscription, "confirmed": confirmed}


@router.post("/payments/{payment_id}/cancel")
async def cancel_own_payment(payment_id: str):
    if not ObjectId.is_valid(payment_id):
        raise HTTPException(status_code=404, detail="Payment record was not found.")
    db = get_db()
    payment = await db.payments.find_one({"_id": ObjectId(payment_id), "user_id": current_user_id()})
    if not payment:
        raise HTTPException(status_code=404, detail="Payment record was not found.")
    now = datetime.now(timezone.utc)
    await db.payments.update_one({"_id": payment["_id"], "status": "pending"}, {"$set": {"status": "cancelled", "updated_at": now}})
    await db.subscriptions.update_one({"_id": payment["subscription_id"], "status": "pending"}, {"$set": {"status": "cancelled", "updated_at": now}})
    return {"status": "cancelled"}


@router.post("/webhooks/razorpay")
async def razorpay_webhook(request: Request):
    raw_body = await request.body()
    signature = request.headers.get("x-razorpay-signature", "")
    event_id = request.headers.get("x-razorpay-event-id", "")
    secret = settings.RAZORPAY_WEBHOOK_SECRET
    if not secret or not signature:
        raise HTTPException(status_code=503 if not secret else 400, detail="Razorpay webhook verification is unavailable.")
    expected = hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, signature):
        raise HTTPException(status_code=400, detail="Razorpay webhook signature is invalid.")
    if not event_id:
        raise HTTPException(status_code=400, detail="Razorpay event ID is required.")
    try:
        event = json.loads(raw_body)
    except (ValueError, UnicodeDecodeError) as exc:
        raise HTTPException(status_code=400, detail="Webhook payload is invalid.") from exc
    claimed, record_id = await mark_webhook_received("razorpay", event_id, str(event.get("event", "unknown")))
    if not claimed:
        return {"received": True, "duplicate": True}
    try:
        await process_razorpay_webhook(event)
        await finish_webhook(record_id)
    except Exception as exc:
        logger.error("Razorpay webhook processing failed (%s).", type(exc).__name__)
        await finish_webhook(record_id, error=type(exc).__name__)
        raise HTTPException(status_code=500, detail="Webhook processing failed; provider may retry.") from exc
    return {"received": True}


@router.post("/webhooks/paypal")
async def paypal_webhook(request: Request):
    raw_body = await request.body()
    try:
        event = json.loads(raw_body)
    except (ValueError, UnicodeDecodeError) as exc:
        raise HTTPException(status_code=400, detail="Webhook payload is invalid.") from exc
    if not await verify_paypal_webhook(request.headers, event):
        raise HTTPException(status_code=400, detail="PayPal webhook signature is invalid.")
    event_id = event.get("id")
    if not event_id:
        raise HTTPException(status_code=400, detail="PayPal event ID is required.")
    claimed, record_id = await mark_webhook_received("paypal", event_id, str(event.get("event_type", "unknown")))
    if not claimed:
        return {"received": True, "duplicate": True}
    try:
        await process_paypal_webhook(event)
        await finish_webhook(record_id)
    except Exception as exc:
        logger.error("PayPal webhook processing failed (%s).", type(exc).__name__)
        await finish_webhook(record_id, error=type(exc).__name__)
        raise HTTPException(status_code=500, detail="Webhook processing failed; provider may retry.") from exc
    return {"received": True}


@router.get("/admin/overview")
async def admin_overview():
    _require_admin()
    db = get_db()
    now = datetime.now(timezone.utc)
    paid = {"status": "captured"}
    pipeline = [
        {"$match": paid},
        {"$group": {"_id": "$currency", "revenue": {"$sum": "$amount_major"}, "purchases": {"$sum": 1}}},
    ]
    revenue_rows = await db.payments.aggregate(pipeline).to_list(10)
    revenue = {row["_id"]: {"amount": row["revenue"], "purchases": row["purchases"]} for row in revenue_rows if row.get("_id")}
    gateway_rows = await db.payments.aggregate([
        {"$match": {"status": "captured"}},
        {"$group": {"_id": "$provider", "count": {"$sum": 1}}},
    ]).to_list(10)
    active_subscribers = await db.subscription_access.count_documents({"active": True, "revoked": {"$ne": True}, "expires_at": {"$gt": now}})
    expired_subscribers = await db.subscription_access.count_documents({"expires_at": {"$lte": now}, "revoked": {"$ne": True}})
    return {
        "registered_users": await db.accounts.count_documents({"disabled": {"$ne": True}}),
        "premium_subscribers": len(await db.subscriptions.distinct("user_id", {"payment_verified": True})),
        "active_subscribers": active_subscribers,
        "expired_subscribers": expired_subscribers,
        "pending_payments": await db.payments.count_documents({"status": "pending"}),
        "failed_payments": await db.payments.count_documents({"status": "failed"}),
        "refunded_payments": await db.payments.count_documents({"status": "refunded"}),
        "revenue_by_currency": {currency: revenue.get(currency, {"amount": 0, "purchases": 0}) for currency in sorted(set(revenue) | {"INR"})},
        "gateway_distribution": {row["_id"]: row["count"] for row in gateway_rows if row.get("_id")},
        "generated_at": now.isoformat(),
        "plan_id": PLAN_ID,
    }


@router.get("/admin/subscribers")
async def list_subscribers(
    search: str = Query("", max_length=100), status: str = Query("all", pattern="^(all|active|expired|revoked|pending|free)$"),
    limit: int = Query(50, ge=1, le=200), skip: int = Query(0, ge=0),
):
    _require_admin()
    db = get_db()
    now = datetime.now(timezone.utc)
    query = {"disabled": {"$ne": True}}
    if search:
        escaped = re.escape(search.strip())
        query["$or"] = [{field: {"$regex": escaped, "$options": "i"}} for field in ("username", "name", "email")]
    accounts = await db.accounts.find(query, {"username": 1, "name": 1, "email": 1}).sort("created_at", -1).skip(skip).limit(limit).to_list(limit)
    results = []
    for account in accounts:
        user_id = str(account["_id"])
        access = await db.subscription_access.find_one({"_id": user_id})
        latest = await db.subscriptions.find_one({"user_id": user_id}, sort=[("created_at", -1)])
        access_expiry = _as_utc(access.get("expires_at")) if access else None
        active = bool(access and access.get("active") and not access.get("revoked") and access_expiry and access_expiry > now)
        state = "active" if active else "revoked" if access and access.get("revoked") else "expired" if access and access.get("expires_at") else (latest or {}).get("status", "free")
        if status != "all" and state != status:
            continue
        latest_payment = await db.payments.find_one({"user_id": user_id}, sort=[("created_at", -1)])
        results.append({
            "user_id": user_id, "username": account.get("username"), "name": account.get("name") or account.get("username"),
            "email": account.get("email"), "country_code": (latest or {}).get("country_code"), "status": state,
            "provider": (latest or {}).get("provider"), "amount_major": (latest or {}).get("amount_major"),
            "currency": (latest or {}).get("currency"),
            "purchase_date": latest_payment.get("verified_at").isoformat() if latest_payment and latest_payment.get("verified_at") else None,
            "expires_at": access["expires_at"].isoformat() if access and access.get("expires_at") else None,
            "payment_reference": latest_payment.get("provider_payment_id") if latest_payment else None,
        })
    return {"items": results, "skip": skip, "limit": limit}


@router.get("/admin/reports")
async def admin_reports(days: int = Query(90, ge=7, le=365)):
    _require_admin()
    db = get_db()
    since = datetime.now(timezone.utc) - timedelta(days=days)
    daily = await db.payments.aggregate([
        {"$match": {"created_at": {"$gte": since}, "status": {"$in": ["captured", "refunded"]}}},
        {"$group": {"_id": {"day": {"$dateToString": {"format": "%Y-%m-%d", "date": "$created_at", "timezone": "UTC"}}, "currency": "$currency", "provider": "$provider", "status": "$status"}, "count": {"$sum": 1}, "amount": {"$sum": "$amount_major"}}},
        {"$sort": {"_id.day": 1}},
    ]).to_list(length=2000)
    monthly = await db.payments.aggregate([
        {"$match": {"created_at": {"$gte": since}, "status": {"$in": ["captured", "refunded"]}}},
        {"$group": {"_id": {"month": {"$dateToString": {"format": "%Y-%m", "date": "$created_at", "timezone": "UTC"}}, "currency": "$currency", "provider": "$provider", "status": "$status"}, "count": {"$sum": 1}, "amount": {"$sum": "$amount_major"}}},
        {"$sort": {"_id.month": 1}},
    ]).to_list(length=2000)
    expirations = await db.subscriptions.aggregate([
        {"$match": {"expires_at": {"$gte": since}, "status": {"$nin": ["cancelled", "refunded"]}, "$or": [{"payment_verified": True}, {"manual_grant": True}]}},
        {"$group": {"_id": {"day": {"$dateToString": {"format": "%Y-%m-%d", "date": "$expires_at", "timezone": "UTC"}}, "currency": "$currency"}, "count": {"$sum": 1}}},
        {"$sort": {"_id.day": 1}},
    ]).to_list(length=2000)
    grants = await db.subscriptions.find({
        "started_at": {"$lte": datetime.now(timezone.utc)},
        "expires_at": {"$gt": since},
        "$or": [{"payment_verified": True}, {"manual_grant": True}],
    }, {"started_at": 1, "expires_at": 1, "revoked_at": 1}).limit(20000).to_list(length=20000)
    today = datetime.now(timezone.utc).date()
    start_day = since.date()
    active_trend = []
    for offset in range((today - start_day).days + 1):
        day = start_day + timedelta(days=offset)
        end_of_day = datetime.now(timezone.utc) if day == today else datetime.combine(day + timedelta(days=1), datetime.min.time(), timezone.utc)
        active = sum(
            1 for grant in grants
            if grant.get("started_at") and grant["started_at"] < end_of_day
            and grant.get("expires_at") and grant["expires_at"] >= end_of_day
            and (not grant.get("revoked_at") or grant["revoked_at"] >= end_of_day)
        )
        active_trend.append({"day": day.isoformat(), "active_subscriptions": active})
    return {
        "period_days": days,
        "daily_purchases": [
            {"day": row["_id"]["day"], "currency": row["_id"].get("currency"), "provider": row["_id"].get("provider"), "status": row["_id"].get("status"), "count": row["count"], "amount": row["amount"]}
            for row in daily
        ],
        "monthly_purchases": [
            {"month": row["_id"]["month"], "currency": row["_id"].get("currency"), "provider": row["_id"].get("provider"), "status": row["_id"].get("status"), "count": row["count"], "amount": row["amount"]}
            for row in monthly
        ],
        "expirations": [{"day": row["_id"]["day"], "currency": row["_id"].get("currency"), "count": row["count"]} for row in expirations],
        "active_subscription_trend": active_trend,
    }


@router.get("/admin/subscribers/{user_id}")
async def subscriber_detail(user_id: str):
    _require_admin()
    db = get_db()
    try:
        account = await db.accounts.find_one({"_id": ObjectId(user_id)}, {"password_hash": 0, "password_salt": 0})
    except Exception:
        account = None
    if not account:
        raise HTTPException(status_code=404, detail="Subscriber account was not found.")
    user_id = str(account["_id"])
    subscriptions = await db.subscriptions.find({"user_id": user_id}).sort("created_at", -1).to_list(500)
    payments = await db.payments.find({"user_id": user_id}, {"user_id": 0}).sort("created_at", -1).to_list(500)
    audits = await db.subscription_audit.find({"user_id": user_id}).sort("created_at", -1).to_list(500)
    access = await db.subscription_access.find_one({"_id": user_id})
    def clean(items):
        for item in items:
            item["id"] = str(item.pop("_id", ""))
            for key, value in list(item.items()):
                if isinstance(value, datetime):
                    item[key] = value.isoformat()
        return items
    return {
        "account": {"id": user_id, "username": account.get("username"), "name": account.get("name"), "email": account.get("email")},
        "status": await current_subscription_status(user_id),
        "subscriptions": clean(subscriptions), "payments": clean(payments), "audit": clean(audits),
        "access": clean([access])[0] if access else None,
    }


@router.get("/admin/payments")
async def list_payments(
    provider: str = Query("all", pattern="^(all|razorpay|paypal)$"),
    status: str = Query("all", pattern="^(all|pending|captured|failed|refunded)$"),
    limit: int = Query(100, ge=1, le=500), skip: int = Query(0, ge=0),
):
    _require_admin()
    query = {}
    if provider != "all":
        query["provider"] = provider
    if status != "all":
        query["status"] = status
    payments = await get_db().payments.find(query, {"user_id": 0}).sort("created_at", -1).skip(skip).limit(limit).to_list(limit)
    for payment in payments:
        payment["id"] = str(payment.pop("_id"))
        for field in ("created_at", "updated_at", "verified_at"):
            if payment.get(field):
                payment[field] = payment[field].isoformat()
    return {"items": payments, "skip": skip, "limit": limit}


@router.post("/admin/subscribers/{user_id}/grant")
async def grant_subscription(user_id: str, body: AccessActionRequest):
    admin = _require_admin()
    db = get_db()
    try:
        account = await db.accounts.find_one({"_id": ObjectId(user_id), "disabled": {"$ne": True}})
    except Exception:
        account = None
    if not account:
        raise HTTPException(status_code=404, detail="User account was not found.")
    now = datetime.now(timezone.utc)
    sub_id = f"admin_{ObjectId()}"
    audit = {"user_id": user_id, "admin_id": admin["id"], "action": "manual_grant", "reason": body.reason, "days": body.days, "outcome": "started", "created_at": now}
    audit_result = await db.subscription_audit.insert_one(audit)
    access = await apply_access_grant(user_id, sub_id, country_code=None, currency=None, amount_major=None, provider="admin", manual=True, days=body.days)
    await db.subscriptions.insert_one({
        "_id": sub_id, "user_id": user_id, "plan_id": PLAN_ID, "status": "active", "manual_grant": True,
        "payment_verified": False, "days": body.days, "started_at": access.get("last_grant_started_at"),
        "expires_at": access.get("expires_at"), "created_at": now, "updated_at": now,
    })
    await db.subscription_audit.update_one({"_id": audit_result.inserted_id}, {"$set": {"outcome": "completed", "processed_at": datetime.now(timezone.utc)}})
    return {"status": "active", "expires_at": access["expires_at"].isoformat(), "manual_grant": True}


@router.post("/admin/subscribers/{user_id}/extend")
async def extend_subscription(user_id: str, body: AccessActionRequest):
    admin = _require_admin()
    db = get_db()
    access_before = await db.subscription_access.find_one({"_id": user_id})
    if not access_before:
        raise HTTPException(status_code=404, detail="No subscription access record exists for this user.")
    grant_id = f"admin-extension:{ObjectId()}"
    now = datetime.now(timezone.utc)
    audit_result = await db.subscription_audit.insert_one({
        "user_id": user_id, "admin_id": admin["id"], "action": "manual_extension", "reason": body.reason,
        "days": body.days, "outcome": "started", "created_at": now,
    })
    access = await apply_access_grant(
        user_id, grant_id, country_code=access_before.get("country_code"), currency=access_before.get("currency"),
        amount_major=access_before.get("amount_major"), provider="admin", manual=True, days=body.days,
    )
    sub_id = grant_id
    await db.subscriptions.insert_one({
        "_id": sub_id, "user_id": user_id, "plan_id": PLAN_ID, "status": "active", "manual_grant": True,
        "payment_verified": False, "days": body.days, "started_at": access.get("last_grant_started_at"),
        "expires_at": access.get("expires_at"), "created_at": now, "updated_at": now,
    })
    await db.subscription_audit.update_one({"_id": audit_result.inserted_id}, {"$set": {"outcome": "completed", "processed_at": datetime.now(timezone.utc)}})
    return {"status": "active", "expires_at": access["expires_at"].isoformat(), "manual_grant": True}


@router.post("/admin/subscribers/{user_id}/revoke")
async def revoke_subscription(user_id: str, body: AccessActionRequest):
    admin = _require_admin()
    db = get_db()
    now = datetime.now(timezone.utc)
    audit_result = await db.subscription_audit.insert_one({"user_id": user_id, "admin_id": admin["id"], "action": "manual_revoke", "reason": body.reason, "outcome": "started", "created_at": now})
    result = await db.subscription_access.update_one({"_id": user_id}, {"$set": {"active": False, "revoked": True, "revoked_at": now, "updated_at": now}})
    if not result.matched_count:
        await db.subscription_audit.update_one({"_id": audit_result.inserted_id}, {"$set": {"outcome": "failed", "processed_at": datetime.now(timezone.utc)}})
        raise HTTPException(status_code=404, detail="No subscription access record exists for this user.")
    await db.subscriptions.update_many({"user_id": user_id, "status": "active"}, {"$set": {"status": "cancelled", "revoked_at": now, "updated_at": now}})
    await db.subscription_audit.update_one({"_id": audit_result.inserted_id}, {"$set": {"outcome": "completed", "processed_at": datetime.now(timezone.utc)}})
    return {"status": "revoked"}
