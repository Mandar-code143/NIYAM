from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import (
    AuthenticatedContext,
    get_auth_context,
    require_administrator,
    validate_request_origin_if_present,
)
from app.config import Settings, get_settings
from app.database.database import get_db
from app.database.models import User
from app.database.schemas import (
    AdminCreateUserRequest,
    AdminSetupRequest,
    AdminUpdateUserRequest,
    AuthSessionResponse,
    AuthStatusResponse,
    AuthUserResponse,
    ChangePasswordRequest,
    LoginRequest,
)
from app.services.auth.auth_service import (
    AuthError,
    change_user_password,
    create_user_account,
    has_administrator,
    is_demo_reviewer_user,
    login_demo_reviewer,
    login_user,
    logout_session,
    setup_first_administrator,
    update_user_account,
)

router = APIRouter(prefix="/auth", tags=["authentication"])


def _to_user_response(user: User) -> AuthUserResponse:
    return AuthUserResponse(
        id=user.id,
        username=user.username,
        email=user.email,
        full_name=user.full_name,
        role=user.role,  # type: ignore[arg-type]
        is_active=user.is_active,
        is_demo=is_demo_reviewer_user(user),
        created_at=user.created_at,
        last_login_at=user.last_login_at,
    )


def _set_session_cookie(response: Response, raw_token: str, settings: Settings) -> None:
    response.set_cookie(
        key=settings.cookie_name,
        value=raw_token,
        httponly=True,
        samesite="lax",
        secure=settings.cookie_secure,
        max_age=max(3600, settings.session_ttl_hours * 3600),
        path="/",
    )


def _clear_session_cookie(response: Response, settings: Settings) -> None:
    response.delete_cookie(
        key=settings.cookie_name,
        httponly=True,
        samesite="lax",
        secure=settings.cookie_secure,
        path="/",
    )


@router.get("/status", response_model=AuthStatusResponse)
def get_auth_status(db: Session = Depends(get_db)) -> AuthStatusResponse:
    settings = get_settings()
    return AuthStatusResponse(
        setup_required=(not has_administrator(db)) and (not settings.demo_mode),
        demo_mode=settings.demo_mode,
        app_version=settings.app_version,
    )


@router.post("/setup", response_model=AuthSessionResponse, status_code=201)
def setup_administrator(
    payload: AdminSetupRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> AuthSessionResponse:
    settings = get_settings()
    validate_request_origin_if_present(request, settings)
    try:
        user, user_session, raw_token = setup_first_administrator(
            db,
            username=payload.username,
            email=payload.email,
            full_name=payload.full_name,
            password=payload.password,
            settings=settings,
        )
    except AuthError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.code, "message": exc.message},
        ) from exc

    _set_session_cookie(response, raw_token, settings)
    return AuthSessionResponse(
        user=_to_user_response(user),
        csrf_token=user_session.csrf_token,
        expires_at=user_session.expires_at,
    )


@router.post("/login", response_model=AuthSessionResponse)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> AuthSessionResponse:
    settings = get_settings()
    validate_request_origin_if_present(request, settings)
    client_ip = request.client.host if request.client else "127.0.0.1"
    prev_token = request.cookies.get(settings.cookie_name)
    try:
        user, user_session, raw_token = login_user(
            db,
            identifier=payload.identifier,
            password=payload.password,
            client_ip=client_ip,
            previous_raw_token=prev_token,
            settings=settings,
        )
    except AuthError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.code, "message": exc.message},
        ) from exc

    _set_session_cookie(response, raw_token, settings)
    return AuthSessionResponse(
        user=_to_user_response(user),
        csrf_token=user_session.csrf_token,
        expires_at=user_session.expires_at,
    )


@router.post("/demo-login", response_model=AuthSessionResponse)
def demo_login(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> AuthSessionResponse:
    settings = get_settings()
    if not settings.demo_mode:
        raise HTTPException(
            status_code=404,
            detail={"code": "demo_mode_disabled", "message": "Reviewer demo access is disabled."},
        )
    validate_request_origin_if_present(request, settings)
    client_ip = request.client.host if request.client else "127.0.0.1"
    prev_token = request.cookies.get(settings.cookie_name)
    try:
        user, user_session, raw_token = login_demo_reviewer(
            db,
            client_ip=client_ip,
            previous_raw_token=prev_token,
            settings=settings,
        )
    except AuthError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.code, "message": exc.message},
        ) from exc

    _set_session_cookie(response, raw_token, settings)
    return AuthSessionResponse(
        user=_to_user_response(user),
        csrf_token=user_session.csrf_token,
        expires_at=user_session.expires_at,
    )


@router.post("/logout", status_code=204)
def logout(
    request: Request,
    auth: AuthenticatedContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> Response:
    settings = get_settings()
    logout_session(db, request.cookies.get(settings.cookie_name))
    resp = Response(status_code=204)
    _clear_session_cookie(resp, settings)
    return resp


@router.get("/me", response_model=AuthSessionResponse)
def get_me(auth: AuthenticatedContext = Depends(get_auth_context)) -> AuthSessionResponse:
    return AuthSessionResponse(
        user=_to_user_response(auth.user),
        csrf_token=auth.session.csrf_token,
        expires_at=auth.session.expires_at,
    )


@router.post("/change-password", status_code=204)
def update_own_password(
    payload: ChangePasswordRequest,
    auth: AuthenticatedContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> Response:
    try:
        change_user_password(
            db,
            user=auth.user,
            current_password=payload.current_password,
            new_password=payload.new_password,
            current_session_id=auth.session.id,
        )
    except AuthError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.code, "message": exc.message},
        ) from exc
    return Response(status_code=204)


@router.get("/users", response_model=list[AuthUserResponse])
def list_users(
    _admin: User = Depends(require_administrator),
    db: Session = Depends(get_db),
) -> list[AuthUserResponse]:
    users = db.scalars(select(User).order_by(User.created_at.asc())).all()
    return [_to_user_response(u) for u in users]


@router.post("/users", response_model=AuthUserResponse, status_code=201)
def admin_create_user(
    payload: AdminCreateUserRequest,
    _admin: User = Depends(require_administrator),
    db: Session = Depends(get_db),
) -> AuthUserResponse:
    try:
        created = create_user_account(
            db,
            username=payload.username,
            email=payload.email,
            full_name=payload.full_name,
            password=payload.password,
            role=payload.role,
        )
    except AuthError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.code, "message": exc.message},
        ) from exc
    return _to_user_response(created)


@router.patch("/users/{user_id}", response_model=AuthUserResponse)
def admin_update_user(
    user_id: str,
    payload: AdminUpdateUserRequest,
    admin: User = Depends(require_administrator),
    db: Session = Depends(get_db),
) -> AuthUserResponse:
    try:
        updated = update_user_account(
            db,
            acting_admin=admin,
            target_user_id=user_id,
            is_active=payload.is_active,
            role=payload.role,
        )
    except AuthError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.code, "message": exc.message},
        ) from exc
    return _to_user_response(updated)
