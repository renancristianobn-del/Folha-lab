"""Unit tests for Argon2id password hashing, JWT tokens, and login rate limiting."""

import uuid
from datetime import UTC, datetime, timedelta

import jwt
import pytest

from app.core.config import Settings
from app.core.rate_limit import LoginRateLimiter
from app.core.security import (
    JWT_ALGORITHM,
    InvalidTokenError,
    create_access_token,
    decode_access_token,
    generate_refresh_token,
    hash_password,
    hash_refresh_token,
    verify_password,
)


def test_argon2id_hash_and_verify() -> None:
    h1 = hash_password("PlantaSegura123")
    h2 = hash_password("PlantaSegura123")

    assert h1.startswith("$argon2id$")
    assert h1 != h2  # Unique random salt per hash
    assert verify_password("PlantaSegura123", h1) is True
    assert verify_password("SenhaErrada123", h1) is False
    assert verify_password("PlantaSegura123", "not-a-valid-hash") is False


def test_access_token_roundtrip_and_invalid_tokens(test_settings: Settings) -> None:
    user_id = uuid.uuid4()
    session_id = uuid.uuid4()

    token, expires_at = create_access_token(
        user_id=user_id,
        session_id=session_id,
        settings=test_settings,
    )
    assert expires_at > datetime.now(UTC)

    decoded = decode_access_token(token, test_settings)
    assert decoded["sub"] == str(user_id)
    assert decoded["sid"] == str(session_id)
    assert decoded["type"] == "access"

    with pytest.raises(InvalidTokenError):
        decode_access_token("malformed.jwt.token", test_settings)

    # Wrong signature
    other_settings = Settings(
        _env_file=None,
        auth_secret_key="completely-different-secret-key-for-negative-test-99999",
    )
    with pytest.raises(InvalidTokenError):
        decode_access_token(token, other_settings)

    # Expired token
    expired_payload = {
        "sub": str(user_id),
        "sid": str(session_id),
        "type": "access",
        "iat": int((datetime.now(UTC) - timedelta(hours=2)).timestamp()),
        "exp": int((datetime.now(UTC) - timedelta(hours=1)).timestamp()),
    }
    expired_token = jwt.encode(
        expired_payload,
        test_settings.auth_secret_key,
        algorithm=JWT_ALGORITHM,
    )
    with pytest.raises(InvalidTokenError):
        decode_access_token(expired_token, test_settings)


def test_refresh_token_generation_and_sha256_hashing() -> None:
    raw, digest = generate_refresh_token()
    assert len(raw) >= 40
    assert len(digest) == 64
    assert hash_refresh_token(raw) == digest


def test_login_rate_limiter_blocks_after_max_failures_and_resets_on_success() -> None:
    limiter = LoginRateLimiter()

    for _ in range(3):
        allowed, _ = limiter.check_allowed(
            client_ip="10.0.0.1",
            email="botanica@exemplo.com",
            max_attempts=3,
            window_seconds=300,
        )
        assert allowed is True
        limiter.record_failure(
            client_ip="10.0.0.1",
            email="botanica@exemplo.com",
            window_seconds=300,
        )

    allowed, retry_after = limiter.check_allowed(
        client_ip="10.0.0.1",
        email="botanica@exemplo.com",
        max_attempts=3,
        window_seconds=300,
    )
    assert allowed is False
    assert retry_after >= 1

    limiter.record_success(client_ip="10.0.0.1", email="botanica@exemplo.com")
    allowed_after, _ = limiter.check_allowed(
        client_ip="10.0.0.1",
        email="botanica@exemplo.com",
        max_attempts=3,
        window_seconds=300,
    )
    assert allowed_after is True


def test_login_rate_limiter_blocks_distributed_ip_rotation_on_same_email() -> None:
    limiter = LoginRateLimiter()

    # max_attempts=2 -> per-email distributed cap is 4 attempts across distinct IPs
    for idx in range(4):
        allowed, _ = limiter.check_allowed(
            client_ip=f"10.0.0.{idx + 1}",
            email="alvo@example.com",
            max_attempts=2,
            window_seconds=300,
        )
        assert allowed is True
        limiter.record_failure(
            client_ip=f"10.0.0.{idx + 1}",
            email="alvo@example.com",
            window_seconds=300,
        )

    allowed, retry_after = limiter.check_allowed(
        client_ip="10.0.0.99",
        email="alvo@example.com",
        max_attempts=2,
        window_seconds=300,
    )
    assert allowed is False
    assert retry_after >= 1
