import pytest


@pytest.mark.asyncio
async def test_reject_unaccepted_policies(client):
    for version in [None, "outdated"]:
        body = {"username": "policytest", "password": "example-password"}
        if version:
            body["policy_version"] = version
        assert (await client.post("/api/v1/auth/register", json=body)).status_code == 422
        assert (await client.post("/api/v1/auth/google/start", json=body)).status_code == 422


@pytest.mark.asyncio
async def test_webhook_verification_requires_paypal_success(monkeypatch):
    from app.services import payment_service as service
    monkeypatch.setattr(service.settings, "PAYPAL_WEBHOOK_ID", "sandbox-id")
    headers = {"paypal-" + k: "test" for k in ["auth-algo", "cert-url", "transmission-id", "transmission-sig", "transmission-time"]}
    assert not await service.verify_paypal_webhook({}, {})
    for status in ["FAILURE", "SUCCESS"]:
        async def verify(method, path, json_body):
            assert path == "/v1/notifications/verify-webhook-signature"
            assert json_body["webhook_id"] == "sandbox-id"
            return {"verification_status": status}
        monkeypatch.setattr(service, "_paypal_request", verify)
        assert await service.verify_paypal_webhook(headers, {"id": "event"}) == (status == "SUCCESS")
