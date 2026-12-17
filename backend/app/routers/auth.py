import hashlib
import hmac
import secrets
from datetime import datetime, timezone
from typing import Optional, Literal
from bson import ObjectId

from fastapi import APIRouter, HTTPException, Request, Response, status
from pydantic import BaseModel, Field
from pymongo.errors import DuplicateKeyError

from app.config import settings
from app.database import get_db
from app.security import create_session, current_user, migrate_legacy_default_records, public_account
from app.services.google_auth_service import (
    OAUTH_STATE_COOKIE_NAME,
    OAUTH_STATE_TTL_SECONDS,
    consume_oauth_state,
    create_google_authorization_request,
    exchange_google_code,
    find_or_create_google_account,
    is_google_auth_configured,
    verify_google_id_token,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])
_PASSWORD_ITERATIONS = 310_000


class Credentials(BaseModel):
    username: str = Field(min_length=3, max_length=40, pattern=r"^[A-Za-z0-9_.-]+$")
    password: str = Field(min_length=12, max_length=128)
    name: Optional[str] = Field(default=None, min_length=1, max_length=80)


from app.policy import PolicyVersion, acceptance


class Registration(Credentials):
    age_band: Literal["adult"]
    policy_version: PolicyVersion


class GoogleStartRequest(BaseModel):
    age_band: Literal["adult"]
    policy_version: PolicyVersion
    redirect_to: Optional[str] = Field(default="/", max_length=256)
    redirect_uri: Optional[str] = Field(default=None, max_length=512)


class GoogleCallbackRequest(BaseModel):
    code: Optional[str] = Field(default=None, max_length=2048)
    state: Optional[str] = Field(default=None, max_length=512)
    error: Optional[str] = Field(default=None, max_length=128)


def _password_hash(password: str, salt: bytes) -> str:
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, _PASSWORD_ITERATIONS).hex()


def _secure_auth_cookies() -> bool:
    return settings.APP_ENV.lower() == "production" or (settings.VERCEL_ENV or "").lower() in {"preview", "production"}


def _set_auth_cookies(response: Response, token: str, csrf: str) -> None:
    secure = _secure_auth_cookies()
    common = {"secure": secure, "samesite": "strict", "path": "/", "max_age": settings.SESSION_TTL_DAYS * 86400}
    response.set_cookie(settings.SESSION_COOKIE_NAME, token, httponly=True, **common)
    response.set_cookie("deutsch_csrf", csrf, httponly=False, **common)


def _set_csrf_cookie(response: Response, csrf: str) -> None:
    response.set_cookie(
        "deutsch_csrf", csrf, httponly=False, secure=_secure_auth_cookies(),
        samesite="strict", path="/", max_age=settings.SESSION_TTL_DAYS * 86400,
    )


def _set_oauth_state_cookie(response: Response, browser_binding: str) -> None:
    response.set_cookie(
        OAUTH_STATE_COOKIE_NAME,
        browser_binding,
        httponly=True,
        secure=_secure_auth_cookies(),
        samesite="lax",
        path="/",
        max_age=OAUTH_STATE_TTL_SECONDS,
    )


def _clear_oauth_state_cookie(response: Response) -> None:
    response.delete_cookie(
        OAUTH_STATE_COOKIE_NAME,
        path="/",
        secure=_secure_auth_cookies(),
        httponly=True,
        samesite="lax",
    )


@router.post("/register", status_code=status.HTTP_201_CREATED)
async def register(data: Registration, response: Response):
    username = data.username.strip().lower()
    salt = secrets.token_bytes(16)
    account = {
        "age_band": data.age_band,
        "policy_acceptance": acceptance(data.policy_version, "registration"),
        "username": username,
        "name": (data.name or username).strip(),
        "password_salt": salt.hex(),
        "password_hash": _password_hash(data.password, salt),
        "password_iterations": _PASSWORD_ITERATIONS,
        "auth_provider": "local",
        "auth_providers": ["local"],
        "role": "learner",
        "current_level": "A1",
        "target_level": "B1",
        "created_at": datetime.now(timezone.utc),
        "disabled": False,
    }
    try:
        result = await get_db().accounts.insert_one(account)
    except DuplicateKeyError:
        raise HTTPException(status_code=409, detail="That username is already registered.")
    account["_id"] = result.inserted_id
    await migrate_legacy_default_records(result.inserted_id)
    account = await get_db().accounts.find_one({"_id": result.inserted_id})
    token, csrf, _ = await create_session(result.inserted_id)
    _set_auth_cookies(response, token, csrf)
    return {**public_account(account), "csrf_token": csrf}


@router.post("/login")
async def login(data: Credentials, response: Response):
    username = data.username.strip().lower()
    account = await get_db().accounts.find_one({"username": username, "disabled": {"$ne": True}})
    valid = False
    if account:
        try:
            salt = bytes.fromhex(account["password_salt"])
            actual = _password_hash(data.password, salt)
            valid = hmac.compare_digest(actual, account["password_hash"])
        except (KeyError, ValueError):
            valid = False
    if not valid:
        raise HTTPException(status_code=401, detail="Username or password is incorrect.")
    token, csrf, _ = await create_session(account["_id"])
    _set_auth_cookies(response, token, csrf)
    return {**public_account(account), "csrf_token": csrf}


@router.get("/google/config")
async def google_config():
    return {
        "enabled": is_google_auth_configured(),
        "client_id": settings.GOOGLE_CLIENT_ID.strip() if is_google_auth_configured() else None,
    }


@router.post("/google/start")
async def google_start(request: Request, response: Response, data: GoogleStartRequest):
    payload = data
    authorization_url, browser_binding = await create_google_authorization_request(
        request,
        redirect_to=payload.redirect_to,
        requested_redirect_uri=payload.redirect_uri,
        policy_acceptance=acceptance(payload.policy_version, "google"),
    )
    _set_oauth_state_cookie(response, browser_binding)
    return {"authorization_url": authorization_url}


@router.post("/google/callback")
async def google_callback(data: GoogleCallbackRequest, request: Request, response: Response):
    if not is_google_auth_configured():
        _clear_oauth_state_cookie(response)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Google sign-in is not configured on this server.",
        )

    browser_binding = request.cookies.get(OAUTH_STATE_COOKIE_NAME)
    _clear_oauth_state_cookie(response)

    state_doc = await consume_oauth_state(data.state, browser_binding)

    if data.error:
        if data.error == "access_denied":
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Google sign-in was cancelled.")
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Google sign-in failed. Please try again.")

    if not data.code or not data.code.strip():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Missing Google authorization code.")

    if (state_doc.get("policy_acceptance") or {}).get("version") != "2026-12-17.rc1":
        raise HTTPException(400, "Restart Google sign-in to confirm eligibility.")
    raw_id_token = await exchange_google_code(
        code=data.code.strip(),
        code_verifier=state_doc["code_verifier"],
        redirect_uri=state_doc["redirect_uri"],
    )
    profile = await verify_google_id_token(raw_id_token, state_doc["nonce_hash"])
    if not state_doc.get("policy_acceptance"):
        raise HTTPException(status_code=400, detail="Restart Google sign-in to review the current terms.")
    account, is_new_user = await find_or_create_google_account(profile)
    if is_new_user:
        await get_db().accounts.update_one({"_id": account["_id"]}, {"$set": {"policy_acceptance": state_doc["policy_acceptance"]}})

    token, csrf, _ = await create_session(account["_id"])
    _set_auth_cookies(response, token, csrf)
    return {
        **public_account(account),
        "csrf_token": csrf,
        "redirect_to": state_doc.get("redirect_to", "/"),
        "is_new_user": is_new_user,
    }


@router.get("/me")
async def me():
    return current_user()


@router.get("/csrf")
async def refresh_csrf(request: Request, response: Response):
    token = request.cookies.get(settings.SESSION_COOKIE_NAME)
    if not token:
        raise HTTPException(status_code=401, detail="Please log in to continue.")
    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    csrf = secrets.token_urlsafe(32)
    result = await get_db().sessions.update_one(
        {"token_hash": token_hash}, {"$set": {"csrf_hash": hashlib.sha256(csrf.encode("utf-8")).hexdigest()}}
    )
    if not result.matched_count:
        raise HTTPException(status_code=401, detail="Your session has expired. Please log in again.")
    _set_csrf_cookie(response, csrf)
    return {"csrf_token": csrf}


@router.post("/logout")
async def logout(request: Request, response: Response):
    token = request.cookies.get(settings.SESSION_COOKIE_NAME)
    if token:
        token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
        await get_db().sessions.delete_one({"token_hash": token_hash})
    response.delete_cookie(settings.SESSION_COOKIE_NAME, path="/", secure=_secure_auth_cookies(), httponly=True, samesite="strict")
    response.delete_cookie("deutsch_csrf", path="/", secure=_secure_auth_cookies(), httponly=False, samesite="strict")
    return {"success": True}


class AdultDeclaration(BaseModel):
    age_band: Literal["adult"]
    policy_version: PolicyVersion


@router.post("/eligibility")
async def eligibility(data: AdultDeclaration):
    result = await get_db().accounts.update_one(
        {"_id": ObjectId(current_user()["id"]), "age_band": {"$exists": False}},
        {"$set": {"age_band": data.age_band, "policy_acceptance": acceptance(data.policy_version, "eligibility")}},
    )
    if not result.modified_count:
        raise HTTPException(409, "Eligibility already recorded.")
    return {"updated": True}


class GuardianConsent(BaseModel):
    policy_version: PolicyVersion
    consent: Literal[True]


@router.get("/family")
async def family():
    db = get_db()
    owner = current_user()["id"]
    profiles = await db.accounts.find({"guardian_id": owner}, {"username": 1, "withdrawn": 1, "_id": 0}).to_list(100)
    enabled = settings.FAMILY_REGISTRATION_ENABLED
    review = enabled and await db.guardian_reviews.find_one({"_id": owner, "expires": {"$gt": datetime.now(timezone.utc)}})
    return {"registration_enabled": enabled, "profiles": profiles, "approved": bool(review), "reference": owner}


@router.post("/family", status_code=201)
async def new_profile(data: GuardianConsent):
    if not settings.FAMILY_REGISTRATION_ENABLED:
        raise HTTPException(403, "New family registrations are closed.")
    db = get_db()
    owner = current_user()["id"]
    # Each independently verified relationship permits exactly one creation.
    review = await db.guardian_reviews.find_one_and_delete(
        {"_id": owner, "expires": {"$gt": datetime.now(timezone.utc)}})
    if not review:
        raise HTTPException(403, "Complete guardian verification before creating a profile.")
    password = secrets.token_urlsafe(18)
    salt = secrets.token_bytes(16)
    username = "study_" + secrets.token_hex(10)
    await db.accounts.insert_one({
        "username": username, "name": "Learner", "role": "learner", "age_band": "child",
        "guardian_id": owner, "guardian_review": review,
        "guardian_consent": acceptance(data.policy_version, "family_lessons"),
        "password_hash": _password_hash(password, salt), "password_salt": salt.hex(),
        "password_iterations": _PASSWORD_ITERATIONS, "auth_provider": "local",
        "created_at": datetime.now(timezone.utc), "disabled": False,
    })
    return {"username": username, "password": password}


@router.post("/family/{username}/{action}")
async def manage_profile(username: str, action: Literal["withdraw", "delete"]):
    db = get_db()
    owned = {"username": username, "guardian_id": current_user()["id"], "age_band": "child"}
    profile = await db.accounts.find_one_and_update(owned, {"$set": {"disabled": True, "withdrawn": True}})
    if not profile:
        raise HTTPException(404, "Profile unavailable.")
    await db.sessions.delete_many({"account_id": profile["_id"]})
    if action == "delete":
        # Family profiles have read-only curriculum access and no server-side study history.
        await db.accounts.delete_one({**owned, "_id": profile["_id"]})
    return {"action": action}
