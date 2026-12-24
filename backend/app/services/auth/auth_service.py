from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib
import re
import secrets
import uuid

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.database.models import (
    Answer,
    AuthRateLimit,
    Document,
    Thread,
    User,
    UserSession,
    utc_now,
)

_PASSWORD_HASHER = PasswordHasher()  # Argon2id defaults in argon2-cffi
_USERNAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{2,63}$")
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
DEMO_REVIEWER_USERNAME = "reviewer_demo"
DEMO_REVIEWER_EMAIL = "reviewer.demo@local.invalid"
DEMO_REVIEWER_FULL_NAME = "CEHPOINT Reviewer (Demo)"


class AuthError(Exception):
    def __init__(self, code: str, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


def _as_utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def hash_session_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def hash_password(plain_password: str) -> str:
    return _PASSWORD_HASHER.hash(plain_password)


def verify_password(plain_password: str, stored_hash: str) -> bool:
    try:
        return bool(_PASSWORD_HASHER.verify(stored_hash, plain_password))
    except (VerifyMismatchError, ValueError):
        return False


def validate_username(username: str) -> str:
    cleaned = username.strip()
    if not _USERNAME_RE.match(cleaned):
        raise AuthError(
            "invalid_username",
            "Username must be 3-64 characters (letters, digits, '.', '_', '-') starting with a letter or digit.",
            422,
        )
    return cleaned


def validate_email(email: str) -> str:
    cleaned = email.strip().lower()
    if len(cleaned) > 200 or not _EMAIL_RE.match(cleaned):
        raise AuthError("invalid_email", "Enter a valid email address.", 422)
    return cleaned


def validate_password_strength(password: str) -> str:
    if len(password) < 10 or len(password) > 128:
        raise AuthError(
            "weak_password",
            "Password must be between 10 and 128 characters.",
            422,
        )
    has_letter = any(c.isalpha() for c in password)
    has_digit = any(c.isdigit() for c in password)
    if not (has_letter and has_digit):
        raise AuthError(
            "weak_password",
            "Password must contain at least one letter and one digit.",
            422,
        )
    return password


def has_administrator(session: Session) -> bool:
    count = session.scalar(
        select(func.count(User.id)).where(User.role == "administrator")
    )
    return int(count or 0) > 0


def _create_session_for_user(
    session: Session,
    user: User,
    settings: Settings,
) -> tuple[UserSession, str]:
    now = utc_now()
    raw_token = secrets.token_urlsafe(32)
    csrf_token = secrets.token_hex(24)
    sess = UserSession(
        id=str(uuid.uuid4()),
        token_hash=hash_session_token(raw_token),
        csrf_token=csrf_token,
        user_id=user.id,
        expires_at=now + timedelta(hours=max(1, settings.session_ttl_hours)),
        revoked_at=None,
        created_at=now,
        last_seen_at=now,
    )
    session.add(sess)
    return sess, raw_token


def _assign_legacy_records_to_admin(session: Session, admin_user_id: str) -> None:
    """Assign pre-auth SQLite records cleanly to the first administrator so nothing becomes public."""
    legacy_threads = session.scalars(select(Thread).where(Thread.owner_user_id.is_(None))).all()
    for t in legacy_threads:
        t.owner_user_id = admin_user_id
    legacy_answers = session.scalars(select(Answer).where(Answer.user_id.is_(None))).all()
    for a in legacy_answers:
        a.user_id = admin_user_id
    legacy_custom_docs = session.scalars(
        select(Document).where(Document.is_custom_upload.is_(True), Document.uploaded_by_user_id.is_(None))
    ).all()
    for d in legacy_custom_docs:
        d.uploaded_by_user_id = admin_user_id


def setup_first_administrator(
    session: Session,
    *,
    username: str,
    email: str,
    full_name: str,
    password: str,
    settings: Settings | None = None,
) -> tuple[User, UserSession, str]:
    cfg = settings or get_settings()
    if cfg.demo_mode:
        raise AuthError(
            "setup_disabled_in_demo_mode",
            "Administrator initialization is disabled while NIYAM_DEMO_MODE=true.",
            403,
        )
    if has_administrator(session):
        raise AuthError(
            "setup_already_completed",
            "Administrator setup has already been completed. Sign in with an existing account.",
            409,
        )

    clean_user = validate_username(username)
    clean_email = validate_email(email)
    clean_name = " ".join(full_name.strip().split())
    if not clean_name or len(clean_name) > 160:
        raise AuthError("invalid_full_name", "Full name must be 1-160 characters.", 422)
    validate_password_strength(password)

    existing = session.scalar(
        select(User).where(
            (func.lower(User.username) == clean_user.lower())
            | (func.lower(User.email) == clean_email.lower())
        )
    )
    if existing is not None:
        raise AuthError("user_conflict", "Username or email already exists.", 409)

    now = utc_now()
    user = User(
        id=str(uuid.uuid4()),
        username=clean_user,
        email=clean_email,
        full_name=clean_name,
        role="administrator",
        password_hash=hash_password(password),
        is_active=True,
        created_at=now,
        updated_at=now,
        last_login_at=now,
    )
    session.add(user)
    session.flush()
    _assign_legacy_records_to_admin(session, user.id)
    user_session, raw_token = _create_session_for_user(session, user, cfg)
    session.commit()
    session.refresh(user)
    session.refresh(user_session)
    return user, user_session, raw_token


def _rate_limit_keys(identifier: str, client_ip: str) -> list[str]:
    clean_ident = identifier.strip().lower()[:100] or "blank"
    clean_ip = (client_ip or "local").strip()[:64]
    return [f"ip:{clean_ip}", f"acct:{clean_ip}:{clean_ident}"]


def _check_rate_limit(session: Session, keys: list[str], settings: Settings) -> None:
    now = utc_now()
    for key in keys:
        row = session.get(AuthRateLimit, key)
        if row is not None and row.locked_until is not None:
            if _as_utc(row.locked_until) > now:
                raise AuthError(
                    "too_many_login_attempts",
                    "Too many failed login attempts. Try again later.",
                    429,
                )


def _record_failed_attempt(session: Session, keys: list[str], settings: Settings) -> None:
    now = utc_now()
    window = timedelta(minutes=max(1, settings.login_lockout_minutes))
    max_attempts = max(1, settings.login_max_attempts)
    for key in keys:
        row = session.get(AuthRateLimit, key)
        if row is None:
            row = AuthRateLimit(
                rate_key=key,
                failed_attempts=1,
                window_started_at=now,
                locked_until=(now + window) if max_attempts <= 1 else None,
            )
            session.add(row)
        else:
            if _as_utc(row.window_started_at) + window < now:
                row.failed_attempts = 1
                row.window_started_at = now
                row.locked_until = None
            else:
                row.failed_attempts += 1
            if row.failed_attempts >= max_attempts:
                row.locked_until = now + window
    session.commit()


def _clear_rate_limit(session: Session, keys: list[str]) -> None:
    for key in keys:
        row = session.get(AuthRateLimit, key)
        if row is not None:
            session.delete(row)


def login_user(
    session: Session,
    *,
    identifier: str,
    password: str,
    client_ip: str = "127.0.0.1",
    previous_raw_token: str | None = None,
    settings: Settings | None = None,
) -> tuple[User, UserSession, str]:
    cfg = settings or get_settings()
    clean_ident = identifier.strip()
    keys = _rate_limit_keys(clean_ident, client_ip)
    _check_rate_limit(session, keys, cfg)

    if not clean_ident or not password:
        _record_failed_attempt(session, keys, cfg)
        raise AuthError("invalid_credentials", "Invalid username/email or password.", 401)

    norm = clean_ident.lower()
    user = session.scalar(
        select(User).where(
            (func.lower(User.username) == norm) | (func.lower(User.email) == norm)
        )
    )
    # Run Argon2id verify path even if user is missing/inactive to avoid trivial timing disclosure
    valid_pw = (
        verify_password(password, user.password_hash)
        if user is not None
        else False
    )
    if user is None or not user.is_active or not valid_pw:
        _record_failed_attempt(session, keys, cfg)
        raise AuthError("invalid_credentials", "Invalid username/email or password.", 401)

    if _PASSWORD_HASHER.check_needs_rehash(user.password_hash):
        user.password_hash = hash_password(password)

    # Rotate any previous session token held by this client
    if previous_raw_token:
        prev_hash = hash_session_token(previous_raw_token)
        prev_sess = session.scalar(select(UserSession).where(UserSession.token_hash == prev_hash))
        if prev_sess is not None and prev_sess.revoked_at is None:
            prev_sess.revoked_at = utc_now()

    _clear_rate_limit(session, keys)
    user.last_login_at = utc_now()
    user_session, raw_token = _create_session_for_user(session, user, cfg)
    session.commit()
    session.refresh(user)
    session.refresh(user_session)
    return user, user_session, raw_token


def is_demo_reviewer_user(user: User) -> bool:
    return user.username == DEMO_REVIEWER_USERNAME and user.role == "associate"


def _check_and_record_demo_rate_limit(session: Session, client_ip: str, settings: Settings) -> None:
    clean_ip = (client_ip or "local").strip()[:64]
    ip_key = f"ip:{clean_ip}"
    demo_key = f"demo:{clean_ip}"
    _check_rate_limit(session, [ip_key, demo_key], settings)

    now = utc_now()
    window = timedelta(minutes=max(1, settings.login_lockout_minutes))
    max_demo_requests = max(10, settings.login_max_attempts * 2)
    row = session.get(AuthRateLimit, demo_key)
    if row is None:
        row = AuthRateLimit(
            rate_key=demo_key,
            failed_attempts=1,
            window_started_at=now,
            locked_until=None,
        )
        session.add(row)
    else:
        if _as_utc(row.window_started_at) + window < now:
            row.failed_attempts = 1
            row.window_started_at = now
            row.locked_until = None
        else:
            row.failed_attempts += 1
        if row.failed_attempts > max_demo_requests:
            row.locked_until = now + window
            session.commit()
            raise AuthError(
                "too_many_login_attempts",
                "Too many reviewer demo sign-in attempts. Try again later.",
                429,
            )


def login_demo_reviewer(
    session: Session,
    *,
    client_ip: str = "127.0.0.1",
    previous_raw_token: str | None = None,
    settings: Settings | None = None,
) -> tuple[User, UserSession, str]:
    """Authenticate one fixed, least-privilege Associate demo reviewer when NIYAM_DEMO_MODE=true."""
    cfg = settings or get_settings()
    if not cfg.demo_mode:
        raise AuthError("demo_mode_disabled", "Reviewer demo access is disabled.", 404)

    _check_and_record_demo_rate_limit(session, client_ip, cfg)

    user = session.scalar(
        select(User).where(
            (func.lower(User.username) == DEMO_REVIEWER_USERNAME)
            | (func.lower(User.email) == DEMO_REVIEWER_EMAIL)
        )
    )
    now = utc_now()
    if user is not None:
        # Fail closed if the fixed demo identity has unexpected role, username, or disabled status.
        if (
            user.username != DEMO_REVIEWER_USERNAME
            or user.email.lower() != DEMO_REVIEWER_EMAIL
            or user.role != "associate"
            or not user.is_active
        ):
            session.commit()
            raise AuthError(
                "demo_account_unavailable",
                "The reviewer demo account is unavailable due to an unexpected configuration or disabled status.",
                403,
            )
    else:
        # Assign an unguessable random password hash; it is never returned, logged, or hardcoded.
        user = User(
            id=str(uuid.uuid4()),
            username=DEMO_REVIEWER_USERNAME,
            email=DEMO_REVIEWER_EMAIL,
            full_name=DEMO_REVIEWER_FULL_NAME,
            role="associate",
            password_hash=hash_password(secrets.token_urlsafe(32)),
            is_active=True,
            created_at=now,
            updated_at=now,
            last_login_at=now,
        )
        session.add(user)
        session.flush()

    if previous_raw_token:
        prev_hash = hash_session_token(previous_raw_token)
        prev_sess = session.scalar(select(UserSession).where(UserSession.token_hash == prev_hash))
        if prev_sess is not None and prev_sess.revoked_at is None:
            prev_sess.revoked_at = now

    user.last_login_at = now
    user_session, raw_token = _create_session_for_user(session, user, cfg)
    session.commit()
    session.refresh(user)
    session.refresh(user_session)
    return user, user_session, raw_token


def authenticate_session_token(
    session: Session,
    raw_token: str | None,
) -> tuple[UserSession, User]:
    if not raw_token or not raw_token.strip():
        raise AuthError("authentication_required", "Authentication is required.", 401)

    token_hash = hash_session_token(raw_token.strip())
    sess = session.scalar(select(UserSession).where(UserSession.token_hash == token_hash))
    if sess is None or sess.revoked_at is not None:
        raise AuthError("authentication_required", "Session is invalid or signed out.", 401)

    now = utc_now()
    if _as_utc(sess.expires_at) <= now:
        sess.revoked_at = now
        session.commit()
        raise AuthError("session_expired", "Your session has expired. Please sign in again.", 401)

    user = session.get(User, sess.user_id)
    if user is None or not user.is_active:
        sess.revoked_at = now
        session.commit()
        raise AuthError("account_disabled", "Account is disabled or unavailable.", 401)

    if _as_utc(sess.last_seen_at) + timedelta(minutes=1) < now:
        sess.last_seen_at = now
        session.commit()

    return sess, user


def logout_session(session: Session, raw_token: str | None) -> None:
    if not raw_token:
        return
    token_hash = hash_session_token(raw_token.strip())
    sess = session.scalar(select(UserSession).where(UserSession.token_hash == token_hash))
    if sess is not None and sess.revoked_at is None:
        sess.revoked_at = utc_now()
        session.commit()


def create_user_account(
    session: Session,
    *,
    username: str,
    email: str,
    full_name: str,
    password: str,
    role: str = "associate",
) -> User:
    if role not in {"administrator", "associate"}:
        raise AuthError("invalid_role", "Role must be 'administrator' or 'associate'.", 422)
    clean_user = validate_username(username)
    clean_email = validate_email(email)
    clean_name = " ".join(full_name.strip().split())
    if not clean_name or len(clean_name) > 160:
        raise AuthError("invalid_full_name", "Full name must be 1-160 characters.", 422)
    validate_password_strength(password)

    existing = session.scalar(
        select(User).where(
            (func.lower(User.username) == clean_user.lower())
            | (func.lower(User.email) == clean_email.lower())
        )
    )
    if existing is not None:
        raise AuthError("user_conflict", "An account with that username or email already exists.", 409)

    now = utc_now()
    user = User(
        id=str(uuid.uuid4()),
        username=clean_user,
        email=clean_email,
        full_name=clean_name,
        role=role,
        password_hash=hash_password(password),
        is_active=True,
        created_at=now,
        updated_at=now,
    )
    session.add(user)
    session.commit()
    session.refresh(user)
    return user


def update_user_account(
    session: Session,
    *,
    acting_admin: User,
    target_user_id: str,
    is_active: bool | None = None,
    role: str | None = None,
) -> User:
    target = session.get(User, target_user_id)
    if target is None:
        raise AuthError("user_not_found", "User account not found.", 404)

    if is_active is not None:
        if target.id == acting_admin.id and not is_active:
            raise AuthError("cannot_disable_self", "Administrators cannot disable their own account.", 400)
        target.is_active = is_active
        if not is_active:
            active_sessions = session.scalars(
                select(UserSession).where(
                    UserSession.user_id == target.id, UserSession.revoked_at.is_(None)
                )
            ).all()
            now = utc_now()
            for s in active_sessions:
                s.revoked_at = now

    if role is not None:
        if role not in {"administrator", "associate"}:
            raise AuthError("invalid_role", "Role must be 'administrator' or 'associate'.", 422)
        if target.id == acting_admin.id and role != "administrator":
            raise AuthError("cannot_demote_self", "Administrators cannot demote themselves.", 400)
        target.role = role

    target.updated_at = utc_now()
    session.commit()
    session.refresh(target)
    return target


def change_user_password(
    session: Session,
    *,
    user: User,
    current_password: str,
    new_password: str,
    current_session_id: str,
) -> None:
    if not verify_password(current_password, user.password_hash):
        raise AuthError("invalid_current_password", "Current password is incorrect.", 400)
    validate_password_strength(new_password)
    if current_password == new_password:
        raise AuthError("password_unchanged", "New password must differ from current password.", 422)

    user.password_hash = hash_password(new_password)
    user.updated_at = utc_now()
    # Revoke any other sessions on password change
    other_sessions = session.scalars(
        select(UserSession).where(
            UserSession.user_id == user.id,
            UserSession.id != current_session_id,
            UserSession.revoked_at.is_(None),
        )
    ).all()
    now = utc_now()
    for s in other_sessions:
        s.revoked_at = now
    session.commit()
