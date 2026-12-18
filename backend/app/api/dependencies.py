"""Shared FastAPI dependencies for authentication and protected routes."""

import uuid
from dataclasses import dataclass

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.database import get_db_session
from app.core.security import ACCESS_COOKIE_NAME, InvalidTokenError, decode_access_token
from app.repositories import session_repository, user_repository
from app.repositories.user_repository import UserRecord


@dataclass(frozen=True)
class AuthenticatedContext:
    """Verified authenticated user and active PostgreSQL session."""

    user: UserRecord
    session_id: uuid.UUID


def extract_access_token(request: Request) -> str | None:
    """Extract JWT access token from Authorization Bearer header or HttpOnly cookie."""
    auth_header = request.headers.get("Authorization")
    if auth_header:
        parts = auth_header.strip().split(" ", 1)
        if len(parts) == 2 and parts[0].lower() == "bearer" and parts[1].strip():
            return parts[1].strip()
        return None

    return request.cookies.get(ACCESS_COOKIE_NAME)


def get_current_auth_context(
    request: Request,
    db: Session = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> AuthenticatedContext:
    """Validate access token, user status, and active server-side session."""
    unauthorized = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Autenticacao necessaria ou token invalido.",
        headers={"WWW-Authenticate": "Bearer"},
    )

    raw_token = extract_access_token(request)
    if not raw_token:
        raise unauthorized

    try:
        payload = decode_access_token(raw_token, settings)
    except InvalidTokenError as exc:
        raise unauthorized from exc

    user_id = uuid.UUID(str(payload["sub"]))
    session_id = uuid.UUID(str(payload["sid"]))

    active_session = session_repository.get_active_session_by_id(
        db,
        session_id=session_id,
        user_id=user_id,
    )
    if active_session is None:
        raise unauthorized

    user = user_repository.get_user_by_id(db, user_id)
    if user is None or not user.is_active:
        raise unauthorized

    return AuthenticatedContext(user=user, session_id=session_id)


def get_current_user(
    auth: AuthenticatedContext = Depends(get_current_auth_context),
) -> UserRecord:
    """Return the authenticated UserRecord for protected endpoints."""
    return auth.user
