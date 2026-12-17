from datetime import datetime, timedelta, timezone

import pytest
from httpx import ASGITransport, AsyncClient

from app.database import get_db
from app.main import app

VERSION = "2026-12-17.rc1"


@pytest.mark.asyncio
async def test_family(client, monkeypatch):
    from app.config import settings
    monkeypatch.setattr(settings, "FAMILY_REGISTRATION_ENABLED", False)
    consent = {"consent": True, "policy_version": VERSION}
    for path in ("google/start", "register"):
        r = await client.post("/api/v1/auth/"+path, json={**consent, "age_band": "child", "username":"student", "password":"a-long-password"})
        assert r.status_code == 422
    family = "/api/v1/auth/family"
    assert (await client.post(family, json=consent)).status_code == 403
    await get_db().guardian_reviews.insert_one({"_id":client.user_id, "expires":datetime.now(timezone.utc)+timedelta(hours=1)})
    assert not (await client.get(family)).json()["approved"]
    assert (await client.post(family,json=consent)).status_code == 403
    monkeypatch.setattr(settings, "FAMILY_REGISTRATION_ENABLED", True)
    assert (await client.post(family,json={**consent,"consent":False})).status_code == 422
    created = await client.post(family,json=consent)
    assert created.status_code == 201
    assert (await client.post(family,json=consent)).status_code == 403
    monkeypatch.setattr(settings, "FAMILY_REGISTRATION_ENABLED", False)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as child:
        profile = (await child.post("/api/v1/auth/login",json=created.json())).json()
        child.headers["X-CSRF-Token"] = profile["csrf_token"]
        assert profile["age_band"] == "child"
        assert (await child.get("/api/v1/lessons")).status_code == 200
        for path in ("auth/google/start", "auth/google/callback", "auth/register", "auth/eligibility","auth/family","subscription/orders","practice/speaking/transcribe","library/upload","tutor/chat","dashboard/activity"):
            assert (await child.post("/api/v1/"+path,json={})).status_code == 403
        path = family+"/"+profile["username"]
        assert (await client.post(path+"/withdraw")).status_code == 200
        assert (await child.get("/api/v1/lessons")).status_code == 401
        assert (await client.post(path+"/delete")).status_code == 200
        assert (await client.get(family)).json()["profiles"] == []


@pytest.mark.asyncio
async def test_india_launch(client):
    assert (await client.get("/api/v1/subscription/pricing?country_code=DE")).status_code == 403
    assert (await client.post("/api/v1/subscription/orders",json={"country_code":"US","quote_id":"0"*24,"policy_version":VERSION})).status_code == 403
    r = await client.get("/api/v1/subscription/pricing?country_code=IN")
    assert r.json()["amount_minor"] == 9900 and not r.json()["auto_renew"]
