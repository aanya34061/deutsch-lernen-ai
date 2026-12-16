import base64
import hashlib
import hmac
import logging
import re
import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional
from urllib.parse import urlencode, urlsplit

import anyio
import httpx
from fastapi import HTTPException, Request, status
from google.auth.exceptions import GoogleAuthError
from google.auth.transport import requests as google_requests
from google.oauth2 import id_token as google_id_token
from pymongo.errors import DuplicateKeyError

from app.config import settings
from app.database import get_db
from app.security import migrate_legacy_default_records, normalize_origin, resolve_request_origin

logger = logging.getLogger("german_app.google_auth")

GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_ISSUERS = frozenset({"accounts.google.com", "https://accounts.google.com"})
OAUTH_STATE_COOKIE_NAME = "deutsch_oauth_state"
OAUTH_STATE_TTL_SECONDS = 600
OAUTH_CALLBACK_PATH = "/auth/google/callback"
_USERNAME_SANITIZE_RE = re.compile(r"[^a-z0-9_.-]+")


def is_google_auth_configured() -> bool:
    return bool(
        (settings.GOOGLE_CLIENT_ID or "").strip()
        and (settings.GOOGLE_CLIENT_SECRET or "").strip()
    )


def _hash_secret(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def validate_redirect_to(redirect_to: Optional[str]) -> str:
    """Allow only safe, relative in-app paths for post-login navigation."""
    if not redirect_to:
        return "/"
    cleaned = redirect_to.strip()
    if not cleaned:
        return "/"
    if any(ch in cleaned for ch in ("\r", "\n", "\x00", "\\")):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid redirect destination.")
    parsed = urlsplit(cleaned)
    if parsed.scheme or parsed.netloc or not cleaned.startswith("/") or cleaned.startswith("//"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid redirect destination.")
    return cleaned


def _is_local_host(hostname: Optional[str]) -> bool:
    return hostname in {"localhost", "127.0.0.1"}


def _validate_redirect_uri(uri: str, allowed_origins: set[str]) -> str:
    parsed = urlsplit(uri)
    if not parsed.scheme or not parsed.netloc or parsed.query or parsed.fragment:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid OAuth redirect URI.")
    origin = f"{parsed.scheme}://{parsed.netloc}"
    is_prod = settings.APP_ENV.lower() == "production"
    if is_prod and (parsed.scheme != "https" or _is_local_host(parsed.hostname)):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Production OAuth redirect URI must use a non-local HTTPS origin.")
    if not is_prod and parsed.scheme not in {"http", "https"}:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid OAuth redirect URI scheme.")

    if uri in settings.google_allowed_redirect_uri_list:
        return uri
    if origin in allowed_origins and parsed.path == OAUTH_CALLBACK_PATH:
        return uri
    raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="OAuth redirect URI is not allowed.")


def resolve_redirect_uri(request: Request, requested_redirect_uri: Optional[str] = None) -> str:
    request_origin = resolve_request_origin(request)
    allowed_origins = {normalize_origin(origin) for origin in settings.cors_origin_list if normalize_origin(origin)}
    if request_origin:
        allowed_origins.add(request_origin)

    origin_header = normalize_origin(request.headers.get("origin") or "")
    base_origin = origin_header if origin_header in allowed_origins else request_origin
    same_origin_uri = f"{base_origin}{OAUTH_CALLBACK_PATH}"

    if requested_redirect_uri:
        requested_uri = requested_redirect_uri.strip()
        if requested_uri != same_origin_uri:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="OAuth callback must use the same origin as the sign-in page.",
            )
        return _validate_redirect_uri(requested_uri, allowed_origins)

    if settings.GOOGLE_REDIRECT_URI and settings.GOOGLE_REDIRECT_URI.strip():
        configured_uri = settings.GOOGLE_REDIRECT_URI.strip()
        if configured_uri == same_origin_uri:
            return _validate_redirect_uri(configured_uri, allowed_origins)

    # OAuth state is bound to a host-only cookie. Returning to another Vercel
    # alias means the browser will not send that cookie to the callback host.
    return _validate_redirect_uri(same_origin_uri, allowed_origins)


async def create_google_authorization_request(
    request: Request,
    policy_acceptance: Optional[dict] = None,
    redirect_to: Optional[str] = None,
    requested_redirect_uri: Optional[str] = None,
) -> tuple[str, str]:
    if not is_google_auth_configured():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Google sign-in is not configured on this server.",
        )

    safe_redirect_to = validate_redirect_to(redirect_to)
    redirect_uri = resolve_redirect_uri(request, requested_redirect_uri)

    state = secrets.token_urlsafe(32)
    nonce = secrets.token_urlsafe(32)
    code_verifier = secrets.token_urlsafe(48)
    code_challenge = (
        base64.urlsafe_b64encode(hashlib.sha256(code_verifier.encode("ascii")).digest())
        .rstrip(b"=")
        .decode("ascii")
    )
    browser_binding = secrets.token_urlsafe(32)

    now = datetime.now(timezone.utc)
    await get_db().oauth_states.insert_one({
        "state_hash": _hash_secret(state),
        "nonce_hash": _hash_secret(nonce),
        "code_verifier": code_verifier,
        "redirect_uri": redirect_uri,
        "redirect_to": safe_redirect_to,
        "policy_acceptance": policy_acceptance,
        "browser_binding_hash": _hash_secret(browser_binding),
        "created_at": now,
        "expires_at": now + timedelta(seconds=OAUTH_STATE_TTL_SECONDS),
    })

    params = {
        "client_id": settings.GOOGLE_CLIENT_ID.strip(),
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": "openid email profile",
        "state": state,
        "nonce": nonce,
        "code_challenge": code_challenge,
        "code_challenge_method": "S256",
        "prompt": "select_account",
    }
    return f"{GOOGLE_AUTH_URL}?{urlencode(params)}", browser_binding


async def consume_oauth_state(state: Optional[str], browser_binding: Optional[str]) -> dict:
    if not state or not browser_binding:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Google sign-in session could not be verified. Please try again.",
        )

    now = datetime.now(timezone.utc)
    state_doc = await get_db().oauth_states.find_one_and_delete({
        "state_hash": _hash_secret(state),
        "expires_at": {"$gt": now},
    })
    if not state_doc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Google sign-in session expired or is invalid. Please try again.",
        )

    if not hmac.compare_digest(state_doc.get("browser_binding_hash", ""), _hash_secret(browser_binding)):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Google sign-in session could not be verified. Please try again.",
        )
    return state_doc


async def exchange_google_code(code: str, code_verifier: str, redirect_uri: str) -> str:
    payload = {
        "code": code,
        "client_id": settings.GOOGLE_CLIENT_ID.strip(),
        "client_secret": settings.GOOGLE_CLIENT_SECRET.strip(),
        "redirect_uri": redirect_uri,
        "grant_type": "authorization_code",
        "code_verifier": code_verifier,
    }
    try:
        async with httpx.AsyncClient(timeout=10.0, trust_env=False) as http_client:
            token_response = await http_client.post(
                GOOGLE_TOKEN_URL,
                data=payload,
                headers={"Accept": "application/json"},
            )
    except httpx.HTTPError as exc:
        logger.warning("Google token exchange request failed (%s).", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Could not reach Google authentication service. Please try again.",
        ) from exc

    if token_response.status_code != 200:
        logger.warning("Google token exchange rejected with status %s.", token_response.status_code)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Google authentication failed. Please try again.",
        )

    try:
        token_data = token_response.json()
    except ValueError as exc:
        logger.warning("Google token exchange returned malformed JSON.")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Received an invalid response from Google. Please try again.",
        ) from exc

    raw_id_token = token_data.get("id_token") if isinstance(token_data, dict) else None
    if not isinstance(raw_id_token, str) or not raw_id_token.strip():
        logger.warning("Google token exchange omitted id_token.")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Google did not return a valid identity token.",
        )
    return raw_id_token.strip()


def _verify_google_id_token_sync(raw_id_token: str, client_id: str) -> dict:
    return google_id_token.verify_oauth2_token(
        raw_id_token,
        google_requests.Request(),
        audience=client_id,
    )


def _sanitize_picture_url(value: object) -> Optional[str]:
    if not isinstance(value, str):
        return None
    trimmed = value.strip()
    if not trimmed or len(trimmed) > 500:
        return None
    parsed = urlsplit(trimmed)
    if parsed.scheme != "https" or not parsed.netloc:
        return None
    return trimmed


async def verify_google_id_token(raw_id_token: str, expected_nonce_hash: str) -> dict:
    client_id = (settings.GOOGLE_CLIENT_ID or "").strip()
    if not client_id:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Google sign-in is not configured on this server.",
        )

    try:
        claims = await anyio.to_thread.run_sync(
            _verify_google_id_token_sync, raw_id_token, client_id
        )
    except (ValueError, GoogleAuthError) as exc:
        logger.warning("Google ID token verification failed (%s).", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Google identity verification failed. Please sign in again.",
        ) from exc

    if not isinstance(claims, dict):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Google identity verification failed. Please sign in again.",
        )

    if claims.get("iss") not in GOOGLE_ISSUERS:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Google token issuer is invalid.",
        )

    if claims.get("aud") != client_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Google token audience is invalid.",
        )

    nonce_claim = claims.get("nonce")
    if (
        not isinstance(nonce_claim, str)
        or not nonce_claim
        or not hmac.compare_digest(_hash_secret(nonce_claim), expected_nonce_hash)
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Google login nonce verification failed. Please try again.",
        )

    if claims.get("email_verified") is not True:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your Google email address must be verified before signing in.",
        )

    sub = str(claims.get("sub") or "").strip()
    email = str(claims.get("email") or "").strip().lower()
    if not sub or not email or "@" not in email:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Google account is missing required email or user identifier.",
        )

    fallback_name = email.split("@", 1)[0]
    name = str(claims.get("name") or "").strip()[:80] or fallback_name[:80]
    picture = _sanitize_picture_url(claims.get("picture"))

    return {
        "sub": sub,
        "email": email,
        "email_verified": True,
        "name": name,
        "picture": picture,
    }


def _username_base_from_email(email: str) -> str:
    local_part = email.split("@", 1)[0].lower()
    cleaned = _USERNAME_SANITIZE_RE.sub("_", local_part).strip("._-")
    if len(cleaned) < 3:
        cleaned = f"learner_{cleaned}" if cleaned else "learner"
    return cleaned[:31]


async def _update_existing_google_account(account: dict, profile: dict, link_google: bool) -> dict:
    if account.get("age_band") == "child" or account.get("disabled") is True:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This account is unavailable. Please contact support.",
        )

    updates: dict = {"last_login_at": datetime.now(timezone.utc)}
    if link_google:
        updates["google_sub"] = profile["sub"]
    if not account.get("email"):
        updates["email"] = profile["email"]
    if not account.get("email_verified"):
        updates["email_verified"] = True
    if profile.get("picture") and (not account.get("picture") or account.get("auth_provider") == "google"):
        updates["picture"] = profile["picture"]
    if not account.get("name"):
        updates["name"] = profile["name"]

    await get_db().accounts.update_one(
        {"_id": account["_id"]},
        {
            "$set": updates,
            "$addToSet": {"auth_providers": "google"},
        },
    )
    updated = await get_db().accounts.find_one({"_id": account["_id"]})
    return updated or account


async def find_or_create_google_account(profile: dict) -> tuple[dict, bool]:
    db = get_db()
    accounts = db.accounts

    by_sub = await accounts.find_one({"google_sub": profile["sub"]})
    if by_sub:
        return await _update_existing_google_account(by_sub, profile, link_google=False), False

    by_email = await accounts.find_one({"email": profile["email"]})
    if by_email:
        if by_email.get("disabled") is True:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="This account is unavailable. Please contact support.",
            )
        if by_email.get("email_verified") is not True:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An account with this email already exists with an unverified email. Sign in with your username and password first.",
            )
        existing_sub = by_email.get("google_sub")
        if existing_sub and existing_sub != profile["sub"]:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This email is already associated with another Google account.",
            )
        return await _update_existing_google_account(by_email, profile, link_google=True), False

    now = datetime.now(timezone.utc)
    base_username = _username_base_from_email(profile["email"])
    for attempt in range(5):
        candidate_username = (
            base_username[:40]
            if attempt == 0
            else f"{base_username[:31]}_{secrets.token_hex(4)}"
        )
        new_account = {
            "username": candidate_username,
            "name": profile["name"],
            "email": profile["email"],
            "email_verified": True,
            "google_sub": profile["sub"],
            "picture": profile.get("picture"),
            "age_band": "adult",
            "auth_provider": "google",
            "auth_providers": ["google"],
            "role": "learner",
            "current_level": "A1",
            "target_level": "B1",
            "created_at": now,
            "last_login_at": now,
            "disabled": False,
        }
        try:
            result = await accounts.insert_one(new_account)
            await migrate_legacy_default_records(result.inserted_id)
            created = await accounts.find_one({"_id": result.inserted_id})
            return created, True
        except DuplicateKeyError:
            existing_sub_doc = await accounts.find_one({"google_sub": profile["sub"]})
            if existing_sub_doc:
                return await _update_existing_google_account(existing_sub_doc, profile, link_google=False), False
            existing_email_doc = await accounts.find_one({"email": profile["email"]})
            if existing_email_doc:
                if existing_email_doc.get("disabled") is True:
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="This account is unavailable. Please contact support.",
                    )
                if existing_email_doc.get("email_verified") is not True:
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail="An account with this email already exists with an unverified email. Sign in with your username and password first.",
                    )
                existing_sub = existing_email_doc.get("google_sub")
                if existing_sub and existing_sub != profile["sub"]:
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail="This email is already associated with another Google account.",
                    )
                return await _update_existing_google_account(existing_email_doc, profile, link_google=True), False

    raise HTTPException(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        detail="Could not create your account. Please try again.",
    )
