"""Bearer-token authentication and role-based access dependencies for NEXUS Retail."""

from __future__ import annotations

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from nexus_db.api.dependencies import get_nexus_service
from nexus_db.api.retail.auth import AuthUser, RetailRole
from nexus_db.api.services.nexus_service import NexusService

_bearer = HTTPBearer(auto_error=False)


def get_optional_user(
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
    svc: NexusService = Depends(get_nexus_service),
) -> AuthUser | None:
    """Return the authenticated user if a valid Bearer token is present, else None."""
    if creds is None:
        return None
    try:
        user, _ = svc.retail_auth.tokens.verify_token(creds.credentials)
        return user
    except ValueError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc


def get_current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
    svc: NexusService = Depends(get_nexus_service),
) -> AuthUser:
    """Require a valid, non-expired, non-revoked Bearer token."""
    if creds is None or creds.scheme.lower() != "bearer":
        raise HTTPException(status_code=401, detail="Authentication required.")
    try:
        user, _ = svc.retail_auth.tokens.verify_token(creds.credentials)
        return user
    except ValueError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc


def require_admin_user(user: AuthUser = Depends(get_current_user)) -> AuthUser:
    """Require an authenticated administrator."""
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="Administrator role required.")
    return user


__all__ = [
    "AuthUser",
    "RetailRole",
    "get_current_user",
    "get_optional_user",
    "require_admin_user",
]
