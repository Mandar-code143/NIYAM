from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import urlparse

from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.database.database import get_db
from app.database.models import User, UserSession
from app.services.auth.auth_service import AuthError, authenticate_session_token

_STATE_CHANGING_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


@dataclass(frozen=True)
class AuthenticatedContext:
    user: User
    session: UserSession


def is_allowed_request_origin(origin_or_referer: str, settings: Settings) -> bool:
    parsed = urlparse(origin_or_referer)
    if not parsed.scheme or not parsed.netloc:
        return False
    origin = f"{parsed.scheme}://{parsed.netloc}"
    if origin in set(settings.cors_origins):
        return True
    host = (parsed.hostname or "").lower()
    port = parsed.port
    if port in {3000, 5173, 4173, 8000}:
        if host in {"localhost", "127.0.0.1"}:
            return True
        if settings.enable_lan_cors and (host.startswith("192.168.") or host.startswith("10.")):
            return True
    return False


def validate_request_origin_if_present(request: Request, settings: Settings) -> None:
    origin = request.headers.get("origin")
    referer = request.headers.get("referer")
    candidate = origin or referer
    if candidate and not is_allowed_request_origin(candidate, settings):
        raise HTTPException(
            status_code=403,
            detail={"code": "invalid_origin", "message": "Request origin is not permitted."},
        )


def get_auth_context(
    request: Request,
    db: Session = Depends(get_db),
) -> AuthenticatedContext:
    settings = get_settings()
    raw_token = request.cookies.get(settings.cookie_name)
    try:
        user_session, user = authenticate_session_token(db, raw_token)
    except AuthError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.code, "message": exc.message},
        ) from exc

    if request.method in _STATE_CHANGING_METHODS:
        validate_request_origin_if_present(request, settings)
        supplied_csrf = (request.headers.get("x-csrf-token") or "").strip()
        if not supplied_csrf or supplied_csrf != user_session.csrf_token:
            raise HTTPException(
                status_code=403,
                detail={
                    "code": "csrf_validation_failed",
                    "message": "Missing or invalid CSRF token for state-changing request.",
                },
            )

    return AuthenticatedContext(user=user, session=user_session)


def get_current_user(auth: AuthenticatedContext = Depends(get_auth_context)) -> User:
    return auth.user


def require_administrator(auth: AuthenticatedContext = Depends(get_auth_context)) -> User:
    if auth.user.role != "administrator":
        raise HTTPException(
            status_code=403,
            detail={
                "code": "administrator_required",
                "message": "Administrator privileges are required for this action.",
            },
        )
    return auth.user
