"""Primary multimodal AI provider implementation using Google Gemini REST API.

Sends GEMINI_API_KEY exclusively via the `x-goog-api-key` HTTP header (never in URLs
or logs) and validates JSON output strictly against `AIResponseSchema`.
"""

import base64
import time
from typing import Literal

import httpx

from app.core.config import Settings
from app.services.ai.base import parse_structured_ai_json
from app.services.ai.errors import AIProviderError
from app.services.ai.prompts import SYSTEM_INSTRUCTIONS, build_user_prompt
from app.services.ai.schemas import AIAnalysisRequest, AIResponseSchema, AIUsageMetadata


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
        self._timeout = settings.ai_request_timeout_seconds
        self._max_output_tokens = settings.ai_max_output_tokens
        self._http_client = http_client

    @property
    def provider_name(self) -> Literal["gemini", "grok"]:
        return "gemini"

    @property
    def model_name(self) -> str:
        return self._model

    @property
    def is_configured(self) -> bool:
        return bool(self._api_key)

    def analyze(
        self,
        request: AIAnalysisRequest,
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

        encoded_detail = base64.b64encode(request.image_bytes).decode("ascii")
        endpoint = f"{self._base_url}/models/{self._model}:generateContent"

        user_parts: list[dict[str, object]] = [{"text": build_user_prompt(request)}]
        if request.overview_image_bytes is not None and request.overview_mime_type is not None:
            encoded_overview = base64.b64encode(request.overview_image_bytes).decode("ascii")
            user_parts.extend(
                [
                    {"text": "FOTOGRAFIA A — DETALHAMENTO (folhas, nervuras, margens, sintomas):"},
                    {
                        "inline_data": {
                            "mime_type": request.mime_type,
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
                            "mime_type": request.overview_mime_type,
                            "data": encoded_overview,
                        }
                    },
                ]
            )
        else:
            user_parts.append(
                {
                    "inline_data": {
                        "mime_type": request.mime_type,
                        "data": encoded_detail,
                    }
                }
            )

        payload = {
            "system_instruction": {"parts": [{"text": SYSTEM_INSTRUCTIONS}]},
            "contents": [{"role": "user", "parts": user_parts}],
            "generationConfig": {
                "temperature": 0.2,
                "maxOutputTokens": self._max_output_tokens,
                "responseMimeType": "application/json",
            },
        }
        headers = {
            "Content-Type": "application/json",
            "x-goog-api-key": self._api_key,
        }

        started = time.perf_counter()
        try:
            client = self._http_client or httpx.Client(timeout=self._timeout)
            should_close = self._http_client is None
            try:
                response = client.post(endpoint, json=payload, headers=headers)
            finally:
                if should_close:
                    client.close()
        except httpx.TimeoutException as exc:
            elapsed = int((time.perf_counter() - started) * 1000)
            raise AIProviderError(
                "Timeout ao consultar o provedor Gemini.",
                provider=self.provider_name,
                model=self._model,
                error_category="timeout",
                status_for_log="timeout",
                retryable=True,
                fallback_eligible=True,
                latency_ms=elapsed,
            ) from exc
        except httpx.HTTPError as exc:
            elapsed = int((time.perf_counter() - started) * 1000)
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

        elapsed = int((time.perf_counter() - started) * 1000)
        self._raise_for_http_status(response.status_code, elapsed)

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

    def _raise_for_http_status(self, status_code: int, elapsed: int) -> None:
        if status_code < 400:
            return
        if status_code == 429:
            raise AIProviderError(
                "Limite de requisicoes (429) atingido no Gemini.",
                provider=self.provider_name,
                model=self._model,
                error_category="rate_limited",
                status_for_log="rate_limited",
                retryable=True,
                fallback_eligible=True,
                latency_ms=elapsed,
            )
        if status_code in (401, 403):
            raise AIProviderError(
                "Credencial ou permissao rejeitada pelo Gemini.",
                provider=self.provider_name,
                model=self._model,
                error_category="auth_error",
                status_for_log="error",
                retryable=False,
                fallback_eligible=False,
                latency_ms=elapsed,
            )
        if status_code == 400:
            raise AIProviderError(
                "Requisicao rejeitada por validacao no Gemini (HTTP 400).",
                provider=self.provider_name,
                model=self._model,
                error_category="invalid_input",
                status_for_log="error",
                retryable=False,
                fallback_eligible=False,
                latency_ms=elapsed,
            )
        if status_code >= 500 or status_code == 408:
            raise AIProviderError(
                f"Indisponibilidade temporaria do Gemini (HTTP {status_code}).",
                provider=self.provider_name,
                model=self._model,
                error_category=f"http_{status_code}",
                status_for_log="error",
                retryable=True,
                fallback_eligible=True,
                latency_ms=elapsed,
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
        )

    def _extract_text(self, body: dict, elapsed: int) -> str:
        candidates = body.get("candidates") or []
        if not candidates:
            raise AIProviderError(
                "Gemini nao retornou candidatos de resposta.",
                provider=self.provider_name,
                model=self._model,
                error_category="empty_response",
                status_for_log="error",
                retryable=False,
                fallback_eligible=True,
                latency_ms=elapsed,
            )
        parts = ((candidates[0].get("content") or {}).get("parts")) or []
        texts = [str(part["text"]) for part in parts if isinstance(part, dict) and part.get("text")]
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
