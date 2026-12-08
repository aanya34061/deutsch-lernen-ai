from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.services import subscription_service


@pytest.mark.asyncio
async def test_subscription_status_handles_legacy_naive_mongodb_utc_datetimes(monkeypatch):
    expires_at = datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(days=30)
    started_at = datetime.now(timezone.utc).replace(tzinfo=None)
    db = SimpleNamespace(
        subscription_access=SimpleNamespace(find_one=AsyncMock(return_value={
            "_id": "learner-1", "active": True, "revoked": False,
            "expires_at": expires_at, "last_grant_started_at": started_at,
        })),
        subscriptions=SimpleNamespace(find_one=AsyncMock(return_value=None)),
    )
    monkeypatch.setattr(subscription_service, "get_db", lambda: db)

    status = await subscription_service.current_subscription_status("learner-1")

    assert status["is_active"] is True
    assert status["status"] == "active"
    assert status["expires_at"].endswith("+00:00")
    assert status["started_at"].endswith("+00:00")
