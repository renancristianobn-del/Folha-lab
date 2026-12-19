"""Multimodal AI orchestrator coordinating Gemini (primary) and Grok/xAI (fallback).

Fallback & Retry Policy (Phase 7.10):
- Enforces an explicit total deadline (`AI_ORCHESTRATOR_TIMEOUT_SECONDS`) across primary,
  retries, and fallback so synchronous requests stay safely inside Render's proxy timeout.
- Clamps every provider call's read timeout to `min(provider_timeout, remaining_budget)`.
- Timeout: at most 1 additional retry, skipped if remaining budget is too tight when
  fallback is available.
- HTTP 429: respects `Retry-After` header when present and within remaining budget.
- HTTP 503 / 5xx / network errors: bounded exponential backoff with jitter.
- HTTP 400 and HTTP 401/403: never retried blindly; classified and diagnosed.
- Triggers Grok fallback ONLY on technical/recoverable primary errors (`fallback_eligible=True`)
  and NEVER masks valid inconclusive responses or permanent auth/input errors.
"""

from __future__ import annotations

import inspect
import logging
import random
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
MIN_ATTEMPT_BUDGET_SECONDS = 2.0
MIN_PRIMARY_TIMEOUT_RETRY_BUDGET_SECONDS = 15.0

logger = logging.getLogger("folhalab.ai.orchestrator")


def _provider_accepts_timeout_override(provider: AIProvider) -> bool:
    try:
        sig = inspect.signature(provider.analyze)
        return "timeout_override" in sig.parameters
    except (TypeError, ValueError):
        return False


class AIOrchestrator:
    """Coordinates primary/fallback multimodal providers, budgets, retries, and telemetry."""

    def __init__(
        self,
        settings: Settings,
        *,
        primary_provider: AIProvider | None = None,
        fallback_provider: AIProvider | None = None,
        sleep_fn: Callable[[float], None] = time.sleep,
        clock_fn: Callable[[], float] = time.perf_counter,
        jitter_fn: Callable[[float, float], float] = random.uniform,
    ) -> None:
        self._settings = settings
        self._sleep = sleep_fn
        self._clock = clock_fn
        self._jitter = jitter_fn

        if primary_provider is not None:
            self._primary = primary_provider
            self._fallback = fallback_provider
        elif settings.ai_primary_provider == "grok":
            self._primary = GrokProvider(settings)
            self._fallback = fallback_provider or GeminiProvider(settings)
        else:
            self._primary = GeminiProvider(settings)
            self._fallback = fallback_provider or GrokProvider(settings)

    def _provider_configured_timeout(self, provider: AIProvider) -> float:
        explicit = getattr(provider, "timeout_seconds", None)
        if isinstance(explicit, (int, float)) and explicit > 0:
            return float(explicit)
        if provider.provider_name == "grok":
            return float(self._settings.ai_grok_timeout_seconds)
        return float(self._settings.ai_gemini_timeout_seconds)

    def _call_provider(
        self,
        provider: AIProvider,
        request: AIAnalysisRequest,
        *,
        timeout_override: float,
    ) -> tuple[AIResponseSchema, AIUsageMetadata]:
        if _provider_accepts_timeout_override(provider):
            return provider.analyze(request, timeout_override=timeout_override)  # type: ignore[call-arg]
        return provider.analyze(request)

    def _invoke_with_retries(
        self,
        provider: AIProvider,
        request: AIAnalysisRequest,
        *,
        is_fallback: bool,
        logs: list[AIExecutionLog],
        deadline: float,
        has_fallback_available: bool,
    ) -> tuple[AIResponseSchema, AIUsageMetadata]:
        max_attempts = 1 + self._settings.ai_max_retries
        timeout_retries_used = 0
        last_error: AIProviderError | None = None
        provider_timeout = self._provider_configured_timeout(provider)

        for attempt in range(1, max_attempts + 1):
            remaining = deadline - self._clock()
            if remaining < MIN_ATTEMPT_BUDGET_SECONDS:
                budget_error = AIProviderError(
                    "Orcamento total de tempo do orquestrador multimodal esgotado.",
                    provider=provider.provider_name,
                    model=provider.model_name,
                    error_category="orchestrator_timeout",
                    status_for_log="timeout",
                    retryable=False,
                    fallback_eligible=False,
                    latency_ms=0,
                    diagnostic_detail=f"remaining_s={max(0.0, remaining):.2f}",
                )
                logs.append(
                    AIExecutionLog(
                        provider=provider.provider_name,
                        model=provider.model_name,
                        operation=OPERATION_NAME,
                        status="timeout",
                        latency_ms=0,
                        error_category="orchestrator_timeout",
                        attempt=attempt,
                        is_fallback=is_fallback,
                        schema_valid=False,
                        diagnostic_detail=budget_error.diagnostic_detail,
                    )
                )
                raise budget_error

            effective_timeout = min(provider_timeout, remaining)
            try:
                response, usage = self._call_provider(
                    provider,
                    request,
                    timeout_override=effective_timeout,
                )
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
                        attempt=attempt,
                        is_fallback=is_fallback,
                        http_status=200,
                        schema_valid=True,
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
                        attempt=attempt,
                        is_fallback=is_fallback,
                        http_status=exc.http_status,
                        schema_valid=False,
                        diagnostic_detail=exc.diagnostic_detail,
                    )
                )

                if not exc.retryable or attempt >= max_attempts:
                    raise

                remaining_after = deadline - self._clock()
                if remaining_after < MIN_ATTEMPT_BUDGET_SECONDS + 1.0:
                    raise

                # Timeout: at most 1 retry, and preserve budget for fallback when tight
                if exc.error_category == "timeout":
                    if timeout_retries_used >= 1:
                        raise
                    if (
                        not is_fallback
                        and has_fallback_available
                        and remaining_after < MIN_PRIMARY_TIMEOUT_RETRY_BUDGET_SECONDS
                    ):
                        raise
                    timeout_retries_used += 1
                    wait_seconds = min(1.0, max(0.0, remaining_after - MIN_ATTEMPT_BUDGET_SECONDS))
                elif exc.error_category == "rate_limited" and exc.retry_after_seconds is not None:
                    # Respect Retry-After when it fits safely inside remaining orchestrator budget
                    max_safe_wait = remaining_after - (MIN_ATTEMPT_BUDGET_SECONDS + 1.0)
                    if exc.retry_after_seconds > max_safe_wait:
                        raise
                    wait_seconds = max(0.0, exc.retry_after_seconds)
                else:
                    # HTTP 503 / 5xx / transient network: bounded exponential backoff + jitter
                    base_backoff = 0.25 * (2 ** (attempt - 1))
                    jitter = self._jitter(0.0, 0.25)
                    wait_seconds = min(
                        4.0,
                        base_backoff + jitter,
                        max(0.0, remaining_after - MIN_ATTEMPT_BUDGET_SECONDS),
                    )

                if wait_seconds > 0:
                    self._sleep(wait_seconds)

        assert last_error is not None
        raise last_error

    def analyze(
        self,
        request: AIAnalysisRequest,
        *,
        request_id: str | None = None,
    ) -> AIOrchestrationResult:
        """Execute multimodal diagnosis with total deadline, smart retries, and fallback."""
        started = self._clock()
        deadline = started + float(self._settings.ai_orchestrator_timeout_seconds)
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
                    attempt=1,
                    is_fallback=False,
                    schema_valid=False,
                )
            )
            return AIOrchestrationResult(
                response=None,
                usage=None,
                logs=logs,
                used_fallback=False,
                degraded_reason="provider_unconfigured",
                total_latency_ms=int((self._clock() - started) * 1000),
                request_id=request_id,
            )

        has_fallback_available = bool(
            self._settings.ai_fallback_enabled
            and self._fallback is not None
            and self._fallback.is_configured
        )

        try:
            response, usage = self._invoke_with_retries(
                self._primary,
                request,
                is_fallback=False,
                logs=logs,
                deadline=deadline,
                has_fallback_available=has_fallback_available,
            )
            total_ms = int((self._clock() - started) * 1000)
            logger.info(
                "AI orchestration completed request_id=%s primary=%s used_fallback=false "
                "attempts=%d total_latency_ms=%d schema_valid=true",
                request_id or "-",
                self._primary.provider_name,
                usage.attempts,
                total_ms,
            )
            # Valid response (even if is_inconclusive=True) MUST NOT trigger fallback
            return AIOrchestrationResult(
                response=response,
                usage=usage,
                logs=logs,
                used_fallback=False,
                total_latency_ms=total_ms,
                request_id=request_id,
            )
        except AIProviderError as primary_error:
            can_fallback = has_fallback_available and primary_error.fallback_eligible
            remaining = deadline - self._clock()
            if not can_fallback or remaining < MIN_ATTEMPT_BUDGET_SECONDS:
                total_ms = int((self._clock() - started) * 1000)
                reason = (
                    "orchestrator_timeout"
                    if can_fallback and remaining < MIN_ATTEMPT_BUDGET_SECONDS
                    else primary_error.error_category
                )
                logger.warning(
                    "AI orchestration degraded request_id=%s primary=%s reason=%s "
                    "total_latency_ms=%d attempts=%d",
                    request_id or "-",
                    self._primary.provider_name,
                    reason,
                    total_ms,
                    len(logs),
                )
                return AIOrchestrationResult(
                    response=None,
                    usage=None,
                    logs=logs,
                    used_fallback=False,
                    degraded_reason=reason,
                    total_latency_ms=total_ms,
                    request_id=request_id,
                )

            assert self._fallback is not None
            try:
                fallback_response, fallback_usage = self._invoke_with_retries(
                    self._fallback,
                    request,
                    is_fallback=True,
                    logs=logs,
                    deadline=deadline,
                    has_fallback_available=False,
                )
                total_ms = int((self._clock() - started) * 1000)
                logger.info(
                    "AI orchestration completed request_id=%s primary=%s fallback=%s "
                    "used_fallback=true total_latency_ms=%d schema_valid=true",
                    request_id or "-",
                    self._primary.provider_name,
                    self._fallback.provider_name,
                    total_ms,
                )
                return AIOrchestrationResult(
                    response=fallback_response,
                    usage=fallback_usage,
                    logs=logs,
                    used_fallback=True,
                    total_latency_ms=total_ms,
                    request_id=request_id,
                )
            except AIProviderError as fallback_error:
                total_ms = int((self._clock() - started) * 1000)
                degraded = (
                    f"primary:{primary_error.error_category}|"
                    f"fallback:{fallback_error.error_category}"
                )
                logger.warning(
                    "AI orchestration degraded request_id=%s primary=%s fallback=%s "
                    "reason=%s total_latency_ms=%d attempts=%d",
                    request_id or "-",
                    self._primary.provider_name,
                    self._fallback.provider_name,
                    degraded,
                    total_ms,
                    len(logs),
                )
                return AIOrchestrationResult(
                    response=None,
                    usage=None,
                    logs=logs,
                    used_fallback=False,
                    degraded_reason=degraded,
                    total_latency_ms=total_ms,
                    request_id=request_id,
                )
