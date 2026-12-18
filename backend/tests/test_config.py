"""Unit tests for configuration, PostgreSQL URL normalization, and secret masking."""

import pytest

from app.core.config import Settings, mask_database_url, normalize_postgresql_url


def test_normalize_postgresql_url_upgrades_scheme() -> None:
    raw = "postgres://user:secret@localhost:5432/folhalab"
    assert (
        normalize_postgresql_url(raw)
        == "postgresql+psycopg://user:secret@localhost:5432/folhalab"
    )


def test_normalize_postgresql_url_enforces_ssl_for_neon() -> None:
    raw = "postgresql://neon_user:neon_pass@ep-cool-leaf.us-east-2.aws.neon.tech/folhalab"
    normalized = normalize_postgresql_url(raw, require_ssl=True)
    assert normalized.startswith("postgresql+psycopg://")
    assert "sslmode=require" in normalized


def test_mask_database_url_hides_password() -> None:
    url = "postgresql+psycopg://folhalab_dev:super_secret_password@localhost:5432/folhalab_dev"
    masked = mask_database_url(url)
    assert "super_secret_password" not in masked
    assert masked == "postgresql+psycopg://folhalab_dev:***@localhost:5432/folhalab_dev"


def test_settings_switches_between_local_and_neon() -> None:
    local_settings = Settings(
        _env_file=None,
        database_target="local",
        database_url_local="postgresql://dev:pw@localhost:5432/folhalab_dev",
    )
    assert local_settings.active_database_url == (
        "postgresql+psycopg://dev:pw@localhost:5432/folhalab_dev"
    )

    neon_settings = Settings(
        _env_file=None,
        database_target="neon",
        database_url_neon="postgresql://dev:pw@ep-demo.neon.tech/folhalab",
    )
    assert neon_settings.active_database_url == (
        "postgresql+psycopg://dev:pw@ep-demo.neon.tech/folhalab?sslmode=require"
    )


def test_settings_raises_when_neon_target_missing_url() -> None:
    neon_settings = Settings(
        _env_file=None,
        database_target="neon",
        database_url_neon=None,
    )
    with pytest.raises(ValueError, match="DATABASE_URL_NEON"):
        _ = neon_settings.active_database_url


def test_settings_rejects_wildcard_cors_with_credentials() -> None:
    with pytest.raises(ValueError, match="CORS_ORIGINS"):
        Settings(_env_file=None, cors_origins="*")


def test_settings_rejects_samesite_none_without_secure_cookie() -> None:
    with pytest.raises(ValueError, match="AUTH_COOKIE_SAMESITE"):
        Settings(
            _env_file=None,
            app_env="development",
            auth_cookie_samesite="none",
            auth_cookie_secure=False,
        )


def test_settings_rejects_default_or_short_secret_and_debug_in_production() -> None:
    with pytest.raises(ValueError, match="AUTH_SECRET_KEY"):
        Settings(_env_file=None, app_env="production")

    with pytest.raises(ValueError, match="APP_DEBUG"):
        Settings(
            _env_file=None,
            app_env="production",
            app_debug=True,
            auth_secret_key="a" * 48,
        )
