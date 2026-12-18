"""Cryptographic primitives for FolhaLab authentication.

Uses Argon2id (via argon2-cffi) for password hashing, HS256 JWTs for short-lived
access tokens, and SHA-256 hashed high-entropy opaque tokens for revocable refresh sessions.
"""

import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
from argon2 import PasswordHasher, Type
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

from app.core.config import Settings

# OWASP-aligned Argon2id parameters
_PASSWORD_HASHER = PasswordHasher(
    time_cost=3,
    memory_cost=65536,
    parallelism=4,
    hash_len=32,
    salt_len=16,
    type=Type.ID,
)

ACCESS_COOKIE_NAME = "folhalab_access_token"
REFRESH_COOKIE_NAME = "folhalab_refresh_token"
JWT_ALGORITHM = "HS256"


class InvalidTokenError(Exception):
    """Raised when a JWT access token is malformed, expired, or has an invalid signature."""


def hash_password(plain_password: str) -> str:
    """Hash a plaintext password using Argon2id."""
    return _PASSWORD_HASHER.hash(plain_password)


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Verify a plaintext password against an Argon2id PHC hash."""
    try:
        return _PASSWORD_HASHER.verify(password_hash, plain_password)
    except (VerifyMismatchError, InvalidHashError, VerificationError):
        return False


def password_needs_rehash(password_hash: str) -> bool:
    """Return True if stored hash parameters should be upgraded transparently on login."""
    try:
        return _PASSWORD_HASHER.check_needs_rehash(password_hash)
    except InvalidHashError:
        return False


def hash_refresh_token(raw_token: str) -> str:
    """Compute a deterministic 64-char SHA-256 hex digest for refresh token persistence."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def generate_refresh_token() -> tuple[str, str]:
    """Generate a high-entropy opaque refresh token and its SHA-256 storage hash."""
    raw_token = secrets.token_urlsafe(48)
    return raw_token, hash_refresh_token(raw_token)


def create_access_token(
    *,
    user_id: uuid.UUID,
    session_id: uuid.UUID,
    settings: Settings,
) -> tuple[str, datetime]:
    """Issue a signed short-lived JWT access token bound to a revocable session."""
    now = datetime.now(UTC)
    expires_at = now + timedelta(minutes=settings.auth_access_token_expire_minutes)
    payload: dict[str, Any] = {
        "sub": str(user_id),
        "sid": str(session_id),
        "type": "access",
        "iat": int(now.timestamp()),
        "exp": int(expires_at.timestamp()),
        "jti": str(uuid.uuid4()),
    }
    token = jwt.encode(payload, settings.auth_secret_key, algorithm=JWT_ALGORITHM)
    return token, expires_at


def decode_access_token(token: str, settings: Settings) -> dict[str, Any]:
    """Validate and decode a JWT access token."""
    try:
        payload = jwt.decode(
            token,
            settings.auth_secret_key,
            algorithms=[JWT_ALGORITHM],
            options={"require": ["sub", "sid", "type", "exp", "iat"]},
        )
    except jwt.PyJWTError as exc:
        raise InvalidTokenError("Token de acesso invalido ou expirado.") from exc

    if payload.get("type") != "access":
        raise InvalidTokenError("Tipo de token invalido.")

    try:
        uuid.UUID(str(payload["sub"]))
        uuid.UUID(str(payload["sid"]))
    except ValueError as exc:
        raise InvalidTokenError("Identificadores de token invalidos.") from exc

    return payload
