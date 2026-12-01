"""Small shared request limiter for public authentication endpoints."""
import hashlib
import math
import os
import time
from datetime import datetime, timezone

from fastapi import Request
from pymongo.errors import PyMongoError

from app.config import settings
from app.database import get_db


def category_for(path: str) -> str | None:
    if path in {
        "/api/v1/auth/register", "/api/v1/auth/login",
        "/api/v1/auth/google/start", "/api/v1/auth/google/callback",
    }:
        return "auth"
    return None


def client_key(request: Request) -> str:
    forwarded = request.headers.get("x-vercel-forwarded-for") if os.environ.get("VERCEL") == "1" else None
    remote = forwarded.split(",", 1)[0].strip() if forwarded else (request.client.host if request.client else "unknown")
    return hashlib.sha256(remote.encode("utf-8", errors="replace")).hexdigest()


async def enforce_request_limit(request: Request) -> tuple[bool, int]:
    if category_for(request.url.path) != "auth":
        return True, 0
    period, limit = 60, 10
    now = int(time.time())
    window = now // period
    bucket_id = f"{settings.MONGODB_DB_NAME}:auth:{client_key(request)}:{window}"
    expires_at = datetime.fromtimestamp((window + 2) * period, timezone.utc)
    try:
        bucket = await get_db().request_limits.find_one_and_update(
            {"_id": bucket_id},
            {"$inc": {"count": 1}, "$setOnInsert": {"expires_at": expires_at}},
            upsert=True,
            return_document=True,
        )
    except PyMongoError:
        raise
    count = int((bucket or {}).get("count", 1))
    return count <= limit, max(1, math.ceil((window + 1) * period - now))
