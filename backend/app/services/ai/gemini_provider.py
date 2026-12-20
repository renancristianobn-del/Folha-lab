"""Primary multimodal AI provider implementation using Google Gemini REST API.

Sends GEMINI_API_KEY exclusively via the `x-goog-api-key` HTTP header (never in URLs
or logs), applies compact vision scaling + bounded thinkingConfig to prevent 15s timeouts
on Gemini Flash models, classifies HTTP/schema errors granularly, and validates JSON output
strictly against `AIResponseSchema`.
"""

import base64
import logging
import re
import time
from typing import Literal

import httpx

from app.core.config import Settings
from app.services.ai.base import (
    build_http_timeout,
    parse_retry_after_header,
    parse_structured_ai_json,
    prepare_ai_vision_image,
    sanitize_provider_error,
)
from app.services.ai.errors import AIProviderError
from app.services.ai.prompts import SYSTEM_INSTRUCTIONS, build_user_prompt
from app.services.ai.schemas import AIAnalysisRequest, AIResponseSchema, AIUsageMetadata

logger = logging.getLogger("folhalab.ai.gemini")


class GeminiProvider:
    """Google Gemini multimodal provider (primary)."""

    def __init__(
        self,
        settings: Settings,
        *,
        http_client: httpx.Client | None = None,
    ) -> None:
        self._api_key = (settings.gemini_api_key or "").strip()
        self._model = settings.ai_model_gemini.strip()
        self._base_url = settings.gemini_base_url.rstrip("/")
        self._timeout = settings.ai_gemini_timeout_seconds
        self._max_output_tokens = settings.ai_max_output_tokens
        self._thinking_budget = settings.ai_gemini_thinking_budget
        self._thinking_level = settings.ai_gemini_thinking_level
        self._vision_max_dim = settings.ai_vision_max_dimension_px
        self._http_client = http_client

    @property
    def timeout_seconds(self) -> float:
        return self._timeout

    @property
    def provider_name(self) -> Literal["gemini", "grok"]:
        return "gemini"

    @property
    def model_name(self) -> str:
        return self._model

    @property
    def is_configured(self) -> bool:
        return bool(self._api_key)

    @property
    def is_gemini3_family(self) -> bool:
        """Gemini 3+ models use `thinkingLevel` and are tuned for default temperature 1.0."""
        match = re.match(r"^gemini-(\d+)", self._model.lower())
        return bool(match and int(match.group(1)) >= 3)

    def _build_payload(
        self,
        user_parts: list[dict[str, object]],
        *,
        include_thinking_config: bool,
    ) -> dict[str, object]:
        gen_config: dict[str, object] = {
            "maxOutputTokens": self._max_output_tokens,
            "responseMimeType": "application/json",
        }
        if self.is_gemini3_family:
            # Gemini 3: low temperatures can cause looping/very long generations (timeouts);
            # keep provider default temperature and bound reasoning via thinkingLevel.
            if include_thinking_config:
                gen_config["thinkingConfig"] = {"thinkingLevel": self._thinking_level}
        else:
            gen_config["temperature"] = 0.2
            if include_thinking_config and self._thinking_budget >= 0:
                gen_config["thinkingConfig"] = {"thinkingBudget": self._thinking_budget}

        return {
            "system_instruction": {"parts": [{"text": SYSTEM_INSTRUCTIONS}]},
            "contents": [{"role": "user", "parts": user_parts}],
            "generationConfig": gen_config,
        }

    def analyze(
        self,
        request: AIAnalysisRequest,
        *,
        timeout_override: float | None = None,
    ) -> tuple[AIResponseSchema, AIUsageMetadata]:
        if not self._api_key:
            raise AIProviderError(
                "GEMINI_API_KEY nao configurada neste ambiente.",
                provider=self.provider_name,
                model=self._model,
                error_category="provider_unconfigured",
                status_for_log="error",
                retryable=False,
                fallback_eligible=False,
                latency_ms=0,
            )

        effective_timeout = (
            min(self._timeout, timeout_override)
            if timeout_override is not None
            else self._timeout
        )

        detail_bytes, detail_mime = prepare_ai_vision_image(
            request.image_bytes,
            request.mime_type,
            max_dimension_px=self._vision_max_dim,
        )
        encoded_detail = base64.b64encode(detail_bytes).decode("ascii")
        endpoint = f"{self._base_url}/models/{self._model}:generateContent"

        user_parts: list[dict[str, object]] = [{"text": build_user_prompt(request)}]
        if request.overview_image_bytes is not None and request.overview_mime_type is not None:
            ov_bytes, ov_mime = prepare_ai_vision_image(
                request.overview_image_bytes,
                request.overview_mime_type,
                max_dimension_px=self._vision_max_dim,
            )
            encoded_overview = base64.b64encode(ov_bytes).decode("ascii")
            user_parts.extend(
                [
                    {
                        "text": (
                            "FOTOGRAFIA A — DETALHAMENTO "
                            "(folhas, nervuras, margens, sintomas):"
                        )
                    },
                    {
                        "inline_data": {
                            "mime_type": detail_mime,
                            "data": encoded_detail,
                        }
                    },
                    {
                        "text": (
                            "FOTOGRAFIA B — VISÃO GERAL (planta inteira, porte, disposição "
                            "foliar, substrato e ambiente):"
                        )
                    },
                    {
                        "inline_data": {
                            "mime_type": ov_mime,
                            "data": encoded_overview,
                        }
                    },
                ]
            )
        else:
            user_parts.append(
                {
                    "inline_data": {
                        "mime_type": detail_mime,
                        "data": encoded_detail,
                    }
                }
            )

        headers = {
            "Content-Type": "application/json",
            "x-goog-api-key": self._api_key,
        }
        use_thinking = self.is_gemini3_family or self._thinking_budget >= 0
        payload = self._build_payload(user_parts, include_thinking_config=use_thinking)

        started = time.perf_counter()
        response = self._post(
            endpoint,
            payload,
            headers,
            started,
            timeout_seconds=effective_timeout,
        )

        # If a model explicitly rejects thinkingConfig with HTTP 400, retry once without it
        if response.status_code == 400 and use_thinking:
            err_detail = self._extract_error_detail(response)
            lowered = err_detail.lower()
            if any(
                k in lowered
                for k in (
                    "thinkingconfig",
                    "thinkingbudget",
                    "thinkinglevel",
                    "thinking",
                    "unknown name",
                )
            ):
                logger.warning(
                    "Gemini model=%s rejected thinkingConfig; retrying once without it",
                    self._model,
                )
                fallback_payload = self._build_payload(user_parts, include_thinking_config=False)
                response = self._post(
                    endpoint,
                    fallback_payload,
                    headers,
                    started,
                    timeout_seconds=effective_timeout,
                )

        elapsed = int((time.perf_counter() - started) * 1000)
        self._raise_for_http_status(response, elapsed)

        try:
            body = response.json()
        except ValueError as exc:
            raise AIProviderError(
                "Payload HTTP invalido retornado pelo Gemini.",
                provider=self.provider_name,
                model=self._model,
                error_category="invalid_http_json",
                status_for_log="error",
                retryable=False,
                fallback_eligible=True,
                latency_ms=elapsed,
            ) from exc

        raw_text = self._extract_text(body, elapsed)
        validated = parse_structured_ai_json(
            raw_text,
            provider=self.provider_name,
            model=self._model,
            latency_ms=elapsed,
        )

        usage_block = body.get("usageMetadata") or {}
        usage = AIUsageMetadata(
            provider="gemini",
            model=self._model,
            latency_ms=elapsed,
            input_tokens=usage_block.get("promptTokenCount"),
            output_tokens=usage_block.get("candidatesTokenCount"),
        )
        return validated, usage

    def _post(
        self,
        endpoint: str,
        payload: dict[str, object],
        headers: dict[str, str],
        started: float,
        *,
        timeout_seconds: float | None = None,
    ) -> httpx.Response:
        effective_timeout = timeout_seconds if timeout_seconds is not None else self._timeout
        try:
            client = self._http_client or httpx.Client(
                timeout=build_http_timeout(effective_timeout)
            )
            should_close = self._http_client is None
            try:
                return client.post(endpoint, json=payload, headers=headers)
            finally:
                if should_close:
                    client.close()
        except httpx.TimeoutException as exc:
            elapsed = int((time.perf_counter() - started) * 1000)
            logger.warning(
                "Gemini timeout model=%s timeout_s=%.1f latency_ms=%d",
                self._model,
                effective_timeout,
                elapsed,
            )
            raise AIProviderError(
                "Timeout ao consultar o provedor Gemini.",
                provider=self.provider_name,
                model=self._model,
                error_category="timeout",
                status_for_log="timeout",
                retryable=True,
                fallback_eligible=True,
                latency_ms=elapsed,
                diagnostic_detail=f"read_timeout_s={effective_timeout:.1f}",
            ) from exc
        except httpx.HTTPError as exc:
            elapsed = int((time.perf_counter() - started) * 1000)
            logger.warning(
                "Gemini network error model=%s error=%s latency_ms=%d",
                self._model,
                type(exc).__name__,
                elapsed,
            )
            raise AIProviderError(
                "Falha de comunicacao ao consultar o provedor Gemini.",
                provider=self.provider_name,
                model=self._model,
                error_category="network_error",
                status_for_log="error",
                retryable=True,
                fallback_eligible=True,
                latency_ms=elapsed,
            ) from exc

    @staticmethod
    def _extract_error_detail(response: httpx.Response) -> str:
        try:
            err_body = response.json()
            if isinstance(err_body, dict):
                err_obj = err_body.get("error")
                if isinstance(err_obj, dict):
                    parts = [
                        str(err_obj.get("status") or ""),
                        str(err_obj.get("message") or ""),
                    ]
                    return sanitize_provider_error(" ".join(p for p in parts if p))
                if isinstance(err_obj, str):
                    return sanitize_provider_error(err_obj)
        except ValueError:
            pass
        return sanitize_provider_error(response.text)

    def _raise_for_http_status(self, response: httpx.Response, elapsed: int) -> None:
        status_code = response.status_code
        if status_code < 400:
            return

        detail = self._extract_error_detail(response)
        lowered = detail.lower()

        if status_code == 429:
            category = "rate_limited"
            retry_after = parse_retry_after_header(response.headers)
            logger.warning(
                "Gemini HTTP 429 model=%s latency_ms=%d retry_after=%s detail=%s",
                self._model,
                elapsed,
                retry_after,
                detail,
            )
            raise AIProviderError(
                "Limite de requisicoes (429) atingido no Gemini.",
                provider=self.provider_name,
                model=self._model,
                error_category=category,
                status_for_log="rate_limited",
                retryable=True,
                fallback_eligible=True,
                latency_ms=elapsed,
                http_status=status_code,
                retry_after_seconds=retry_after,
                diagnostic_detail=detail,
            )
        if status_code in (401, 403):
            logger.warning(
                "Gemini auth error HTTP %d model=%s latency_ms=%d detail=%s",
                status_code,
                self._model,
                elapsed,
                detail,
            )
            raise AIProviderError(
                "Credencial ou permissao rejeitada pelo Gemini.",
                provider=self.provider_name,
                model=self._model,
                error_category="auth_error",
                status_for_log="error",
                retryable=False,
                fallback_eligible=False,
                latency_ms=elapsed,
                http_status=status_code,
                diagnostic_detail=detail,
            )
        if status_code == 404 or "not found" in lowered or (
            "model" in lowered and "exist" in lowered
        ):
            logger.warning(
                "Gemini model unavailable HTTP %d model=%s latency_ms=%d detail=%s",
                status_code,
                self._model,
                elapsed,
                detail,
            )
            raise AIProviderError(
                f"Modelo Gemini indisponivel ou inexistente ({self._model}).",
                provider=self.provider_name,
                model=self._model,
                error_category="model_unavailable",
                status_for_log="error",
                retryable=False,
                fallback_eligible=True,
                latency_ms=elapsed,
                http_status=status_code,
                diagnostic_detail=detail,
            )
        if status_code == 400:
            is_image_err = any(k in lowered for k in ("image", "mime", "inline_data", "unable to"))
            category = "image_unsupported" if is_image_err else "invalid_input"
            logger.warning(
                "Gemini HTTP 400 model=%s category=%s latency_ms=%d detail=%s",
                self._model,
                category,
                elapsed,
                detail,
            )
            raise AIProviderError(
                "Requisicao rejeitada por validacao no Gemini (HTTP 400).",
                provider=self.provider_name,
                model=self._model,
                error_category=category,
                status_for_log="error",
                retryable=False,
                fallback_eligible=False,
                latency_ms=elapsed,
                http_status=status_code,
                diagnostic_detail=detail,
            )
        if status_code >= 500 or status_code == 408:
            logger.warning(
                "Gemini transient HTTP %d model=%s latency_ms=%d detail=%s",
                status_code,
                self._model,
                elapsed,
                detail,
            )
            raise AIProviderError(
                f"Indisponibilidade temporaria do Gemini (HTTP {status_code}).",
                provider=self.provider_name,
                model=self._model,
                error_category=f"http_{status_code}",
                status_for_log="error",
                retryable=True,
                fallback_eligible=True,
                latency_ms=elapsed,
                http_status=status_code,
                diagnostic_detail=detail,
            )

        logger.warning(
            "Gemini HTTP %d model=%s latency_ms=%d detail=%s",
            status_code,
            self._model,
            elapsed,
            detail,
        )
        raise AIProviderError(
            f"Erro HTTP {status_code} ao consultar Gemini.",
            provider=self.provider_name,
            model=self._model,
            error_category=f"http_{status_code}",
            status_for_log="error",
            retryable=False,
            fallback_eligible=False,
            latency_ms=elapsed,
            http_status=status_code,
            diagnostic_detail=detail,
        )

    def _extract_text(self, body: dict, elapsed: int) -> str:
        candidates = body.get("candidates") or []
        if not candidates:
            block_reason = (body.get("promptFeedback") or {}).get("blockReason")
            raise AIProviderError(
                "Gemini nao retornou candidatos de resposta.",
                provider=self.provider_name,
                model=self._model,
                error_category="blocked_prompt" if block_reason else "empty_response",
                status_for_log="error",
                retryable=False,
                fallback_eligible=True,
                latency_ms=elapsed,
                http_status=200,
                diagnostic_detail=f"block_reason={block_reason}" if block_reason else None,
            )
        finish_reason = str(candidates[0].get("finishReason") or "").upper()
        if finish_reason == "MAX_TOKENS":
            # JSON truncated by maxOutputTokens (thinking tokens may consume part of the budget)
            raise AIProviderError(
                "Resposta do Gemini truncada por limite de tokens de saida.",
                provider=self.provider_name,
                model=self._model,
                error_category="truncated_response",
                status_for_log="error",
                retryable=False,
                fallback_eligible=True,
                latency_ms=elapsed,
                http_status=200,
                diagnostic_detail=f"finish_reason=MAX_TOKENS max_output={self._max_output_tokens}",
            )
        if finish_reason in {"SAFETY", "PROHIBITED_CONTENT", "RECITATION", "BLOCKLIST", "SPII"}:
            raise AIProviderError(
                "Resposta do Gemini bloqueada por politica do provedor.",
                provider=self.provider_name,
                model=self._model,
                error_category="blocked_response",
                status_for_log="error",
                retryable=False,
                fallback_eligible=True,
                latency_ms=elapsed,
                http_status=200,
                diagnostic_detail=f"finish_reason={finish_reason}",
            )
        parts = ((candidates[0].get("content") or {}).get("parts")) or []
        # Skip internal thought parts when present; keep final textual JSON output
        texts = [
            str(part["text"])
            for part in parts
            if isinstance(part, dict) and part.get("text") and not part.get("thought")
        ]
        if not texts:
            raise AIProviderError(
                "Gemini retornou resposta sem conteudo textual JSON.",
                provider=self.provider_name,
                model=self._model,
                error_category="empty_response",
                status_for_log="error",
                retryable=False,
                fallback_eligible=True,
                latency_ms=elapsed,
            )
        return "\n".join(texts)
