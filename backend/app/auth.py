from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache

import jwt
from fastapi import Depends, Header, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from .config import settings


bearer_scheme = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class CurrentUser:
    id: str


@lru_cache(maxsize=1)
def _jwks_client() -> jwt.PyJWKClient:
    if not settings.clerk_jwks_url:
        raise RuntimeError("CLERK_JWKS_URL is not configured")
    return jwt.PyJWKClient(settings.clerk_jwks_url, cache_keys=True)


async def require_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    x_dev_user_id: str | None = Header(default=None),
) -> CurrentUser:
    """Verify a Clerk session token and return only the Clerk subject id."""

    if settings.auth_bypass_enabled and settings.environment == "development" and x_dev_user_id:
        if re.fullmatch(r"[A-Za-z0-9_-]{3,128}", x_dev_user_id):
            return CurrentUser(id=x_dev_user_id)
        raise HTTPException(status_code=400, detail="Invalid X-Dev-User-Id.")

    if not settings.clerk_jwks_url or not settings.clerk_issuer:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Clerk verification is not configured. Set CLERK_JWKS_URL and CLERK_ISSUER.",
        )
    if credentials is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Sign in required.")

    try:
        signing_key = _jwks_client().get_signing_key_from_jwt(credentials.credentials)
        payload = jwt.decode(
            credentials.credentials,
            signing_key.key,
            algorithms=["RS256"],
            issuer=settings.clerk_issuer,
            options={"require": ["sub", "exp", "iss"]},
        )
    except (jwt.PyJWTError, RuntimeError) as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired Clerk session.") from exc

    authorized_party = payload.get("azp")
    if authorized_party and authorized_party.rstrip("/") not in settings.authorized_parties:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Untrusted session origin.")
    return CurrentUser(id=str(payload["sub"]))
