from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Union
import logging
import uuid

import httpx
import jwt
from fastapi import Depends, HTTPException, Request

from app.core.config import settings

logger = logging.getLogger("sunsync.auth")

ISSUER = "sunsync-ai"
AUDIENCE = "sunsync-api"
ALGORITHM = "HS256"


@dataclass(frozen=True)
class AnonymousPrincipal:
    subject: str
    site_id: str
    expires_at: int
    is_authenticated: bool = False


@dataclass(frozen=True)
class AuthenticatedUserPrincipal:
    user_id: str
    email: str
    expires_at: int
    role: str = "authenticated"
    is_authenticated: bool = True


Principal = Union[AnonymousPrincipal, AuthenticatedUserPrincipal]


def validate_signing_secret(secret: str | None = None) -> tuple[bool, str]:
    target = settings.SESSION_SIGNING_SECRET if secret is None else secret
    if not target:
        return False, "SESSION_SIGNING_SECRET is not configured. Set a random 32+ byte secret in your environment (e.g. backend/.env)."
    if len(target.encode("utf-8")) < 32:
        return False, "SESSION_SIGNING_SECRET is too short (< 32 bytes). It must be at least 32 bytes for HS256 security."
    return True, "OK"


def require_signing_secret() -> str:
    secret = settings.SESSION_SIGNING_SECRET
    ok, reason = validate_signing_secret(secret)
    if not ok:
        raise HTTPException(status_code=503, detail=f"Anonymous sessions are not configured: {reason}")
    if settings.SESSION_TOKEN_TTL_SECONDS < 300 or settings.SESSION_TOKEN_TTL_SECONDS > 30 * 24 * 60 * 60:
        raise HTTPException(status_code=503, detail="Anonymous session lifetime is not configured safely.")
    return secret


def issue_token(subject: str, site_id: str) -> tuple[str, int]:
    now = datetime.now(timezone.utc)
    expires_at = int((now + timedelta(seconds=settings.SESSION_TOKEN_TTL_SECONDS)).timestamp())
    claims = {
        "iss": ISSUER,
        "aud": AUDIENCE,
        "sub": str(uuid.UUID(subject)),
        "site_id": str(uuid.UUID(site_id)),
        "iat": int(now.timestamp()),
        "exp": expires_at,
        "jti": str(uuid.uuid4()),
    }
    return jwt.encode(claims, require_signing_secret(), algorithm=ALGORITHM), expires_at


def verify_token(token: str) -> Principal:
    # If Supabase is not configured, the deployment relies entirely on SunSync anonymous sessions.
    # If SESSION_SIGNING_SECRET is missing or invalid, protected requests fail with 503.
    if not settings.SUPABASE_URL and not settings.SUPABASE_JWT_SECRET:
        require_signing_secret()

    # 1. Unverified decode to inspect token headers/claims structure safely
    try:
        unverified = jwt.decode(token, options={"verify_signature": False})
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid token format.")

    # 2. Check if this is an anonymous session token issued by SunSync
    if unverified.get("iss") == ISSUER and unverified.get("aud") == AUDIENCE and "site_id" in unverified:
        secret = require_signing_secret()
        try:
            claims = jwt.decode(
                token,
                secret,
                algorithms=[ALGORITHM],
                issuer=ISSUER,
                audience=AUDIENCE,
                options={"require": ["iss", "aud", "sub", "site_id", "iat", "exp", "jti"]},
            )
            subject = str(uuid.UUID(claims["sub"]))
            site_id = str(uuid.UUID(claims["site_id"]))
            expires_at = int(claims["exp"])
            if not claims["jti"] or expires_at <= int(datetime.now(timezone.utc).timestamp()):
                raise ValueError("invalid claims")
            return AnonymousPrincipal(subject=subject, site_id=site_id, expires_at=expires_at, is_authenticated=False)
        except (jwt.InvalidTokenError, KeyError, TypeError, ValueError):
            raise HTTPException(status_code=401, detail="Invalid or expired anonymous session.")

    # 3. Otherwise, token is treated as an authenticated user token (Supabase Auth / GoTrue)
    exp = unverified.get("exp")
    if exp is not None and int(exp) <= int(datetime.now(timezone.utc).timestamp()):
        raise HTTPException(status_code=401, detail="User session has expired. Please log in again.")

    # 3a. If SUPABASE_JWT_SECRET is configured, attempt local HMAC verification
    if settings.SUPABASE_JWT_SECRET:
        try:
            claims = jwt.decode(
                token,
                settings.SUPABASE_JWT_SECRET,
                algorithms=["HS256"],
                options={"verify_aud": False},
            )
            user_id = str(uuid.UUID(claims.get("sub", "")))
            email = str(claims.get("email", ""))
            role = str(claims.get("role", "authenticated"))
            expires_at = int(claims.get("exp", int(datetime.now(timezone.utc).timestamp()) + 3600))
            return AuthenticatedUserPrincipal(
                user_id=user_id,
                email=email,
                expires_at=expires_at,
                role=role,
                is_authenticated=True,
            )
        except (jwt.InvalidTokenError, ValueError, KeyError):
            pass

    # 3b. Verify token via Supabase Auth GoTrue API endpoint
    if settings.SUPABASE_URL and settings.SUPABASE_SERVICE_ROLE_KEY:
        auth_url = f"{settings.SUPABASE_URL.rstrip('/')}/auth/v1/user"
        headers = {
            "apikey": settings.SUPABASE_SERVICE_ROLE_KEY,
            "Authorization": f"Bearer {token}",
        }
        try:
            resp = httpx.get(auth_url, headers=headers, timeout=4.0)
            if resp.status_code == 200:
                user_data = resp.json()
                user_id = str(uuid.UUID(user_data["id"]))
                email = str(user_data.get("email", ""))
                role = str(user_data.get("role", "authenticated"))
                expires_at = int(unverified.get("exp", int(datetime.now(timezone.utc).timestamp()) + 3600))
                return AuthenticatedUserPrincipal(
                    user_id=user_id,
                    email=email,
                    expires_at=expires_at,
                    role=role,
                    is_authenticated=True,
                )
            if resp.status_code in (401, 403):
                raise HTTPException(status_code=401, detail="Invalid or expired user credentials.")
            raise HTTPException(status_code=503, detail="Authentication service is currently unavailable.")
        except (httpx.ConnectError, httpx.TimeoutException, httpx.NetworkError):
            raise HTTPException(status_code=503, detail="Authentication service is currently unreachable.")

    raise HTTPException(status_code=401, detail="Invalid authentication credentials.")


def verify_anonymous_token(token: str) -> AnonymousPrincipal:
    """Explicitly verifies an anonymous session token and rejects non-anonymous or forged tokens."""
    principal = verify_token(token)
    if not isinstance(principal, AnonymousPrincipal):
        raise HTTPException(status_code=403, detail="A valid anonymous session token is required.")
    return principal


def optional_principal(request: Request) -> Principal | None:
    authorization = request.headers.get("authorization")
    if not authorization:
        return None
    scheme, separator, token = authorization.partition(" ")
    if not separator or scheme.lower() != "bearer" or not token.strip():
        raise HTTPException(status_code=401, detail="Invalid authorization header format.")
    return verify_token(token.strip())


def require_principal(principal: Principal | None = Depends(optional_principal)) -> Principal:
    if principal is None:
        raise HTTPException(status_code=401, detail="Authentication or session required.")
    return principal


def require_user_principal(principal: Principal | None = Depends(optional_principal)) -> AuthenticatedUserPrincipal:
    if principal is None:
        raise HTTPException(status_code=401, detail="Authentication required.")
    if not isinstance(principal, AuthenticatedUserPrincipal):
        raise HTTPException(status_code=401, detail="Registered user account required.")
    return principal
