import hashlib
import secrets
from datetime import UTC, datetime, timedelta

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from homepilot.db.models import Admin, AuthSession

_password_hasher = PasswordHasher(time_cost=3, memory_cost=65536, parallelism=2)


def hash_password(password: str) -> str:
    return _password_hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return _password_hasher.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def token_digest(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def get_session(request: Request):
    with request.app.state.session_factory() as session:
        yield session


def require_admin(request: Request, session: Session = Depends(get_session)) -> Admin:
    token = request.cookies.get(request.app.state.settings.session_cookie_name)
    if not token or len(token) > 256:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required"
        )
    session_row = session.get(AuthSession, token_digest(token))
    now = datetime.now(UTC)
    if session_row is None or session_row.expires_at <= now:
        if session_row is not None:
            session.delete(session_row)
            session.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required"
        )
    admin = session.get(Admin, session_row.admin_id)
    if admin is None or not admin.enabled:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required"
        )
    return admin


def create_session(session: Session, admin: Admin, ttl_hours: int) -> str:
    token = secrets.token_urlsafe(32)
    session.add(
        AuthSession(
            token_hash=token_digest(token),
            admin_id=admin.id,
            expires_at=datetime.now(UTC) + timedelta(hours=ttl_hours),
            last_reauthenticated_at=datetime.now(UTC),
        )
    )
    session.commit()
    return token


def revoke_session(session: Session, token: str | None) -> None:
    if not token or len(token) > 256:
        return
    row = session.get(AuthSession, token_digest(token))
    if row is not None:
        session.delete(row)
        session.commit()


def new_session_cookie(request: Request, token: str) -> None:
    settings = request.app.state.settings
    request.app.state._cookie_response.set_cookie(
        settings.session_cookie_name,
        token,
        max_age=settings.session_ttl_hours * 3600,
        httponly=True,
        secure=settings.session_cookie_secure,
        samesite="strict",
        path="/",
    )


def login_lockout_remaining(request: Request, session: Session, username: str) -> int:
    from homepilot.db.models import LoginThrottle

    row = session.get(LoginThrottle, username.casefold())
    now = datetime.now(UTC)
    if row is None or row.locked_until is None or row.locked_until <= now:
        return 0
    return max(1, int((row.locked_until - now).total_seconds()))


def record_login_failure(request: Request, session: Session, username: str) -> int:
    from homepilot.db.models import LoginThrottle

    key = username.casefold()[:128]
    now = datetime.now(UTC)
    row = session.get(LoginThrottle, key)
    if row is None:
        row = LoginThrottle(username=key, failed_attempts=0, window_started_at=now)
        session.add(row)
    window = timedelta(minutes=request.app.state.settings.login_lockout_minutes)
    if now - row.window_started_at >= window:
        row.failed_attempts = 0
        row.window_started_at = now
        row.locked_until = None
    row.failed_attempts += 1
    if row.failed_attempts >= request.app.state.settings.login_failure_limit:
        row.locked_until = now + window
        retry_after = int(window.total_seconds())
    else:
        retry_after = 0
    session.commit()
    return retry_after


def clear_login_failures(session: Session, username: str) -> None:
    from homepilot.db.models import LoginThrottle

    row = session.get(LoginThrottle, username.casefold())
    if row is not None:
        session.delete(row)
        session.commit()
