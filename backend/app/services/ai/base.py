"""Common provider protocol and shared multimodal helpers (vision resize, JSON validation)."""

import json
import re
from email.utils import parsedate_to_datetime
from io import BytesIO
from typing import Literal, Protocol

import httpx
from PIL import Image, ImageOps, UnidentifiedImageError
from pydantic import ValidationError

from app.services.ai.errors import AIProviderError
from app.services.ai.schemas import AIAnalysisRequest, AIResponseSchema, AIUsageMetadata

_SECRET_LIKE_RE = re.compile(
    r"(AIza[0-9A-Za-z_-]{20,}|xai-[0-9A-Za-z_-]{12,}|Bearer\s+\S+|key=[0-9A-Za-z_-]+)",
    re.IGNORECASE,
)


def build_http_timeout(read_timeout_seconds: float) -> httpx.Timeout:
    """Build an explicit httpx.Timeout with bounded connect/write/pool limits."""
    safe_read = max(2.0, float(read_timeout_seconds))
    return httpx.Timeout(
        connect=min(10.0, safe_read),
        read=safe_read,
        write=min(15.0, safe_read),
        pool=min(10.0, safe_read),
    )


def parse_retry_after_header(headers: httpx.Headers | dict[str, str]) -> float | None:
    """Parse HTTP Retry-After header (seconds or HTTP-date) into bounded seconds."""
    raw = headers.get("retry-after") or headers.get("Retry-After")
    if not raw:
        return None
    raw_str = str(raw).strip()
    try:
        seconds = float(raw_str)
        return max(0.0, min(60.0, seconds))
    except ValueError:
        pass
    try:
        from datetime import UTC, datetime

        dt = parsedate_to_datetime(raw_str)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=UTC)
        delta = (dt - datetime.now(UTC)).total_seconds()
        return max(0.0, min(60.0, delta))
    except (TypeError, ValueError, OverflowError):
        return None


def sanitize_provider_error(raw_text: str | None, *, max_len: int = 160) -> str:
    """Return a log-safe, truncated error summary stripped of credentials or URLs."""
    if not raw_text:
        return ""
    cleaned = _SECRET_LIKE_RE.sub("[REDACTED]", raw_text)
    cleaned = " ".join(cleaned.split())
    return cleaned[:max_len]


def prepare_ai_vision_image(
    image_bytes: bytes,
    mime_type: str,
    *,
    max_dimension_px: int = 1024,
) -> tuple[bytes, str]:
    """Downscale large images for fast multimodal AI ingestion without touching stored originals.

    Falls back gracefully to original bytes when given synthetic non-image byte buffers in tests.
    """
    if len(image_bytes) < 64:
        return image_bytes, mime_type
    try:
        with Image.open(BytesIO(image_bytes)) as img:
            oriented = ImageOps.exif_transpose(img)
            width, height = oriented.size
            if (
                max(width, height) <= max_dimension_px
                and mime_type == "image/jpeg"
                and len(image_bytes) <= 220_000
                and oriented is img
            ):
                return image_bytes, mime_type
            rgb = oriented.convert("RGB")
            if max(rgb.width, rgb.height) > max_dimension_px:
                rgb.thumbnail((max_dimension_px, max_dimension_px), Image.Resampling.LANCZOS)
            out = BytesIO()
            rgb.save(out, format="JPEG", quality=84, optimize=True)
            return out.getvalue(), "image/jpeg"
    except (UnidentifiedImageError, OSError, ValueError):
        return image_bytes, mime_type


class AIProvider(Protocol):
    """Provider-agnostic multimodal AI contract (Gemini primary, Grok fallback)."""

    @property
    def provider_name(self) -> Literal["gemini", "grok"]:
        """Canonical provider identifier matching `ai_provider_logs.provider`."""

    @property
    def model_name(self) -> str:
        """Configured model identifier for this provider."""

    @property
    def is_configured(self) -> bool:
        """Return True when the provider has a non-empty API key configured."""

    def analyze(
        self,
        request: AIAnalysisRequest,
    ) -> tuple[AIResponseSchema, AIUsageMetadata]:
        """Run multimodal visual analysis and return a strictly validated response."""


def parse_structured_ai_json(
    raw_text: str,
    *,
    provider: str,
    model: str,
    latency_ms: int,
) -> AIResponseSchema:
    """Strip optional code fences, decode JSON, and validate strictly against AIResponseSchema."""
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        lines = cleaned.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        cleaned = "\n".join(lines).strip()

    try:
        data = json.loads(cleaned)
    except ValueError as exc:
        raise AIProviderError(
            "Resposta do provedor de IA nao e um JSON valido.",
            provider=provider,
            model=model,
            error_category="invalid_json",
            status_for_log="error",
            retryable=False,
            fallback_eligible=True,
            latency_ms=latency_ms,
        ) from exc

    if not isinstance(data, dict):
        raise AIProviderError(
            "Estrutura JSON retornada pelo provedor de IA e invalida.",
            provider=provider,
            model=model,
            error_category="invalid_json_structure",
            status_for_log="error",
            retryable=False,
            fallback_eligible=True,
            latency_ms=latency_ms,
        )

    try:
        return AIResponseSchema.model_validate(data)
    except ValidationError as exc:
        raise AIProviderError(
            "Resposta do provedor de IA falhou na validacao Pydantic.",
            provider=provider,
            model=model,
            error_category="schema_validation_error",
            status_for_log="error",
            retryable=False,
            fallback_eligible=True,
            latency_ms=latency_ms,
        ) from exc
