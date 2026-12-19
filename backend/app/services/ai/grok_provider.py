"""Fallback multimodal AI provider implementation using xAI Grok REST API.

Uses XAI_API_KEY via `Authorization: Bearer` header (never logged) against xAI's
OpenAI-compatible `/v1/chat/completions` multimodal endpoint.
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


class GrokProvider:
    """xAI Grok multimodal provider (technical fallback)."""

    def __init__(
        self,
        settings: Settings,
        *,
        http_client: httpx.Client | None = None,
    ) -> None:
        self._api_key = (settings.xai_api_key or "").strip()
        self._model = settings.ai_model_grok.strip()
        self._base_url = settings.xai_base_url.rstrip("/")
        self._timeout = settings.ai_request_timeout_seconds
        self._max_output_tokens = settings.ai_max_output_tokens
        self._http_client = http_client

    @property
    def provider_name(self) -> Literal["gemini", "grok"]:
        return "grok"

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
                "XAI_API_KEY nao configurada neste ambiente.",
                provider=self.provider_name,
                model=self._model,
                error_category="provider_unconfigured",
                status_for_log="error",
                retryable=False,
                fallback_eligible=False,
                latency_ms=0,
            )

        encoded_detail = base64.b64encode(request.image_bytes).decode("ascii")
        detail_uri = f"data:{request.mime_type};base64,{encoded_detail}"
        endpoint = f"{self._base_url}/chat/completions"

        user_content: list[dict[str, object]] = [
            {"type": "text", "text": build_user_prompt(request)},
        ]
        if request.overview_image_bytes is not None and request.overview_mime_type is not None:
            encoded_overview = base64.b64encode(request.overview_image_bytes).decode("ascii")
            overview_uri = f"data:{request.overview_mime_type};base64,{encoded_overview}"
            user_content.extend(
                [
                    {
                        "type": "text",
                        "text": (
                            "FOTOGRAFIA A — DETALHAMENTO "
                            "(folhas, nervuras, margens, sintomas):"
                        ),
                    },
                    {"type": "image_url", "image_url": {"url": detail_uri}},
                    {
                        "type": "text",
                        "text": (
                            "FOTOGRAFIA B — VISÃO GERAL (planta inteira, porte, disposição "
                            "foliar, substrato e ambiente):"
                        ),
                    },
                    {"type": "image_url", "image_url": {"url": overview_uri}},
                ]
            )
        else:
            user_content.append({"type": "image_url", "image_url": {"url": detail_uri}})

        # Grok-4 models require `max_completion_tokens` (legacy `max_tokens` fails with HTTP 400)
        payload = {
            "model": self._model,
            "temperature": 0.2,
            "max_completion_tokens": self._max_output_tokens,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": SYSTEM_INSTRUCTIONS},
                {"role": "user", "content": user_content},
            ],
        }
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self._api_key}",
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
                "Timeout ao consultar o provedor Grok (xAI).",
                provider=self.provider_name,
                model=self._model,
                error_category="timeout",
                status_for_log="timeout",
                retryable=True,
                fallback_eligible=False,
                latency_ms=elapsed,
            ) from exc
        except httpx.HTTPError as exc:
            elapsed = int((time.perf_counter() - started) * 1000)
            raise AIProviderError(
                "Falha de comunicacao ao consultar o provedor Grok (xAI).",
                provider=self.provider_name,
                model=self._model,
                error_category="network_error",
                status_for_log="error",
                retryable=True,
                fallback_eligible=False,
                latency_ms=elapsed,
            ) from exc

        elapsed = int((time.perf_counter() - started) * 1000)
        self._raise_for_http_status(response.status_code, elapsed)

        try:
            body = response.json()
        except ValueError as exc:
            raise AIProviderError(
                "Payload HTTP invalido retornado pelo Grok (xAI).",
                provider=self.provider_name,
                model=self._model,
                error_category="invalid_http_json",
                status_for_log="error",
                retryable=False,
                fallback_eligible=False,
                latency_ms=elapsed,
            ) from exc

        raw_text = self._extract_text(body, elapsed)
        validated = parse_structured_ai_json(
            raw_text,
            provider=self.provider_name,
            model=self._model,
            latency_ms=elapsed,
        )

        usage_block = body.get("usage") or {}
        usage = AIUsageMetadata(
            provider="grok",
            model=self._model,
            latency_ms=elapsed,
            input_tokens=usage_block.get("prompt_tokens"),
            output_tokens=usage_block.get("completion_tokens"),
        )
        return validated, usage

    def _raise_for_http_status(self, status_code: int, elapsed: int) -> None:
        if status_code < 400:
            return
        if status_code == 429:
            raise AIProviderError(
                "Limite de requisicoes (429) atingido no Grok (xAI).",
                provider=self.provider_name,
                model=self._model,
                error_category="rate_limited",
                status_for_log="rate_limited",
                retryable=True,
                fallback_eligible=False,
                latency_ms=elapsed,
            )
        if status_code in (401, 403):
            raise AIProviderError(
                "Credencial ou permissao rejeitada pelo Grok (xAI).",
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
                "Requisicao rejeitada por validacao no Grok (HTTP 400).",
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
                f"Indisponibilidade temporaria do Grok (HTTP {status_code}).",
                provider=self.provider_name,
                model=self._model,
                error_category=f"http_{status_code}",
                status_for_log="error",
                retryable=True,
                fallback_eligible=False,
                latency_ms=elapsed,
            )
        raise AIProviderError(
            f"Erro HTTP {status_code} ao consultar Grok (xAI).",
            provider=self.provider_name,
            model=self._model,
            error_category=f"http_{status_code}",
            status_for_log="error",
            retryable=False,
            fallback_eligible=False,
            latency_ms=elapsed,
        )

    def _extract_text(self, body: dict, elapsed: int) -> str:
        choices = body.get("choices") or []
        if not choices:
            raise AIProviderError(
                "Grok nao retornou choices de resposta.",
                provider=self.provider_name,
                model=self._model,
                error_category="empty_response",
                status_for_log="error",
                retryable=False,
                fallback_eligible=False,
                latency_ms=elapsed,
            )
        content = (choices[0].get("message") or {}).get("content")
        if not isinstance(content, str) or not content.strip():
            raise AIProviderError(
                "Grok retornou conteudo vazio.",
                provider=self.provider_name,
                model=self._model,
                error_category="empty_response",
                status_for_log="error",
                retryable=False,
                fallback_eligible=False,
                latency_ms=elapsed,
            )
        return content
