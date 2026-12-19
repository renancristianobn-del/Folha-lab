"""Unit tests for multimodal AI contracts, GeminiProvider, GrokProvider, and AIOrchestrator."""

import json

import httpx
import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.services.ai.errors import AIProviderError
from app.services.ai.gemini_provider import GeminiProvider
from app.services.ai.grok_provider import GrokProvider
from app.services.ai.orchestrator import AIOrchestrator
from app.services.ai.schemas import AIAnalysisRequest, AIResponseSchema, AIUsageMetadata


def _sample_ai_json(*, inconclusive: bool = False) -> dict:
    return {
        "is_inconclusive": inconclusive,
        "general_health": "inconclusive" if inconclusive else "mild_stress",
        "confidence_level": "low" if inconclusive else "medium",
        "visual_observations": [
            "Folhas com amarelamento discreto nas bordas inferiores visiveis na imagem."
        ],
        "hypotheses": []
        if inconclusive
        else [
            {
                "category": "estresse_luminoso_ou_hidrico",
                "label": "Possivel variacao de luz ou desequilibrio hidrico nao confirmado",
                "certainty": "hipotese_visual_nao_confirmada",
            }
        ],
        "water_stress_indicators": {
            "assessment": "inconclusive" if inconclusive else "mild_visual_variation_unconfirmed",
            "visual_note": (
                "Nao e possivel confirmar necessidade de rega apenas pela fotografia; "
                "verifique fisicamente a umidade do substrato."
            ),
        },
        "recommendations": [
            "Inspecione o substrato ao toque antes de ajustar a frequencia de rega.",
            "Observe o verso das folhas em busca de sinais fisicos de pragas.",
        ],
        "environment": {
            "lighting_assessment": "Iluminacao natural indireta aparente no ambiente",
            "drainage_assessment": "Drenagem nao verificavel apenas pela fotografia",
            "apparent_soil_characteristics": {
                "surface_texture": "substrato escuro superficial aparente",
                "compaction_signs": "nao verificavel com seguranca",
                "visual_note": "Confirmacao fisica recomendada.",
            },
            "growth_space_note": "Vaso de porte medio visivel na imagem.",
            "cultivation_recommendations": [
                "Manter vaso com drenagem livre e luz indireta brilhante."
            ],
        },
        "limitations": (
            "Avaliacao baseada apenas na fotografia enviada; nao mede pH, umidade real, "
            "nutrientes ou composicao quimica do solo."
        ),
        "unverifiable_factors": [
            "pH do solo",
            "umidade real nas camadas profundas do substrato",
            "nutrientes quimicos",
        ],
    }


def _sample_request() -> AIAnalysisRequest:
    return AIAnalysisRequest(
        image_bytes=b"\xff\xd8\xff\xe0" + b"\x00" * 64,
        mime_type="image/jpeg",
        image_type="leaf",
        scientific_name="Monstera deliciosa",
        common_name="Costela-de-adao",
        family="Araceae",
        identification_confidence=0.88,
    )


def test_ai_response_schema_validates_strictly_and_clamps_varchar64() -> None:
    payload = _sample_ai_json()
    payload["environment"]["lighting_assessment"] = "A" * 95
    parsed = AIResponseSchema.model_validate(payload)
    assert len(parsed.environment.lighting_assessment) <= 64
    assert parsed.general_health == "mild_stress"

    bad_payload = _sample_ai_json()
    bad_payload["visual_observations"] = []
    with pytest.raises(ValidationError):
        AIResponseSchema.model_validate(bad_payload)


def test_gemini_provider_success_uses_header_key_and_parses_json() -> None:
    settings = Settings(
        _env_file=None,
        gemini_api_key="dummy-gemini-secret-value",
        ai_model_gemini="gemini-3.8-flash",
    )
    captured_headers: dict[str, str] = {}
    captured_url = ""

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal captured_url
        captured_url = str(request.url)
        captured_headers.update(dict(request.headers))
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "content": {
                            "parts": [{"text": json.dumps(_sample_ai_json())}],
                        }
                    }
                ],
                "usageMetadata": {
                    "promptTokenCount": 320,
                    "candidatesTokenCount": 210,
                },
            },
        )

    with httpx.Client(transport=httpx.MockTransport(handler)) as mock_http:
        provider = GeminiProvider(settings, http_client=mock_http)
        result, usage = provider.analyze(_sample_request())

    assert "dummy-gemini-secret-value" not in captured_url
    assert captured_headers.get("x-goog-api-key") == "dummy-gemini-secret-value"
    assert result.general_health == "mild_stress"
    assert usage.provider == "gemini"
    assert usage.model == "gemini-3.8-flash"
    assert usage.input_tokens == 320
    assert usage.output_tokens == 210


def test_gemini_provider_normalizes_timeout_503_401_and_invalid_json() -> None:
    settings = Settings(_env_file=None, gemini_api_key="dummy-gemini-key")

    def timeout_handler(_: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timeout")

    with httpx.Client(transport=httpx.MockTransport(timeout_handler)) as mock_http:
        with pytest.raises(AIProviderError) as exc_info:
            GeminiProvider(settings, http_client=mock_http).analyze(_sample_request())
        assert exc_info.value.status_for_log == "timeout"
        assert exc_info.value.retryable is True
        assert exc_info.value.fallback_eligible is True

    def auth_handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"error": "invalid api key"})

    with httpx.Client(transport=httpx.MockTransport(auth_handler)) as mock_http:
        with pytest.raises(AIProviderError) as exc_info:
            GeminiProvider(settings, http_client=mock_http).analyze(_sample_request())
        assert exc_info.value.error_category == "auth_error"
        assert exc_info.value.retryable is False
        assert exc_info.value.fallback_eligible is False

    def bad_json_handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"candidates": [{"content": {"parts": [{"text": "not valid json {"}]}}]},
        )

    with httpx.Client(transport=httpx.MockTransport(bad_json_handler)) as mock_http:
        with pytest.raises(AIProviderError) as exc_info:
            GeminiProvider(settings, http_client=mock_http).analyze(_sample_request())
        assert exc_info.value.error_category == "invalid_json"
        assert exc_info.value.fallback_eligible is True


def test_grok_provider_success_uses_bearer_xai_key() -> None:
    settings = Settings(
        _env_file=None,
        xai_api_key="dummy-xai-secret-value",
        ai_model_grok="grok-4.7",
    )
    captured_auth = ""
    captured_payload: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal captured_auth, captured_payload
        captured_auth = request.headers.get("authorization", "")
        captured_payload = json.loads(request.content.decode("utf-8"))
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": json.dumps(_sample_ai_json())}}],
                "usage": {"prompt_tokens": 280, "completion_tokens": 190},
            },
        )

    dual_request = AIAnalysisRequest(
        image_bytes=b"\xff\xd8\xff\xe0" + b"\x01" * 64,
        mime_type="image/jpeg",
        overview_image_bytes=b"\xff\xd8\xff\xe0" + b"\x02" * 64,
        overview_mime_type="image/jpeg",
        image_type="leaf",
        scientific_name="Lactuca sativa",
        common_name="Alface americana",
        family="Asteraceae",
        identification_confidence=0.84,
    )

    with httpx.Client(transport=httpx.MockTransport(handler)) as mock_http:
        provider = GrokProvider(settings, http_client=mock_http)
        result, usage = provider.analyze(dual_request)

    assert captured_auth == "Bearer dummy-xai-secret-value"
    assert "max_completion_tokens" in captured_payload
    assert "max_tokens" not in captured_payload
    user_parts = captured_payload["messages"][1]["content"]
    image_parts = [p for p in user_parts if p.get("type") == "image_url"]
    assert len(image_parts) == 2
    assert any("FOTOGRAFIA A" in str(p.get("text", "")) for p in user_parts)
    assert any("FOTOGRAFIA B" in str(p.get("text", "")) for p in user_parts)
    assert result.general_health == "mild_stress"
    assert usage.provider == "grok"
    assert usage.model == "grok-4.7"


class _FakeProvider:
    def __init__(
        self,
        name: str,
        model: str,
        *,
        configured: bool = True,
        result: AIResponseSchema | None = None,
        error: AIProviderError | None = None,
    ) -> None:
        self._name = name
        self._model = model
        self._configured = configured
        self._result = result
        self._error = error
        self.calls = 0

    @property
    def provider_name(self):
        return self._name

    @property
    def model_name(self) -> str:
        return self._model

    @property
    def is_configured(self) -> bool:
        return self._configured

    def analyze(self, request: AIAnalysisRequest):
        self.calls += 1
        if self._error is not None:
            raise self._error
        assert self._result is not None
        return self._result, AIUsageMetadata(
            provider=self._name,  # type: ignore[arg-type]
            model=self._model,
            latency_ms=120,
        )


def test_orchestrator_falls_back_to_grok_on_gemini_timeout_with_retries() -> None:
    settings = Settings(_env_file=None, ai_fallback_enabled=True, ai_max_retries=2)
    slept: list[float] = []

    gemini_timeout = _FakeProvider(
        "gemini",
        "gemini-3.8-flash",
        error=AIProviderError(
            "Timeout",
            provider="gemini",
            model="gemini-3.8-flash",
            error_category="timeout",
            status_for_log="timeout",
            retryable=True,
            fallback_eligible=True,
            latency_ms=25000,
        ),
    )
    grok_ok = _FakeProvider(
        "grok",
        "grok-4.7",
        result=AIResponseSchema.model_validate(_sample_ai_json()),
    )

    orchestrator = AIOrchestrator(
        settings,
        primary_provider=gemini_timeout,
        fallback_provider=grok_ok,
        sleep_fn=slept.append,
    )
    outcome = orchestrator.analyze(_sample_request())

    assert gemini_timeout.calls == 2  # Phase 7.10: 1 initial + at most 1 retry on timeout
    assert len(slept) == 1
    assert grok_ok.calls == 1
    assert outcome.used_fallback is True
    assert outcome.response is not None
    assert outcome.usage is not None and outcome.usage.provider == "grok"
    assert [log.status for log in outcome.logs] == [
        "timeout",
        "timeout",
        "fallback_success",
    ]


def test_orchestrator_does_not_fallback_on_valid_inconclusive_or_auth_error() -> None:
    settings = Settings(_env_file=None, ai_fallback_enabled=True, ai_max_retries=2)

    # 1. Valid inconclusive response from Gemini -> MUST NOT invoke Grok
    gemini_inconclusive = _FakeProvider(
        "gemini",
        "gemini-3.8-flash",
        result=AIResponseSchema.model_validate(_sample_ai_json(inconclusive=True)),
    )
    grok_unused = _FakeProvider(
        "grok",
        "grok-4.7",
        result=AIResponseSchema.model_validate(_sample_ai_json()),
    )
    outcome_inc = AIOrchestrator(
        settings,
        primary_provider=gemini_inconclusive,
        fallback_provider=grok_unused,
        sleep_fn=lambda _: None,
    ).analyze(_sample_request())

    assert outcome_inc.response is not None
    assert outcome_inc.response.is_inconclusive is True
    assert outcome_inc.used_fallback is False
    assert grok_unused.calls == 0

    # 2. Permanent auth error from Gemini -> MUST NOT invoke Grok
    gemini_auth_err = _FakeProvider(
        "gemini",
        "gemini-3.8-flash",
        error=AIProviderError(
            "Invalid key",
            provider="gemini",
            model="gemini-3.8-flash",
            error_category="auth_error",
            status_for_log="error",
            retryable=False,
            fallback_eligible=False,
            latency_ms=40,
        ),
    )
    outcome_auth = AIOrchestrator(
        settings,
        primary_provider=gemini_auth_err,
        fallback_provider=grok_unused,
        sleep_fn=lambda _: None,
    ).analyze(_sample_request())

    assert outcome_auth.response is None
    assert outcome_auth.degraded_reason == "auth_error"
    assert grok_unused.calls == 0
    assert gemini_auth_err.calls == 1
