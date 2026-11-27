from datetime import datetime, timezone
import logging
import uuid
from typing import Dict, Any, Optional

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, Response

from app.core.auth import (
    AnonymousPrincipal,
    AuthenticatedUserPrincipal,
    Principal,
    issue_token,
    verify_token,
    optional_principal,
    require_principal,
    require_user_principal,
    require_signing_secret,
)
from app.core.config import settings
from app.core.db import DatabaseMigrationRequired, DatabaseUnavailable, SiteCreationLimitReached, repo
from app.core.security import RateLimiter
from app.models.domain import (
    UserRegisterRequest,
    UserLoginRequest,
    UserResponse,
    AuthTokenResponse,
    ClaimSiteRequest,
)

logger = logging.getLogger("sunsync.auth")

router = APIRouter(prefix="/auth", tags=["Authentication & Sessions"])
issuance_limiter = RateLimiter(max_requests=settings.SESSION_ISSUANCE_MAX_REQUESTS, window_seconds=60.0)
auth_limiter = RateLimiter(max_requests=20, window_seconds=60.0)


def _site_owned_by(site_id: str, subject: str) -> bool:
    site = repo.get_site(site_id)
    return bool(site and site.get("id") == site_id and site.get("owner_session_id") == subject)


def _response(subject: str, site_id: str) -> dict:
    token, expires_at = issue_token(subject, site_id)
    return {
        "access_token": token,
        "token_type": "bearer",
        "expires_at": expires_at,
        "site_id": site_id,
    }


# =====================================================================
# Anonymous Session Endpoints
# =====================================================================

@router.post("/session")
def create_or_renew_session(
    request: Request,
    response: Response,
    principal: Optional[Principal] = Depends(optional_principal)
):
    require_signing_secret()
    if getattr(repo, "_db_degraded", False):
        response.headers["X-Database-Degraded"] = "true"

    if principal is not None:
        if isinstance(principal, AuthenticatedUserPrincipal):
            # Authenticated user renewing session or pinging session endpoint
            user_sites = [
                s for s in repo.list_sites()
                if s.get("owner_user_id") == principal.user_id and s.get("id") != repo.DEMO_SITE_ID
            ]
            active_site_id = user_sites[0]["id"] if user_sites else None
            auth_header = request.headers.get("authorization", "")
            _, _, raw_token = auth_header.partition(" ")
            return {
                "access_token": raw_token.strip(),
                "token_type": "bearer",
                "expires_at": principal.expires_at,
                "user_id": principal.user_id,
                "site_id": active_site_id,
            }
        if not _site_owned_by(principal.site_id, principal.subject):
            raise HTTPException(status_code=401, detail="Invalid or expired anonymous session.")
        try:
            touched = repo.touch_owned_site(principal.site_id, principal.subject)
        except DatabaseUnavailable:
            raise HTTPException(status_code=503, detail="Database service is currently unreachable. Please try again later.")
        except Exception:
            raise HTTPException(status_code=503, detail="Could not renew the anonymous session.")
        if not touched:
            raise HTTPException(status_code=401, detail="Invalid or expired anonymous session.")
        return _response(principal.subject, principal.site_id)

    client_ip = request.client.host if request.client else "unknown"
    issuance_limiter.check(f"session:{client_ip}")
    subject = str(uuid.uuid4())
    try:
        site_id = repo.clone_demo_site_for_visitor(visitor_id=subject)
    except SiteCreationLimitReached:
        raise HTTPException(status_code=429, detail="Session site limit reached. Delete an existing site before creating a new one.")
    except DatabaseMigrationRequired as dbe:
        raise HTTPException(
            status_code=503,
            detail=f"Database migration required: RPC '{dbe.rpc_name}' is missing ({dbe.migration_hint})."
        )
    except DatabaseUnavailable:
        raise HTTPException(status_code=503, detail="Database service is currently unreachable. Please try again later.")
    except Exception:
        raise HTTPException(status_code=503, detail="Could not initialize an anonymous workspace.")
    if not _site_owned_by(site_id, subject):
        raise HTTPException(status_code=503, detail="Could not initialize an anonymous workspace.")
    return _response(subject, site_id)


@router.get("/session")
def inspect_session(principal: Principal = Depends(require_principal)):
    if isinstance(principal, AuthenticatedUserPrincipal):
        user_sites = [
            s for s in repo.list_sites()
            if s.get("owner_user_id") == principal.user_id and s.get("id") != repo.DEMO_SITE_ID
        ]
        active_site_id = user_sites[0]["id"] if user_sites else None
        return {
            "user_id": principal.user_id,
            "email": principal.email,
            "role": principal.role,
            "site_id": active_site_id,
            "expires_at": principal.expires_at,
            "is_authenticated": True,
        }
    if not _site_owned_by(principal.site_id, principal.subject):
        raise HTTPException(status_code=401, detail="Invalid or expired anonymous session.")
    return {
        "site_id": principal.site_id,
        "expires_at": principal.expires_at,
        "is_authenticated": False,
    }


# =====================================================================
# Permanent User Authentication Endpoints (Supabase Auth)
# =====================================================================

@router.post("/register", response_model=AuthTokenResponse)
def register_user(payload: UserRegisterRequest, request: Request):
    client_ip = request.client.host if request.client else "unknown"
    auth_limiter.check(f"auth:{client_ip}")

    # Check for outage: Never claim successful registration during database outage
    if getattr(repo, "_db_degraded", False) or getattr(repo, "_db_connected", None) is False:
        raise HTTPException(
            status_code=503,
            detail="Authentication service is currently unavailable. Remote database is unreachable. Anonymous workspace mode remains active."
        )

    if not settings.SUPABASE_URL or not settings.SUPABASE_SERVICE_ROLE_KEY:
        raise HTTPException(
            status_code=503,
            detail="Authentication service is currently unavailable. Permanent user authentication requires configured Supabase credentials. Use anonymous sessions in local offline mode."
        )

    auth_url = f"{settings.SUPABASE_URL.rstrip('/')}/auth/v1"
    headers = {
        "apikey": settings.SUPABASE_SERVICE_ROLE_KEY,
        "Authorization": f"Bearer {settings.SUPABASE_SERVICE_ROLE_KEY}",
        "Content-Type": "application/json",
    }

    try:
        # First attempt admin user creation (automatically confirms email for production SaaS)
        admin_resp = httpx.post(
            f"{auth_url}/admin/users",
            headers=headers,
            json={
                "email": payload.email,
                "password": payload.password,
                "email_confirm": True,
                "user_metadata": {"full_name": payload.full_name} if payload.full_name else {},
            },
            timeout=5.0,
        )
        if admin_resp.status_code in (400, 422) or "already" in admin_resp.text.lower():
            raise HTTPException(status_code=409, detail="A user with this email already exists.")
        if admin_resp.status_code not in (200, 201):
            # Fallback to standard signup endpoint if admin endpoint is unavailable
            signup_resp = httpx.post(
                f"{auth_url}/signup",
                headers=headers,
                json={
                    "email": payload.email,
                    "password": payload.password,
                    "data": {"full_name": payload.full_name} if payload.full_name else {},
                },
                timeout=5.0,
            )
            if signup_resp.status_code in (400, 422) and "already" in signup_resp.text.lower():
                raise HTTPException(status_code=409, detail="A user with this email already exists.")
            if signup_resp.status_code not in (200, 201):
                logger.error(f"Supabase user signup failed ({signup_resp.status_code}): {signup_resp.text}")
                raise HTTPException(status_code=503, detail="Could not create user account.")
    except HTTPException:
        raise
    except (httpx.ConnectError, httpx.TimeoutException, httpx.NetworkError) as err:
        logger.warning(f"Supabase auth network error during registration: {err}")
        repo._db_degraded = True
        repo._db_connected = False
        raise HTTPException(
            status_code=503,
            detail="Authentication service is currently unavailable. Remote database is unreachable. Anonymous workspace mode remains active."
        )

    # Authenticate to obtain official access token
    try:
        token_resp = httpx.post(
            f"{auth_url}/token?grant_type=password",
            headers={"apikey": settings.SUPABASE_SERVICE_ROLE_KEY, "Content-Type": "application/json"},
            json={"email": payload.email, "password": payload.password},
            timeout=5.0,
        )
        if token_resp.status_code != 200:
            logger.error(f"Token generation failed after user creation: {token_resp.text}")
            raise HTTPException(status_code=503, detail="Account created, but could not establish session.")
        token_data = token_resp.json()
    except HTTPException:
        raise
    except Exception as err:
        logger.warning(f"Error obtaining token after registration: {err}")
        raise HTTPException(status_code=503, detail="Account created, but could not establish session.")

    access_token = token_data["access_token"]
    expires_in = int(token_data.get("expires_in", 3600))
    user_info = token_data.get("user", {})
    user_id = user_info.get("id")
    now_ts = int(datetime.now(timezone.utc).timestamp())
    expires_at = now_ts + expires_in

    claimed_id = None
    if payload.claim_site_id and user_id:
        if not payload.claim_anonymous_token:
            raise HTTPException(
                status_code=400,
                detail="An anonymous session token (claim_anonymous_token) is required to claim a workspace."
            )
        repo.claim_site_for_user(
            site_id=payload.claim_site_id,
            user_id=user_id,
            anonymous_token=payload.claim_anonymous_token,
        )
        claimed_id = payload.claim_site_id
    elif user_id:
        user_sites = [
            s for s in repo.list_sites()
            if s.get("owner_user_id") == user_id and s.get("id") != repo.DEMO_SITE_ID
        ]
        if user_sites:
            claimed_id = user_sites[0]["id"]
        else:
            try:
                new_site_id = str(uuid.uuid4())
                demo_site = repo.get_site(repo.DEMO_SITE_ID) or {}
                new_site_data = {
                    "id": new_site_id,
                    "name": f"{demo_site.get('name', 'Factory')} (Workspace)",
                    "location": demo_site.get("location", "Bengaluru"),
                    "p_max_grid_kw": demo_site.get("p_max_grid_kw", 25.0),
                    "solar_capacity_kw": demo_site.get("solar_capacity_kw", 5.0),
                    "currency": demo_site.get("currency", "INR"),
                    "grid_emission_factor_kg_per_kwh": demo_site.get("grid_emission_factor_kg_per_kwh", 0.82),
                    "owner_user_id": user_id,
                    "owner_session_id": None,
                    "version": 1,
                }
                created = repo.create_owned_site(
                    new_site_data,
                    owner_user_id=user_id,
                    max_sites=settings.SITE_CREATION_LIMIT_PER_SESSION,
                    allow_fallback=True,
                )
                claimed_id = created["id"]
            except Exception as e:
                logger.warning(f"Could not initialize default site for user {user_id}: {e}")

    return AuthTokenResponse(
        access_token=access_token,
        token_type="bearer",
        expires_at=expires_at,
        user=UserResponse(
            id=user_id,
            email=user_info.get("email", payload.email),
            full_name=user_info.get("user_metadata", {}).get("full_name") or payload.full_name,
            role=user_info.get("role", "authenticated"),
        ),
        claimed_site_id=claimed_id,
    )


@router.post("/login", response_model=AuthTokenResponse)
def login_user(payload: UserLoginRequest, request: Request):
    client_ip = request.client.host if request.client else "unknown"
    auth_limiter.check(f"auth:{client_ip}")

    # Outage check: Never query remote auth or claim successful login during database outage
    if getattr(repo, "_db_degraded", False) or getattr(repo, "_db_connected", None) is False:
        raise HTTPException(
            status_code=503,
            detail="Authentication service is currently unavailable. Remote database is unreachable. Anonymous workspace mode remains active."
        )

    if not settings.SUPABASE_URL or not settings.SUPABASE_SERVICE_ROLE_KEY:
        raise HTTPException(
            status_code=503,
            detail="Authentication service is currently unavailable. Permanent user authentication requires configured Supabase credentials. Use anonymous sessions in local offline mode."
        )

    auth_url = f"{settings.SUPABASE_URL.rstrip('/')}/auth/v1"
    try:
        token_resp = httpx.post(
            f"{auth_url}/token?grant_type=password",
            headers={"apikey": settings.SUPABASE_SERVICE_ROLE_KEY, "Content-Type": "application/json"},
            json={"email": payload.email, "password": payload.password},
            timeout=5.0,
        )
        if token_resp.status_code in (400, 401):
            raise HTTPException(status_code=401, detail="Invalid email or password.")
        if token_resp.status_code != 200:
            logger.error(f"Supabase login failed ({token_resp.status_code}): {token_resp.text}")
            raise HTTPException(status_code=503, detail="Authentication service returned an unexpected error.")
        token_data = token_resp.json()
    except HTTPException:
        raise
    except (httpx.ConnectError, httpx.TimeoutException, httpx.NetworkError) as err:
        logger.warning(f"Supabase auth network error during login: {err}")
        repo._db_degraded = True
        repo._db_connected = False
        raise HTTPException(
            status_code=503,
            detail="Authentication service is currently unavailable. Remote database is unreachable. Anonymous workspace mode remains active."
        )

    access_token = token_data["access_token"]
    expires_in = int(token_data.get("expires_in", 3600))
    user_info = token_data.get("user", {})
    user_id = user_info.get("id")
    now_ts = int(datetime.now(timezone.utc).timestamp())
    expires_at = now_ts + expires_in

    claimed_id = None
    if payload.claim_site_id and user_id:
        if not payload.claim_anonymous_token:
            raise HTTPException(
                status_code=400,
                detail="An anonymous session token (claim_anonymous_token) is required to claim a workspace."
            )
        repo.claim_site_for_user(
            site_id=payload.claim_site_id,
            user_id=user_id,
            anonymous_token=payload.claim_anonymous_token,
        )
        claimed_id = payload.claim_site_id
    elif user_id:
        user_sites = [
            s for s in repo.list_sites()
            if s.get("owner_user_id") == user_id and s.get("id") != repo.DEMO_SITE_ID
        ]
        if user_sites:
            claimed_id = user_sites[0]["id"]
        else:
            try:
                new_site_id = str(uuid.uuid4())
                demo_site = repo.get_site(repo.DEMO_SITE_ID) or {}
                new_site_data = {
                    "id": new_site_id,
                    "name": f"{demo_site.get('name', 'Factory')} (Workspace)",
                    "location": demo_site.get("location", "Bengaluru"),
                    "p_max_grid_kw": demo_site.get("p_max_grid_kw", 25.0),
                    "solar_capacity_kw": demo_site.get("solar_capacity_kw", 5.0),
                    "currency": demo_site.get("currency", "INR"),
                    "grid_emission_factor_kg_per_kwh": demo_site.get("grid_emission_factor_kg_per_kwh", 0.82),
                    "owner_user_id": user_id,
                    "owner_session_id": None,
                    "version": 1,
                }
                created = repo.create_owned_site(
                    new_site_data,
                    owner_user_id=user_id,
                    max_sites=settings.SITE_CREATION_LIMIT_PER_SESSION,
                    allow_fallback=True,
                )
                claimed_id = created["id"]
            except Exception as e:
                logger.warning(f"Could not initialize default site for user {user_id}: {e}")

    return AuthTokenResponse(
        access_token=access_token,
        token_type="bearer",
        expires_at=expires_at,
        user=UserResponse(
            id=user_id,
            email=user_info.get("email", payload.email),
            full_name=user_info.get("user_metadata", {}).get("full_name"),
            role=user_info.get("role", "authenticated"),
        ),
        claimed_site_id=claimed_id,
    )


@router.post("/claim")
def claim_site(payload: ClaimSiteRequest, principal: AuthenticatedUserPrincipal = Depends(require_user_principal)):
    repo.claim_site_for_user(
        site_id=payload.site_id,
        user_id=principal.user_id,
        anonymous_token=payload.anonymous_token,
    )
    return {"status": "claimed", "site_id": payload.site_id}


@router.get("/me", response_model=UserResponse)
def get_current_user(principal: AuthenticatedUserPrincipal = Depends(require_user_principal)):
    return UserResponse(
        id=principal.user_id,
        email=principal.email,
        role=principal.role,
    )


@router.post("/logout")
def logout_user(request: Request, principal: Optional[Principal] = Depends(optional_principal)):
    if settings.SUPABASE_URL and settings.SUPABASE_SERVICE_ROLE_KEY and isinstance(principal, AuthenticatedUserPrincipal):
        auth_header = request.headers.get("authorization", "")
        token = auth_header.replace("Bearer ", "").replace("bearer ", "").strip()
        if token:
            try:
                logout_url = f"{settings.SUPABASE_URL.rstrip('/')}/auth/v1/logout"
                httpx.post(
                    logout_url,
                    headers={"apikey": settings.SUPABASE_SERVICE_ROLE_KEY, "Authorization": f"Bearer {token}"},
                    timeout=2.0,
                )
            except Exception:
                pass  # Ignore network errors on logout
    return {"status": "logged_out"}
