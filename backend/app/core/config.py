"""Application settings loaded from environment variables.

Supports switching seamlessly between local PostgreSQL (native or Docker)
and remote Neon PostgreSQL while keeping 100% standard PostgreSQL compatibility.
"""

from functools import lru_cache
from pathlib import Path
from typing import Literal
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from pydantic import Field, computed_field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Resolve the monorepo root `.env` file regardless of the working directory
ROOT_DIR = Path(__file__).resolve().parents[3]
DEFAULT_ENV_FILE = ROOT_DIR / ".env"

StorageBackendType = Literal["local", "imagekit"]

DEV_DEFAULT_AUTH_SECRET = "dev-only-insecure-secret-change-before-production-0123456789"
INSECURE_SECRET_PLACEHOLDERS = {
    DEV_DEFAULT_AUTH_SECRET,
    "replace_with_a_cryptographically_secure_random_key",
    "changeme",
    "secret",
}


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

    # Authentication & session security
    auth_secret_key: str = Field(default=DEV_DEFAULT_AUTH_SECRET)
    auth_access_token_expire_minutes: int = Field(default=30, ge=5, le=120)
    auth_refresh_token_expire_days: int = Field(default=7, ge=1, le=30)
    auth_cookie_secure: bool | None = Field(default=None)
    auth_cookie_samesite: Literal["lax", "strict", "none"] = Field(default="lax")
    auth_cookie_domain: str | None = Field(default=None)
    auth_login_max_attempts: int = Field(default=5, ge=1, le=50)
    auth_login_window_seconds: int = Field(default=300, ge=30, le=3600)
    trust_proxy_headers: bool = Field(default=False)

    # Storage & secure image processing (default 'local'; 'imagekit' for external media storage)
    storage_backend: StorageBackendType = Field(default="local")
    storage_local_path: str = Field(default="./storage/uploads")
    max_upload_size_mb: int = Field(default=10, ge=1, le=20)
    max_image_dimension_px: int = Field(default=2048, ge=256, le=8192)
    max_image_pixels: int = Field(default=50_000_000, ge=1_000_000, le=100_000_000)

    # ImageKit (official external private image storage)
    imagekit_private_key: str | None = Field(default=None)
    imagekit_public_key: str | None = Field(default=None)
    imagekit_url_endpoint: str | None = Field(default=None)
    imagekit_timeout_seconds: float = Field(default=15.0, ge=2.0, le=60.0)
    imagekit_signed_url_expire_seconds: int = Field(default=300, ge=30, le=3600)

    # Botanical identification providers (Pl@ntNet + GBIF)
    plantnet_api_key: str | None = Field(default=None)
    plantnet_base_url: str = Field(default="https://my-api.plantnet.org/v2")
    plantnet_project: str = Field(default="all")
    gbif_base_url: str = Field(default="https://api.gbif.org/v1")
    botanical_http_timeout_seconds: float = Field(default=12.0, ge=2.0, le=60.0)
    botanical_min_confidence: float = Field(default=0.35, ge=0.05, le=0.95)
    botanical_high_confidence_threshold: float = Field(default=0.70, ge=0.40, le=0.98)
    botanical_min_margin: float = Field(default=0.12, ge=0.02, le=0.50)

    # Scientific botanical knowledge (RAG: PubMed E-utilities + optional EPPO + curated catalog)
    rag_enabled: bool = Field(default=True)
    rag_http_timeout_seconds: float = Field(default=6.0, ge=2.0, le=20.0)
    rag_cache_ttl_days: int = Field(default=30, ge=1, le=180)
    pubmed_base_url: str = Field(default="https://eutils.ncbi.nlm.nih.gov/entrez/eutils")
    ncbi_api_key: str | None = Field(default=None)
    eppo_base_url: str = Field(default="https://data.eppo.int/api/rest/1.0")
    eppo_api_token: str | None = Field(default=None)

    # Multimodal AI providers (Gemini primary + Grok/xAI fallback)
    # Official model IDs verified on 2026-12-18 via ai.google.dev & docs.x.ai
    gemini_api_key: str | None = Field(default=None)
    xai_api_key: str | None = Field(default=None)
    ai_primary_provider: Literal["gemini", "grok"] = Field(default="gemini")
    ai_fallback_enabled: bool = Field(default=True)
    # Legacy shared timeout kept for backward compatibility; provider timeouts take precedence
    ai_request_timeout_seconds: float = Field(default=45.0, ge=5.0, le=90.0)
    ai_gemini_timeout_seconds: float = Field(default=45.0, ge=5.0, le=90.0)
    ai_grok_timeout_seconds: float = Field(default=45.0, ge=5.0, le=90.0)
    # Total budget for primary + fallback (Render allows long HTTP responses; the binding limit
    # is the frontend upload timeout, which must stay above this value + pipeline overhead)
    ai_orchestrator_timeout_seconds: float = Field(default=95.0, ge=10.0, le=120.0)
    ai_max_retries: int = Field(default=1, ge=0, le=3)
    ai_max_output_tokens: int = Field(default=4096, ge=256, le=8192)
    # Gemini 2.x uses numeric thinkingBudget; Gemini 3+ uses thinkingLevel (budget is legacy)
    ai_gemini_thinking_budget: int = Field(default=0, ge=-1, le=24576)
    ai_gemini_thinking_level: Literal["minimal", "low", "medium", "high"] = Field(default="low")
    ai_vision_max_dimension_px: int = Field(default=1024, ge=384, le=2048)
    ai_model_gemini: str = Field(default="gemini-3.8-flash")
    ai_model_grok: str = Field(default="grok-4.7")
    gemini_base_url: str = Field(default="https://generativelanguage.googleapis.com/v1beta")
    xai_base_url: str = Field(default="https://api.x.ai/v1")

    @computed_field
    @property
    def max_upload_size_bytes(self) -> int:
        """Maximum allowed raw upload size in bytes."""
        return self.max_upload_size_mb * 1024 * 1024

    @computed_field
    @property
    def resolved_storage_path(self) -> Path:
        """Resolve local storage path relative to the monorepo root when relative."""
        raw = Path(self.storage_local_path)
        if raw.is_absolute():
            return raw
        return (ROOT_DIR / raw).resolve()

    @computed_field
    @property
    def effective_cookie_secure(self) -> bool:
        """Enforce Secure cookies automatically in staging/production unless overridden."""
        if self.auth_cookie_secure is not None:
            return self.auth_cookie_secure
        return self.app_env in ("staging", "production")

    @model_validator(mode="after")
    def validate_security_invariants(self) -> "Settings":
        """Fail fast on dangerous CORS, cookie, debug, or secret configurations."""
        origins = [o.strip() for o in self.cors_origins.split(",") if o.strip()]
        if "*" in origins:
            raise ValueError(
                "CORS_ORIGINS nao pode conter wildcard '*' quando credenciais/cookies estao ativos."
            )

        if self.auth_cookie_samesite == "none" and not self.effective_cookie_secure:
            raise ValueError(
                "AUTH_COOKIE_SAMESITE='none' exige AUTH_COOKIE_SECURE=true (HTTPS)."
            )

        if self.app_env in ("staging", "production"):
            secret = self.auth_secret_key.strip()
            if len(secret) < 32 or secret in INSECURE_SECRET_PLACEHOLDERS:
                raise ValueError(
                    "AUTH_SECRET_KEY forte (>= 32 caracteres, nao padrao) e obrigatoria "
                    "em staging e production."
                )

        if self.app_env == "production" and self.app_debug:
            raise ValueError("APP_DEBUG nao pode ser true em production.")

        if self.storage_backend == "imagekit":
            missing = []
            if not (self.imagekit_private_key and self.imagekit_private_key.strip()):
                missing.append("IMAGEKIT_PRIVATE_KEY")
            if not (self.imagekit_public_key and self.imagekit_public_key.strip()):
                missing.append("IMAGEKIT_PUBLIC_KEY")
            if not (self.imagekit_url_endpoint and self.imagekit_url_endpoint.strip()):
                missing.append("IMAGEKIT_URL_ENDPOINT")
            if missing:
                raise ValueError(
                    "STORAGE_BACKEND='imagekit' exige configuracao de: " + ", ".join(missing)
                )

            endpoint = (self.imagekit_url_endpoint or "").strip()
            parsed_endpoint = urlsplit(endpoint)
            if parsed_endpoint.scheme not in ("http", "https") or not parsed_endpoint.netloc:
                raise ValueError(
                    "IMAGEKIT_URL_ENDPOINT deve ser uma URL valida iniciando com https:// ou http://."
                )

        max_provider_timeout = max(self.ai_gemini_timeout_seconds, self.ai_grok_timeout_seconds)
        if self.ai_orchestrator_timeout_seconds < max_provider_timeout:
            raise ValueError(
                "AI_ORCHESTRATOR_TIMEOUT_SECONDS deve ser maior ou igual a "
                "AI_GEMINI_TIMEOUT_SECONDS e AI_GROK_TIMEOUT_SECONDS."
            )

        return self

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
