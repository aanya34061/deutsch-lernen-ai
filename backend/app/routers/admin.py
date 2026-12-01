from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, HTTPException, Query

from app.config import settings
from app.database import get_db
from app.security import current_user
from app.services.ollama_service import OllamaService

router = APIRouter(prefix="/admin", tags=["Admin"])


def _require_admin():
    user = current_user()
    if user.get("username", "").lower() not in settings.admin_username_list:
        raise HTTPException(status_code=403, detail="Admin access is required.")


@router.post("/page-view", status_code=202)
async def record_page_view(payload: dict):
    """Record one authenticated page visit without storing URL query strings."""
    user = current_user()
    path = payload.get("path")
    if not isinstance(path, str) or not path.startswith("/") or len(path) > 180:
        raise HTTPException(status_code=400, detail="A valid page path is required.")
    await get_db().admin_page_views.insert_one({
        "user_id": user["id"],
        "path": path,
        "visited_at": datetime.now(timezone.utc),
    })
    return {"recorded": True}


@router.get("/overview")
async def get_admin_overview(days: int = Query(30, ge=7, le=90)):
    _require_admin()
    db = get_db()
    now = datetime.now(timezone.utc)
    start = now - timedelta(days=days)
    month_ago = now - timedelta(days=30)

    total_accounts = await db.accounts.count_documents({"disabled": {"$ne": True}})
    new_accounts = await db.accounts.count_documents({"created_at": {"$gte": start}})
    active_accounts = len(await db.sessions.distinct("account_id", {"created_at": {"$gte": month_ago}}))
    views = await db.admin_page_views.count_documents({"visited_at": {"$gte": start}})
    visitors = len(await db.admin_page_views.distinct("user_id", {"visited_at": {"$gte": start}}))
    ai_requests = await db.admin_ai_usage.count_documents({"created_at": {"$gte": start}})
    content_counts = {
        "study_materials": await db.materials.count_documents({"is_seeded": {"$ne": True}}),
        "published_lessons": await db.curriculum_lessons.count_documents({"publication_status": "published"}),
        "saved_vocabulary": await db.vocabulary.count_documents({"is_seeded": {"$ne": True}}),
        "tutor_conversations": await db.conversations.count_documents({"is_seeded": {"$ne": True}}),
    }
    ai_recent = await db.admin_ai_usage.find({"created_at": {"$gte": start}}, {"_id": 0}).sort("created_at", -1).limit(20).to_list(20)
    accounts = await db.accounts.find(
        {"disabled": {"$ne": True}},
        {"username": 1, "name": 1, "auth_provider": 1, "created_at": 1, "role": 1},
    ).sort("created_at", -1).limit(20).to_list(20)

    try:
        ai_status = await OllamaService.check_status()
    except Exception:
        ai_status = {"status": "unavailable", "is_ready": False}

    return {
        "period_days": days,
        "generated_at": now.isoformat(),
        "metrics": {
            "total_accounts": total_accounts,
            "active_accounts_30d": active_accounts,
            "new_accounts": new_accounts,
            "page_views": views,
            "unique_visitors": visitors,
            "ai_requests": ai_requests,
            "ai_cost": None,
            "revenue": None,
            "paid_subscribers": None,
            "billing_connected": False,
        },
        "content": content_counts,
        "ai": {
            "provider": settings.AI_PROVIDER,
            "model": settings.AI_MODEL if settings.AI_PROVIDER != "ollama" else settings.OLLAMA_MODEL,
            "status": ai_status,
            "requests": [
                {**item, "created_at": item["created_at"].isoformat() if item.get("created_at") else None}
                for item in ai_recent
            ],
        },
        "accounts": [
            {
                "username": item.get("username"),
                "name": item.get("name") or item.get("username"),
                "provider": item.get("auth_provider", "local"),
                "role": "admin" if item.get("username", "").lower() in settings.admin_username_list else "learner",
                "created_at": item["created_at"].isoformat() if item.get("created_at") else None,
            }
            for item in accounts
        ],
        "tracking": {
            "page_views_since": start.isoformat(),
            "ai_usage_tracking_since": "tracking enabled from this release; older usage is not backfilled",
            "financial_metrics": "Connect a billing provider to report subscriptions, revenue, refunds, and fees.",
        },
    }
