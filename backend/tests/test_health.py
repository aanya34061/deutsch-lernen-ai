import pytest
from app.database import REQUIRED_INDEXES

@pytest.mark.asyncio
async def test_root_endpoint(client):
    response = await client.get("/")
    assert response.status_code == 200
    data = response.json()
    assert data["version"] == "1.0.0"
    assert "health_check" in data

@pytest.mark.asyncio
async def test_health_endpoint(client):
    response = await client.get("/api/v1/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] in ["healthy", "degraded"]
    assert "database" in data
    assert data["database"]["status"] == "connected"
    assert "ai_engine" in data
    assert "speech" in data


@pytest.mark.asyncio
async def test_health_is_not_ready_when_required_indexes_failed(client, monkeypatch):
    async def failed_index_health():
        return {
            "status": "connected",
            "database": "isolated_test_database",
            "indexes": {
                "status": "failed",
                "required": len(REQUIRED_INDEXES),
                "initialized": len(REQUIRED_INDEXES) - 1,
                "failed": 1,
                "failures": [{"index": "accounts.username_unique", "exception": "OperationFailure"}],
            },
        }

    monkeypatch.setattr("app.routers.health.check_db_health", failed_index_health)

    response = await client.get("/api/v1/health")

    assert response.status_code == 503
    assert response.json()["status"] == "degraded"
    assert response.json()["database"]["indexes"]["status"] == "failed"
