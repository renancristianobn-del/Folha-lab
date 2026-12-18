"""Authentication domain service implementing Argon2id, revocable sessions, and rotation."""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.rate_limit import LoginRateLimiter
from app.core.security import (
    create_access_token,
    generate_refresh_token,
    hash_password,
    hash_refresh_token,
    password_needs_rehash,
    verify_password,
)
from app.repositories import session_repository, user_repository
from app.repositories.user_repository import UserRecord

# Dummy Argon2id hash generated once at import time to equalize timing when email is unknown
_DUMMY_ARGON2_HASH = hash_password("FolhaLab-Timing-Guard-99!")


class AuthError(Exception):
    """Base authentication domain exception."""


class EmailAlreadyExistsError(AuthError):
    """Raised when registering an email that already exists."""


class InvalidCredentialsError(AuthError):
    """Raised when email/password authentication fails."""


class InvalidSessionError(AuthError):
    """Raised when a refresh token or session is missing, expired, or revoked."""


class RateLimitExceededError(AuthError):
    """Raised when too many failed login attempts occur within the rate-limit window."""

    def __init__(self, retry_after_seconds: int) -> None:
        super().__init__("Muitas tentativas de login. Tente novamente mais tarde.")
        self.retry_after_seconds = retry_after_seconds


@dataclass(frozen=True)
class IssuedAuthSession:
    """Result returned by register/login/refresh so HTTP layer can attach HttpOnly cookies."""

    user: UserRecord
    session_id: uuid.UUID
    access_token: str
    access_expires_at: datetime
    refresh_token: str
    refresh_expires_at: datetime


def _issue_new_session(
    db: Session,
    *,
    user: UserRecord,
    settings: Settings,
    user_agent: str | None,
    ip_address: str | None,
) -> IssuedAuthSession:
    refresh_token, refresh_hash = generate_refresh_token()
    refresh_expires_at = datetime.now(UTC) + timedelta(
        days=settings.auth_refresh_token_expire_days
    )
    session_row = session_repository.create_session(
        db,
        user_id=user.id,
        refresh_token_hash=refresh_hash,
        expires_at=refresh_expires_at,
        user_agent=user_agent,
        ip_address=ip_address,
    )
    access_token, access_expires_at = create_access_token(
        user_id=user.id,
        session_id=session_row.id,
        settings=settings,
    )
    return IssuedAuthSession(
        user=user,
        session_id=session_row.id,
        access_token=access_token,
        access_expires_at=access_expires_at,
        refresh_token=refresh_token,
        refresh_expires_at=refresh_expires_at,
    )


def register_user(
    db: Session,
    *,
    name: str,
    email: str,
    password: str,
    settings: Settings,
    user_agent: str | None = None,
    ip_address: str | None = None,
) -> IssuedAuthSession:
    """Create a user with Argon2id hash and open an authenticated session atomically."""
    normalized_email = email.strip().lower()
    if user_repository.get_user_by_email(db, normalized_email) is not None:
        raise EmailAlreadyExistsError("Ja existe uma conta cadastrada com este e-mail.")

    password_hash = hash_password(password)
    try:
        user = user_repository.create_user(
            db,
            name=name,
            email=normalized_email,
            password_hash=password_hash,
        )
        issued = _issue_new_session(
            db,
            user=user,
            settings=settings,
            user_agent=user_agent,
            ip_address=ip_address,
        )
        db.commit()
        return issued
    except IntegrityError as exc:
        db.rollback()
        raise EmailAlreadyExistsError("Ja existe uma conta cadastrada com este e-mail.") from exc


def authenticate_user(
    db: Session,
    *,
    email: str,
    password: str,
    settings: Settings,
    rate_limiter: LoginRateLimiter,
    user_agent: str | None = None,
    ip_address: str | None = None,
) -> IssuedAuthSession:
    """Validate credentials with Argon2id, enforce brute-force limits, and issue session."""
    normalized_email = email.strip().lower()
    client_ip = ip_address or "unknown"

    allowed, retry_after = rate_limiter.check_allowed(
        client_ip=client_ip,
        email=normalized_email,
        max_attempts=settings.auth_login_max_attempts,
        window_seconds=settings.auth_login_window_seconds,
    )
    if not allowed:
        raise RateLimitExceededError(retry_after)

    user = user_repository.get_user_by_email(db, normalized_email)
    if user is None:
        # Run Argon2id verify against dummy hash to reduce timing oracle
        verify_password(password, _DUMMY_ARGON2_HASH)
        rate_limiter.record_failure(
            client_ip=client_ip,
            email=normalized_email,
            window_seconds=settings.auth_login_window_seconds,
        )
        raise InvalidCredentialsError("E-mail ou senha invalidos.")

    if not user.is_active or not verify_password(password, user.password_hash):
        rate_limiter.record_failure(
            client_ip=client_ip,
            email=normalized_email,
            window_seconds=settings.auth_login_window_seconds,
        )
        raise InvalidCredentialsError("E-mail ou senha invalidos.")

    if password_needs_rehash(user.password_hash):
        user_repository.update_password_hash(
            db,
            user_id=user.id,
            password_hash=hash_password(password),
        )

    rate_limiter.record_success(client_ip=client_ip, email=normalized_email)
    issued = _issue_new_session(
        db,
        user=user,
        settings=settings,
        user_agent=user_agent,
        ip_address=client_ip,
    )
    db.commit()
    return issued


def refresh_user_session(
    db: Session,
    *,
    raw_refresh_token: str,
    settings: Settings,
) -> IssuedAuthSession:
    """Validate an active refresh token, atomically rotate it, and issue a new access token."""
    old_hash = hash_refresh_token(raw_refresh_token)
    active_session = session_repository.get_active_session_by_refresh_hash(
        db,
        refresh_token_hash=old_hash,
    )
    if active_session is None:
        raise InvalidSessionError("Sessao expirada ou revogada. Faca login novamente.")

    user = user_repository.get_user_by_id(db, active_session.user_id)
    if user is None or not user.is_active:
        session_repository.revoke_session(
            db,
            session_id=active_session.id,
            user_id=active_session.user_id,
        )
        db.commit()
        raise InvalidSessionError("Conta inativa ou indisponivel.")

    new_refresh_token, new_hash = generate_refresh_token()
    new_refresh_expires_at = datetime.now(UTC) + timedelta(
        days=settings.auth_refresh_token_expire_days
    )
    rotated = session_repository.rotate_session_token(
        db,
        session_id=active_session.id,
        old_hash=old_hash,
        new_hash=new_hash,
        new_expires_at=new_refresh_expires_at,
    )
    if rotated is None:
        db.rollback()
        raise InvalidSessionError("Nao foi possivel renovar a sessao. Faca login novamente.")

    access_token, access_expires_at = create_access_token(
        user_id=user.id,
        session_id=rotated.id,
        settings=settings,
    )
    db.commit()
    return IssuedAuthSession(
        user=user,
        session_id=rotated.id,
        access_token=access_token,
        access_expires_at=access_expires_at,
        refresh_token=new_refresh_token,
        refresh_expires_at=new_refresh_expires_at,
    )


def logout_session(
    db: Session,
    *,
    session_id: uuid.UUID | None = None,
    user_id: uuid.UUID | None = None,
    raw_refresh_token: str | None = None,
) -> None:
    """Revoke the active session in PostgreSQL using session ID and/or refresh token."""
    if session_id is not None and user_id is not None:
        session_repository.revoke_session(db, session_id=session_id, user_id=user_id)
    if raw_refresh_token:
        session_repository.revoke_session_by_refresh_hash(
            db,
            refresh_token_hash=hash_refresh_token(raw_refresh_token),
        )
    db.commit()
