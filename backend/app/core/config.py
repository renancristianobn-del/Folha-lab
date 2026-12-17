"""Application settings loaded from environment variables.

Supports switching seamlessly between local PostgreSQL (native or Docker)
and remote Neon PostgreSQL while keeping 100% standard PostgreSQL compatibility.
"""

from functools import lru_cache
from pathlib import Path
from typing import Literal
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from pydantic import Field, computed_field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Resolve the monorepo root `.env` file regardless of the working directory
ROOT_DIR = Path(__file__).resolve().parents[3]
DEFAULT_ENV_FILE = ROOT_DIR / ".env"


def normalize_postgresql_url(url: str, *, require_ssl: bool = False) -> str:
    """Normalize a PostgreSQL URL to SQLAlchemy 2.0 + psycopg v3 format.

    Converts legacy `postgres://` or plain `postgresql://` schemes into
    `postgresql+psycopg://` and optionally ensures `sslmode=require` (e.g. Neon).
    """
    normalized = url.strip()
    if normalized.startswith("postgres://"):
        normalized = "postgresql+psycopg://" + normalized.removeprefix("postgres://")
    elif normalized.startswith("postgresql://"):
        normalized = "postgresql+psycopg://" + normalized.removeprefix("postgresql://")

    if require_ssl:
        parts = urlsplit(normalized)
        query_params = dict(parse_qsl(parts.query, keep_blank_values=True))
        query_params.setdefault("sslmode", "require")
        normalized = urlunsplit(
            (parts.scheme, parts.netloc, parts.path, urlencode(query_params), parts.fragment)
        )

    return normalized


def mask_database_url(url: str) -> str:
    """Return a log-safe representation of a database URL without password."""
    parts = urlsplit(url)
    if "@" not in parts.netloc:
        return url

    credentials, host_part = parts.netloc.rsplit("@", 1)
    if ":" in credentials:
        username, _ = credentials.split(":", 1)
        safe_netloc = f"{username}:***@{host_part}"
    else:
        safe_netloc = f"***@{host_part}"

    return urlunsplit((parts.scheme, safe_netloc, parts.path, parts.query, parts.fragment))


class Settings(BaseSettings):
    """Strongly typed runtime settings for FolhaLab API."""

    model_config = SettingsConfigDict(
        env_file=str(DEFAULT_ENV_FILE),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Application
    app_name: str = Field(default="FolhaLab API")
    app_env: Literal["development", "test", "staging", "production"] = Field(default="development")
    app_debug: bool = Field(default=False)
    app_version: str = Field(default="0.1.0")
    api_v1_prefix: str = Field(default="/api/v1")
    log_level: str = Field(default="INFO")
    cors_origins: str = Field(default="http://localhost:3000,http://127.0.0.1:3000")

    # Database target & URLs
    database_target: Literal["local", "neon"] = Field(default="local")
    database_url: str | None = Field(default=None)
    database_url_local: str = Field(
        default="postgresql+psycopg://folhalab_dev:change_me_local_only@localhost:5432/folhalab_dev"
    )
    database_url_neon: str | None = Field(default=None)

    # SQLAlchemy pool tuning
    db_pool_size: int = Field(default=5, ge=1, le=50)
    db_max_overflow: int = Field(default=10, ge=0, le=100)
    db_pool_recycle: int = Field(default=300, ge=30)
    db_echo: bool = Field(default=False)

    @field_validator("api_v1_prefix")
    @classmethod
    def validate_api_prefix(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned.startswith("/"):
            cleaned = f"/{cleaned}"
        return cleaned.rstrip("/")

    @computed_field
    @property
    def cors_origin_list(self) -> list[str]:
        """Parse comma-separated CORS origins into a clean list."""
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @computed_field
    @property
    def active_database_url(self) -> str:
        """Resolve the active PostgreSQL URL based on explicit override or target."""
        if self.database_url:
            require_ssl = self.database_target == "neon" or ".neon.tech" in self.database_url
            return normalize_postgresql_url(self.database_url, require_ssl=require_ssl)

        if self.database_target == "neon":
            if not self.database_url_neon:
                raise ValueError(
                    "DATABASE_TARGET is set to 'neon', but DATABASE_URL_NEON is not configured."
                )
            return normalize_postgresql_url(self.database_url_neon, require_ssl=True)

        return normalize_postgresql_url(self.database_url_local, require_ssl=False)

    @computed_field
    @property
    def safe_database_url(self) -> str:
        """Return masked database URL safe for diagnostics and logs."""
        try:
            return mask_database_url(self.active_database_url)
        except ValueError:
            return "<unconfigured>"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached Settings instance."""
    return Settings()
