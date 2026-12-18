"""Explicit parameterized SQL repository for revocable authentication sessions."""

import uuid
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import text
from sqlalchemy.orm import Session


@dataclass(frozen=True)
class SessionRecord:
    """Domain projection of a row from `user_sessions` (never exposes raw refresh tokens)."""

    id: uuid.UUID
    user_id: uuid.UUID
    refresh_token_hash: str
    user_agent: str | None
    ip_address: str | None
    expires_at: datetime
    revoked_at: datetime | None
    created_at: datetime
    last_used_at: datetime


SQL_INSERT_SESSION = text(
    """
    INSERT INTO user_sessions (
        user_id,
        refresh_token_hash,
        user_agent,
        ip_address,
        expires_at
    )
    VALUES (
        :user_id,
        :refresh_token_hash,
        :user_agent,
        :ip_address,
        :expires_at
    )
    RETURNING
        id,
        user_id,
        refresh_token_hash,
        user_agent,
        ip_address,
        expires_at,
        revoked_at,
        created_at,
        last_used_at
    """
)

SQL_SELECT_ACTIVE_SESSION_BY_ID = text(
    """
    SELECT
        id,
        user_id,
        refresh_token_hash,
        user_agent,
        ip_address,
        expires_at,
        revoked_at,
        created_at,
        last_used_at
    FROM user_sessions
    WHERE id = :session_id
      AND user_id = :user_id
      AND revoked_at IS NULL
      AND expires_at > NOW()
    """
)

SQL_SELECT_ACTIVE_SESSION_BY_HASH = text(
    """
    SELECT
        id,
        user_id,
        refresh_token_hash,
        user_agent,
        ip_address,
        expires_at,
        revoked_at,
        created_at,
        last_used_at
    FROM user_sessions
    WHERE refresh_token_hash = :refresh_token_hash
      AND revoked_at IS NULL
      AND expires_at > NOW()
    """
)

SQL_ROTATE_SESSION_TOKEN = text(
    """
    UPDATE user_sessions
    SET
        refresh_token_hash = :new_hash,
        expires_at = :new_expires_at,
        last_used_at = NOW()
    WHERE id = :session_id
      AND refresh_token_hash = :old_hash
      AND revoked_at IS NULL
      AND expires_at > NOW()
    RETURNING
        id,
        user_id,
        refresh_token_hash,
        user_agent,
        ip_address,
        expires_at,
        revoked_at,
        created_at,
        last_used_at
    """
)

SQL_REVOKE_SESSION = text(
    """
    UPDATE user_sessions
    SET revoked_at = NOW()
    WHERE id = :session_id
      AND user_id = :user_id
      AND revoked_at IS NULL
    """
)

SQL_REVOKE_BY_REFRESH_HASH = text(
    """
    UPDATE user_sessions
    SET revoked_at = NOW()
    WHERE refresh_token_hash = :refresh_token_hash
      AND revoked_at IS NULL
    """
)

SQL_LIST_ACTIVE_SESSIONS = text(
    """
    SELECT
        id,
        user_id,
        refresh_token_hash,
        user_agent,
        ip_address,
        expires_at,
        revoked_at,
        created_at,
        last_used_at
    FROM user_sessions
    WHERE user_id = :user_id
      AND revoked_at IS NULL
      AND expires_at > NOW()
    ORDER BY last_used_at DESC
    """
)


def _row_to_session(row) -> SessionRecord:
    return SessionRecord(
        id=row["id"],
        user_id=row["user_id"],
        refresh_token_hash=row["refresh_token_hash"],
        user_agent=row["user_agent"],
        ip_address=row["ip_address"],
        expires_at=row["expires_at"],
        revoked_at=row["revoked_at"],
        created_at=row["created_at"],
        last_used_at=row["last_used_at"],
    )


def create_session(
    session: Session,
    *,
    user_id: uuid.UUID,
    refresh_token_hash: str,
    expires_at: datetime,
    user_agent: str | None = None,
    ip_address: str | None = None,
) -> SessionRecord:
    """Persist a new revocable session row."""
    row = (
        session.execute(
            SQL_INSERT_SESSION,
            {
                "user_id": user_id,
                "refresh_token_hash": refresh_token_hash,
                "user_agent": user_agent[:255] if user_agent else None,
                "ip_address": ip_address[:64] if ip_address else None,
                "expires_at": expires_at,
            },
        )
        .mappings()
        .one()
    )
    return _row_to_session(row)


def get_active_session_by_id(
    session: Session,
    *,
    session_id: uuid.UUID,
    user_id: uuid.UUID,
) -> SessionRecord | None:
    """Return the session only if it belongs to `user_id`, is unrevoked, and unexpired."""
    row = (
        session.execute(
            SQL_SELECT_ACTIVE_SESSION_BY_ID,
            {"session_id": session_id, "user_id": user_id},
        )
        .mappings()
        .first()
    )
    return _row_to_session(row) if row else None


def get_active_session_by_refresh_hash(
    session: Session,
    *,
    refresh_token_hash: str,
) -> SessionRecord | None:
    """Look up an active session by the SHA-256 hash of its refresh token."""
    row = (
        session.execute(
            SQL_SELECT_ACTIVE_SESSION_BY_HASH,
            {"refresh_token_hash": refresh_token_hash},
        )
        .mappings()
        .first()
    )
    return _row_to_session(row) if row else None


def rotate_session_token(
    session: Session,
    *,
    session_id: uuid.UUID,
    old_hash: str,
    new_hash: str,
    new_expires_at: datetime,
) -> SessionRecord | None:
    """Atomically rotate a session's refresh token hash to prevent replay reuse."""
    row = (
        session.execute(
            SQL_ROTATE_SESSION_TOKEN,
            {
                "session_id": session_id,
                "old_hash": old_hash,
                "new_hash": new_hash,
                "new_expires_at": new_expires_at,
            },
        )
        .mappings()
        .first()
    )
    return _row_to_session(row) if row else None


def revoke_session(session: Session, *, session_id: uuid.UUID, user_id: uuid.UUID) -> None:
    """Revoke a specific session belonging to the authenticated user."""
    session.execute(
        SQL_REVOKE_SESSION,
        {"session_id": session_id, "user_id": user_id},
    )


def revoke_session_by_refresh_hash(session: Session, *, refresh_token_hash: str) -> None:
    """Revoke a session matching the provided refresh token hash (used during logout)."""
    session.execute(
        SQL_REVOKE_BY_REFRESH_HASH,
        {"refresh_token_hash": refresh_token_hash},
    )


def list_active_sessions(session: Session, *, user_id: uuid.UUID) -> list[SessionRecord]:
    """List active, non-expired sessions for a user."""
    rows = session.execute(SQL_LIST_ACTIVE_SESSIONS, {"user_id": user_id}).mappings().all()
    return [_row_to_session(row) for row in rows]
