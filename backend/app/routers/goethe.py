from typing import Optional

from fastapi import APIRouter, HTTPException, Query

from app.models.goethe import AttemptSaveRequest
from app.services import goethe_service as service

router = APIRouter(prefix="/goethe", tags=["Goethe-format exam preparation"])
admin_router = APIRouter(prefix="/admin/goethe", tags=["Admin Goethe mock tests"])


@router.get("/levels")
async def get_levels():
    return await service.get_levels()


@router.get("/tests")
async def list_tests(level: Optional[str] = Query(None)):
    return await service.list_tests(level)


@router.get("/tests/{test_id}")
async def get_test(test_id: str):
    from app.database import get_db
    from app.security import current_user_id
    from app.services.subscription_service import has_active_subscription

    test = await get_db().goethe_mock_tests.find_one({"test_id": test_id, "status": "published"})
    if not test:
        raise HTTPException(status_code=404, detail="This mock test is not available.")
    if (test.get("is_premium") or test.get("test_number", 1) > 3) and not await has_active_subscription(current_user_id()):
        raise HTTPException(status_code=403, detail={"code": "premium_required", "message": "This additional mock test requires Premium."})
    return service.public_test(test)


@router.post("/tests/{test_id}/start")
async def start_attempt(test_id: str):
    return await service.start_attempt(test_id)


@router.get("/attempts/{attempt_id}")
async def get_attempt(attempt_id: str):
    return await service.get_attempt(attempt_id)


@router.put("/attempts/{attempt_id}/save")
async def save_attempt(attempt_id: str, payload: AttemptSaveRequest):
    return await service.save_attempt(attempt_id, payload.answers)


@router.post("/attempts/{attempt_id}/submit")
async def submit_attempt(attempt_id: str, payload: AttemptSaveRequest):
    return await service.submit_attempt(attempt_id, payload.answers)


@router.get("/attempts/{attempt_id}/result")
async def get_result(attempt_id: str):
    attempt = await service.get_attempt(attempt_id)
    if attempt["status"] != "submitted":
        raise HTTPException(status_code=409, detail="Submit this mock test before viewing its result.")
    return {"attempt_id": attempt_id, **attempt["result"]}


@router.get("/progress")
async def get_progress():
    return {"levels": (await service.get_levels())["levels"], "history": await service.attempt_history()}


@admin_router.get("/tests")
async def admin_list_tests(level: Optional[str] = Query(None), status: Optional[str] = Query(None)):
    return await service.admin_list_tests(level, status)


@admin_router.get("/overview")
async def admin_overview():
    return await service.admin_overview()


@admin_router.post("/tests/generate")
async def generate_test(level: str, theme: Optional[str] = Query(None, max_length=120)):
    normalized = level.upper()
    if normalized not in service.LEVELS:
        raise HTTPException(status_code=422, detail="Level must be A1, A2, or B1.")
    return await service.generate_admin_test(normalized, theme)


@admin_router.post("/tests")
async def create_test(payload: dict):
    from app.models.goethe import CreateMockTestRequest
    body = CreateMockTestRequest.model_validate(payload)
    return await service.admin_create_test(body.level, body.title, body.modules)


@admin_router.patch("/tests/{test_id}")
async def update_test(test_id: str, payload: dict):
    from app.models.goethe import UpdateMockTestRequest
    body = UpdateMockTestRequest.model_validate(payload)
    return await service.admin_update_test(test_id, body.model_dump(exclude_unset=True))


@admin_router.post("/tests/{test_id}/publish")
async def publish_test(test_id: str):
    return await service.admin_set_test_status(test_id, "published")


@admin_router.post("/tests/{test_id}/archive")
async def archive_test(test_id: str):
    return await service.admin_set_test_status(test_id, "archived")
