"""Fallback multimodal AI provider implementation using xAI Grok REST API.

Uses XAI_API_KEY via `Authorization: Bearer` header (never logged) against xAI's
OpenAI-compatible `/v1/chat/completions` multimodal endpoint, preserves
`max_completion_tokens`, logs sanitized HTTP diagnostics without exposing secrets,
and applies a single safe parameter-compatibility retry when xAI rejects optional
parameters (such as `response_format` or `temperature`) on reasoning models.
"""

import base64
import logging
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

logger = logging.getLogger("folhalab.ai.grok")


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
        self._timeout = settings.ai_grok_timeout_seconds
        self._max_output_tokens = settings.ai_max_output_tokens
        self._vision_max_dim = settings.ai_vision_max_dimension_px
        self._http_client = http_client

    @property
    def timeout_seconds(self) -> float:
        return self._timeout

    @property
    def provider_name(self) -> Literal["gemini", "grok"]:
        return "grok"

    @property
    def model_name(self) -> str:
        return self._model

    @property
    def is_configured(self) -> bool:
        return bool(self._api_key)

    def _build_payload(
        self,
        user_content: list[dict[str, object]],
        *,
        include_optional_controls: bool = True,
        include_max_completion_tokens: bool = True,
    ) -> dict[str, object]:
        # Grok-4 models require `max_completion_tokens` (legacy `max_tokens` fails with HTTP 400)
        payload: dict[str, object] = {
            "model": self._model,
            "messages": [
                {"role": "system", "content": SYSTEM_INSTRUCTIONS},
                {"role": "user", "content": user_content},
            ],
        }
        if include_max_completion_tokens:
            payload["max_completion_tokens"] = self._max_output_tokens
        if include_optional_controls:
            payload["temperature"] = 0.2
            payload["response_format"] = {"type": "json_object"}
        return payload

    def analyze(
        self,
        request: AIAnalysisRequest,
        *,
        timeout_override: float | None = None,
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
        detail_uri = f"data:{detail_mime};base64,{encoded_detail}"
        endpoint = f"{self._base_url}/chat/completions"

        user_content: list[dict[str, object]] = [
            {"type": "text", "text": build_user_prompt(request)},
        ]
        if request.overview_image_bytes is not None and request.overview_mime_type is not None:
            ov_bytes, ov_mime = prepare_ai_vision_image(
                request.overview_image_bytes,
                request.overview_mime_type,
                max_dimension_px=self._vision_max_dim,
            )
            encoded_overview = base64.b64encode(ov_bytes).decode("ascii")
            overview_uri = f"data:{ov_mime};base64,{encoded_overview}"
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

        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self._api_key}",
        }
        payload = self._build_payload(user_content, include_optional_controls=True)

        started = time.perf_counter()
        response = self._post(
            endpoint,
            payload,
            headers,
            started,
            timeout_seconds=effective_timeout,
        )

        # Compatibility retry (single, diagnostic-driven — never a blind repeat):
        # when xAI reports an argument/parameter problem that is NOT about the model or the image,
        # resend ONCE a strictly minimal payload (model + messages only), dropping every optional
        # control (`temperature`, `response_format`, `max_completion_tokens`). JSON output remains
        # enforced by the system instructions and strict Pydantic validation.
        first_400_detail: str | None = None
        if response.status_code == 400:
            err_detail = self._extract_error_detail(response)
            first_400_detail = err_detail
            lowered = err_detail.lower()
            is_model_or_image_err = any(
                k in lowered
                for k in ("model not found", "does not exist", "invalid model", "image", "mime")
            )
            is_param_err = any(
                k in lowered
                for k in (
                    "not supported",
                    "not support",
                    "unsupported",
                    "unknown field",
                    "invalid argument",
                    "argument",
                    "parameter",
                    "param=",
                    "response_format",
                    "temperature",
                    "max_completion_tokens",
                    "json_object",
                )
            )
            if is_param_err and not is_model_or_image_err:
                logger.warning(
                    "Grok HTTP 400 parameter mismatch model=%s detail=%s; retrying minimal payload",
                    self._model,
                    err_detail,
                )
                minimal_payload = self._build_payload(
                    user_content,
                    include_optional_controls=False,
                    include_max_completion_tokens=False,
                )
                response = self._post(
                    endpoint,
                    minimal_payload,
                    headers,
                    started,
                    timeout_seconds=effective_timeout,
                )

        elapsed = int((time.perf_counter() - started) * 1000)
        try:
            self._raise_for_http_status(response, elapsed)
        except AIProviderError as exc:
            if first_400_detail and exc.http_status == 400:
                combined = f"first={first_400_detail} | minimal={exc.diagnostic_detail or ''}"
                exc.diagnostic_detail = sanitize_provider_error(combined, max_len=480)
                logger.warning(
                    "Grok HTTP 400 persisted after minimal payload model=%s detail=%s",
                    self._model,
                    exc.diagnostic_detail,
                )
            raise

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
                "Grok timeout model=%s timeout_s=%.1f latency_ms=%d",
                self._model,
                effective_timeout,
                elapsed,
            )
            raise AIProviderError(
                "Timeout ao consultar o provedor Grok (xAI).",
                provider=self.provider_name,
                model=self._model,
                error_category="timeout",
                status_for_log="timeout",
                retryable=True,
                fallback_eligible=False,
                latency_ms=elapsed,
                diagnostic_detail=f"read_timeout_s={effective_timeout:.1f}",
            ) from exc
        except httpx.HTTPError as exc:
            elapsed = int((time.perf_counter() - started) * 1000)
            logger.warning(
                "Grok network error model=%s error=%s latency_ms=%d",
                self._model,
                type(exc).__name__,
                elapsed,
            )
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

    @staticmethod
    def _extract_error_detail(response: httpx.Response) -> str:
        try:
            err_body = response.json()
            if isinstance(err_body, dict):
                parts: list[str] = []
                if err_body.get("code"):
                    parts.append(str(err_body["code"]))
                err_val = err_body.get("error")
                if isinstance(err_val, dict):
                    parts.append(str(err_val.get("type") or ""))
                    if err_val.get("param"):
                        parts.append(f"param={err_val['param']}")
                    parts.append(str(err_val.get("message") or ""))
                elif isinstance(err_val, str):
                    parts.append(err_val)
                if err_body.get("message") and not parts:
                    parts.append(str(err_body["message"]))
                return sanitize_provider_error(" ".join(p for p in parts if p), max_len=240)
        except ValueError:
            pass
        return sanitize_provider_error(response.text, max_len=240)

    def _raise_for_http_status(self, response: httpx.Response, elapsed: int) -> None:
        status_code = response.status_code
        if status_code < 400:
            return

        detail = self._extract_error_detail(response)
        lowered = detail.lower()

        if status_code == 429:
            retry_after = parse_retry_after_header(response.headers)
            logger.warning(
                "Grok HTTP 429 model=%s latency_ms=%d retry_after=%s detail=%s",
                self._model,
                elapsed,
                retry_after,
                detail,
            )
            raise AIProviderError(
                "Limite de requisicoes (429) atingido no Grok (xAI).",
                provider=self.provider_name,
                model=self._model,
                error_category="rate_limited",
                status_for_log="rate_limited",
                retryable=True,
                fallback_eligible=False,
                latency_ms=elapsed,
                http_status=status_code,
                retry_after_seconds=retry_after,
                diagnostic_detail=detail,
            )
        if status_code in (401, 403):
            logger.warning(
                "Grok auth error HTTP %d model=%s latency_ms=%d detail=%s",
                status_code,
                self._model,
                elapsed,
                detail,
            )
            raise AIProviderError(
                "Credencial ou permissao rejeitada pelo Grok (xAI).",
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
        if status_code == 404 or any(
            k in lowered for k in ("model not found", "does not exist", "invalid model")
        ):
            logger.warning(
                "Grok model unavailable HTTP %d model=%s latency_ms=%d detail=%s",
                status_code,
                self._model,
                elapsed,
                detail,
            )
            raise AIProviderError(
                f"Modelo Grok indisponivel ou inexistente ({self._model}).",
                provider=self.provider_name,
                model=self._model,
                error_category="model_unavailable",
                status_for_log="error",
                retryable=False,
                fallback_eligible=False,
                latency_ms=elapsed,
                http_status=status_code,
                diagnostic_detail=detail,
            )
        if status_code in (400, 415):
            if status_code == 415 or any(
                k in lowered for k in ("image", "mime", "unsupported med")
            ):
                category = "image_unsupported"
            elif any(k in lowered for k in ("not supported", "unsupported", "unknown field")):
                category = "unsupported_parameter"
            else:
                category = "invalid_input"
            logger.warning(
                "Grok HTTP %d model=%s category=%s latency_ms=%d detail=%s",
                status_code,
                self._model,
                category,
                elapsed,
                detail,
            )
            raise AIProviderError(
                f"Requisicao rejeitada por validacao no Grok (HTTP {status_code}).",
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
                "Grok transient HTTP %d model=%s latency_ms=%d detail=%s",
                status_code,
                self._model,
                elapsed,
                detail,
            )
            raise AIProviderError(
                f"Indisponibilidade temporaria do Grok (HTTP {status_code}).",
                provider=self.provider_name,
                model=self._model,
                error_category=f"http_{status_code}",
                status_for_log="error",
                retryable=True,
                fallback_eligible=False,
                latency_ms=elapsed,
                http_status=status_code,
                diagnostic_detail=detail,
            )
        logger.warning(
            "Grok HTTP %d model=%s latency_ms=%d detail=%s",
            status_code,
            self._model,
            elapsed,
            detail,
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
            http_status=status_code,
            diagnostic_detail=detail,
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
