"""Normalized error hierarchy for multimodal AI providers."""

from typing import Literal

LogStatus = Literal["success", "fallback_success", "error", "timeout", "rate_limited"]


class AIProviderError(Exception):
    """Structured error raised by GeminiProvider or GrokProvider.

    Distinguishes recoverable technical failures (eligible for retry/fallback)
    from permanent configuration, authentication, or invalid-input errors
    (which must NEVER be masked by fallback).
    """

    def __init__(
        self,
        message: str,
        *,
        provider: str,
        model: str,
        error_category: str,
        status_for_log: LogStatus = "error",
        retryable: bool = False,
        fallback_eligible: bool = False,
        latency_ms: int = 0,
        http_status: int | None = None,
        retry_after_seconds: float | None = None,
        diagnostic_detail: str | None = None,
    ) -> None:
        super().__init__(message)
        self.provider = provider
        self.model = model
        self.error_category = error_category
        self.status_for_log: LogStatus = status_for_log
        self.retryable = retryable
        self.fallback_eligible = fallback_eligible
        self.latency_ms = max(0, latency_ms)
        self.http_status = http_status
        self.retry_after_seconds = retry_after_seconds
        self.diagnostic_detail = diagnostic_detail
