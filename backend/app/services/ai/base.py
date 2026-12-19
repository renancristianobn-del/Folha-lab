"""Common provider protocol for decoupled multimodal AI implementations."""

import json
from typing import Literal, Protocol

from pydantic import ValidationError

from app.services.ai.errors import AIProviderError
from app.services.ai.schemas import AIAnalysisRequest, AIResponseSchema, AIUsageMetadata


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
