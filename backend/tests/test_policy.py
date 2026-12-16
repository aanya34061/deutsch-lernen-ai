import pytest


@pytest.mark.asyncio
async def test_reject_unaccepted_policies(client):
    for version in [None, "outdated"]:
        body = {"username": "policytest", "password": "example-password"}
        if version:
            body["policy_version"] = version
        assert (await client.post("/api/v1/auth/register", json=body)).status_code == 422
        assert (await client.post("/api/v1/auth/google/start", json=body)).status_code == 422
