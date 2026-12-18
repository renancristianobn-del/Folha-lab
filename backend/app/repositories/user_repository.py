"""Explicit parameterized SQL repository for the `users` table."""

import uuid
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import text
from sqlalchemy.orm import Session


@dataclass(frozen=True)
class UserRecord:
    """Domain projection of a row from `users`."""

    id: uuid.UUID
    name: str
    email: str
    password_hash: str
    is_active: bool
    created_at: datetime
    updated_at: datetime


SQL_INSERT_USER = text(
    """
    INSERT INTO users (name, email, password_hash)
    VALUES (:name, :email, :password_hash)
    RETURNING id, name, email, password_hash, is_active, created_at, updated_at
    """
)

SQL_SELECT_USER_BY_EMAIL = text(
    """
    SELECT id, name, email, password_hash, is_active, created_at, updated_at
    FROM users
    WHERE email = :email
    """
)

SQL_SELECT_USER_BY_ID = text(
    """
    SELECT id, name, email, password_hash, is_active, created_at, updated_at
    FROM users
    WHERE id = :user_id
    """
)

SQL_UPDATE_PASSWORD_HASH = text(
    """
    UPDATE users
    SET password_hash = :password_hash
    WHERE id = :user_id
    """
)


def _row_to_user(row) -> UserRecord:
    return UserRecord(
        id=row["id"],
        name=row["name"],
        email=row["email"],
        password_hash=row["password_hash"],
        is_active=row["is_active"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


def create_user(
    session: Session,
    *,
    name: str,
    email: str,
    password_hash: str,
) -> UserRecord:
    """Insert a new user and return the persisted record."""
    row = (
        session.execute(
            SQL_INSERT_USER,
            {
                "name": name.strip(),
                "email": email.strip().lower(),
                "password_hash": password_hash,
            },
        )
        .mappings()
        .one()
    )
    return _row_to_user(row)


def get_user_by_email(session: Session, email: str) -> UserRecord | None:
    """Fetch a user by normalized email address."""
    row = (
        session.execute(
            SQL_SELECT_USER_BY_EMAIL,
            {"email": email.strip().lower()},
        )
        .mappings()
        .first()
    )
    return _row_to_user(row) if row else None


def get_user_by_id(session: Session, user_id: uuid.UUID) -> UserRecord | None:
    """Fetch a user by UUID primary key."""
    row = (
        session.execute(
            SQL_SELECT_USER_BY_ID,
            {"user_id": user_id},
        )
        .mappings()
        .first()
    )
    return _row_to_user(row) if row else None


def update_password_hash(session: Session, *, user_id: uuid.UUID, password_hash: str) -> None:
    """Upgrade a user's stored Argon2id hash transparently."""
    session.execute(
        SQL_UPDATE_PASSWORD_HASH,
        {"user_id": user_id, "password_hash": password_hash},
    )
