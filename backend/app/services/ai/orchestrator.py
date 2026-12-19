"""Multimodal AI orchestrator coordinating Gemini (primary) and Grok/xAI (fallback).

Fallback policy:
- Retries bounded transient failures (`timeout`, `rate_limited`, `http_5xx`, `network_error`)
  with exponential backoff.
- Triggers Grok fallback ONLY when the primary provider fails due to a technical/recoverable
  error (`fallback_eligible=True`) and `AI_FALLBACK_ENABLED=true`.
- NEVER triggers fallback when the primary provider returns a valid inconclusive analysis
  or rejects input due to permanent configuration/auth/validation errors.
"""

import time
from collections.abc import Callable

from app.core.config import Settings
from app.services.ai.base import AIProvider
from app.services.ai.errors import AIProviderError
from app.services.ai.gemini_provider import GeminiProvider
from app.services.ai.grok_provider import GrokProvider
from app.services.ai.schemas import (
    AIAnalysisRequest,
    AIExecutionLog,
    AIOrchestrationResult,
    AIResponseSchema,
    AIUsageMetadata,
)

OPERATION_NAME = "multimodal_diagnosis"


class AIOrchestrator:
    """Coordinates primary/fallback multimodal providers, retries, and telemetry logs."""

    def __init__(
        self,
        settings: Settings,
        *,
        primary_provider: AIProvider | None = None,
        fallback_provider: AIProvider | None = None,
        sleep_fn: Callable[[float], None] = time.sleep,
    ) -> None:
        self._settings = settings
        self._sleep = sleep_fn

        if primary_provider is not None:
            self._primary = primary_provider
            self._fallback = fallback_provider
        elif settings.ai_primary_provider == "grok":
            self._primary = GrokProvider(settings)
            self._fallback = fallback_provider or GeminiProvider(settings)
        else:
            self._primary = GeminiProvider(settings)
            self._fallback = fallback_provider or GrokProvider(settings)

    def _invoke_with_retries(
        self,
        provider: AIProvider,
        request: AIAnalysisRequest,
        *,
        is_fallback: bool,
        logs: list[AIExecutionLog],
    ) -> tuple[AIResponseSchema, AIUsageMetadata]:
        max_attempts = 1 + self._settings.ai_max_retries
        last_error: AIProviderError | None = None

        for attempt in range(1, max_attempts + 1):
            try:
                response, usage = provider.analyze(request)
                final_usage = usage.model_copy(
                    update={"attempts": attempt, "used_fallback": is_fallback}
                )
                logs.append(
                    AIExecutionLog(
                        provider=provider.provider_name,
                        model=provider.model_name,
                        operation=OPERATION_NAME,
                        status="fallback_success" if is_fallback else "success",
                        latency_ms=final_usage.latency_ms,
                    )
                )
                return response, final_usage
            except AIProviderError as exc:
                last_error = exc
                logs.append(
                    AIExecutionLog(
                        provider=exc.provider,  # type: ignore[arg-type]
                        model=exc.model,
                        operation=OPERATION_NAME,
                        status=exc.status_for_log,
                        latency_ms=exc.latency_ms,
                        error_category=exc.error_category,
                    )
                )
                if not exc.retryable or attempt >= max_attempts:
                    raise
                backoff_seconds = min(4.0, 0.25 * (2 ** (attempt - 1)))
                self._sleep(backoff_seconds)

        assert last_error is not None
        raise last_error

    def analyze(self, request: AIAnalysisRequest) -> AIOrchestrationResult:
        """Execute multimodal diagnosis with controlled retries and technical fallback."""
        logs: list[AIExecutionLog] = []

        if not self._primary.is_configured:
            logs.append(
                AIExecutionLog(
                    provider=self._primary.provider_name,
                    model=self._primary.model_name,
                    operation=OPERATION_NAME,
                    status="error",
                    latency_ms=0,
                    error_category="provider_unconfigured",
                )
            )
            return AIOrchestrationResult(
                response=None,
                usage=None,
                logs=logs,
                used_fallback=False,
                degraded_reason="provider_unconfigured",
            )

        try:
            response, usage = self._invoke_with_retries(
                self._primary,
                request,
                is_fallback=False,
                logs=logs,
            )
            # Valid response (even if is_inconclusive=True) MUST NOT trigger fallback
            return AIOrchestrationResult(
                response=response,
                usage=usage,
                logs=logs,
                used_fallback=False,
            )
        except AIProviderError as primary_error:
            can_fallback = (
                self._settings.ai_fallback_enabled
                and primary_error.fallback_eligible
                and self._fallback is not None
                and self._fallback.is_configured
            )
            if not can_fallback:
                return AIOrchestrationResult(
                    response=None,
                    usage=None,
                    logs=logs,
                    used_fallback=False,
                    degraded_reason=primary_error.error_category,
                )

            assert self._fallback is not None
            try:
                fallback_response, fallback_usage = self._invoke_with_retries(
                    self._fallback,
                    request,
                    is_fallback=True,
                    logs=logs,
                )
                return AIOrchestrationResult(
                    response=fallback_response,
                    usage=fallback_usage,
                    logs=logs,
                    used_fallback=True,
                )
            except AIProviderError as fallback_error:
                return AIOrchestrationResult(
                    response=None,
                    usage=None,
                    logs=logs,
                    used_fallback=False,
                    degraded_reason=f"primary:{primary_error.error_category}|fallback:{fallback_error.error_category}",
                )
