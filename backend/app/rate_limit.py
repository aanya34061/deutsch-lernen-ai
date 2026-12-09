"""Shared, database-backed request limits for expensive/public endpoints."""
import hashlib
import logging
import math
import os
import time
from datetime import datetime, timedelta, timezone

from fastapi import Request
from pymongo.errors import PyMongoError

from app.database import get_db
from app.config import settings
from app.security import current_user_id

logger = logging.getLogger("german_app.rate_limit")

# Fixed-window limits are shared across Vercel instances through MongoDB.
LIMITS = {
    "auth": (10, 60),
    "upload": (8, 60),
    "ai": (12, 60),
    "payment": (10, 60),
    "webhook": (120, 60),
}


class AIRequestLimitExceeded(Exception):
    """Raised before an AI provider call when an app-level daily cap is reached."""


async def reserve_ai_request() -> None:
    """Reserve one provider call against shared global and per-learner UTC-day limits."""
    user_id = current_user_id()
    now = datetime.now(timezone.utc)
    day_key = now.strftime("%Y-%m-%d")
    expires_at = (now.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=3))
    limits = (
        (f"{settings.MONGODB_DB_NAME}:ai-daily:user:{user_id}:{day_key}", min(max(1, settings.AI_MAX_USER_DAILY_REQUESTS), 20)),
        (f"{settings.MONGODB_DB_NAME}:ai-daily:global:{day_key}", min(max(1, settings.AI_MAX_GLOBAL_DAILY_REQUESTS), 120)),
    )
    collection = get_db().request_limits
    for bucket_id, limit in limits:
        try:
            bucket = await collection.find_one_and_update(
                {"_id": bucket_id},
                {"$inc": {"count": 1}, "$setOnInsert": {"expires_at": expires_at}},
                upsert=True,
                return_document=True,
            )
        except PyMongoError:
            logger.error("AI usage limit storage unavailable")
            raise
        if int((bucket or {}).get("count", 1)) > max(1, int(limit)):
            raise AIRequestLimitExceeded(
                "AI is temporarily unavailable because this account has reached today's request limit."
            )


def category_for(path: str) -> str | None:
    if path in {
        "/api/v1/subscription/webhooks/razorpay",
        "/api/v1/subscription/webhooks/paypal",
    }:
        return "webhook"
    if path in {
        "/api/v1/subscription/orders",
        "/api/v1/subscription/razorpay/verify",
        "/api/v1/subscription/paypal/capture",
    }:
        return "payment"
    if path in {
        "/api/v1/auth/register",
        "/api/v1/auth/login",
        "/api/v1/auth/google/start",
        "/api/v1/auth/google/callback",
    }:
        return "auth"
    if path == "/api/v1/library/upload":
        return "upload"
    if path == "/api/v1/library/links":
        return "upload"
    if path.startswith("/api/v1/library/") and path.endswith("/process/retry"):
        return "ai"
    if path.startswith("/api/v1/study/notes/") and path.endswith("/regenerate"):
        return "ai"
    if path.startswith("/api/v1/tutor/") and path.endswith(("/chat", "/generate")):
        return "ai"
    if path in {
        "/api/v1/practice/writing/evaluate",
        "/api/v1/practice/speaking/sessions",
        "/api/v1/practice/speaking/transcribe",
    } or path.startswith("/api/v1/practice/speaking/sessions/"):
        return "ai"
    return None


def client_key(request: Request) -> str:
    # Vercel overwrites x-forwarded-for at its edge. Do not trust arbitrary
    # forwarded headers from non-Vercel deployments.
    forwarded = request.headers.get("x-vercel-forwarded-for") if os.environ.get("VERCEL") == "1" else None
    remote = forwarded.split(",", 1)[0].strip() if forwarded else (request.client.host if request.client else "unknown")
    return hashlib.sha256(remote.encode("utf-8", errors="replace")).hexdigest()


async def enforce_request_limit(request: Request) -> tuple[bool, int]:
    category = category_for(request.url.path)
    if category is None:
        return True, 0
    limit, period = LIMITS[category]
    now = int(time.time())
    window = now // period
    bucket_id = f"{settings.MONGODB_DB_NAME}:{category}:{client_key(request)}:{window}"
    expires_at = datetime.fromtimestamp((window + 2) * period, timezone.utc)
    try:
        bucket = await get_db().request_limits.find_one_and_update(
            {"_id": bucket_id},
            {"$inc": {"count": 1}, "$setOnInsert": {"expires_at": expires_at}},
            upsert=True,
            return_document=True,
        )
    except PyMongoError:
        # A failed limit store must not silently turn off bot protection.
        logger.error("Request limit storage unavailable")
        raise
    count = int((bucket or {}).get("count", 1))
    return count <= limit, max(1, math.ceil((window + 1) * period - now))
