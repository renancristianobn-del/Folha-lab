"""Phase 7.10 tests — timeouts, smart retry, Retry-After, Grok 400, and orchestrator cap.

All tests here are SIMULATED (virtual clock / httpx.MockTransport) and explicitly separated
from real external API calls. No live credentials or network requests are used.
"""

from __future__ import annotations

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


def _valid_ai_json() -> dict:
    return {
        "is_inconclusive": False,
        "general_health": "mild_stress",
        "confidence_level": "medium",
        "morphological_profile": {
            "leaf_shape": "Folhas lanceoladas",
            "coloration": "Verde-medio com bordas discretamente amareladas",
            "visual_texture": "Lisa",
            "venation": "Nervura central evidente",
            "margins": "Inteiras",
            "leaf_arrangement": "Alterna",
            "plant_structure": "Herbacea em vaso",
            "apparent_growth_stage": "Vegetativo",
            "cross_photo_compatibility": "Consistente entre detalhe e visao geral",
            "morphological_species_compatibility": "compatible",
            "morphological_compatibility_rationale": "Caracteres compativeis com a especie.",
        },
        "visual_observations": ["Observacao visual: discreto amarelamento nas pontas."],
        "hypotheses": [
            {
                "category": "estresse_abiotico",
                "label": "Possivel estresse luminoso ou hidrico moderado",
                "certainty": "hipotese_visual_nao_confirmada",
                "qualitative_confidence": "low",
                "supporting_symptoms": ["Amarelamento discreto nas pontas"],
                "non_matching_symptoms": ["Sem necrose extensa"],
                "other_possible_causes": ["Variacao termica"],
                "confirmation_method": "Acompanhar substrato fisicamente e evolucao em 7 dias.",
                "reference_ids": [],
            }
        ],
        "nutritional_hypotheses": [],
        "alternative_hypotheses": [],
        "water_stress_indicators": {
            "assessment": "indeterminado",
            "visual_note": "Fotografias nao permitem confirmar umidade real do substrato.",
        },
        "recommendations": [
            "Verificar fisicamente o substrato antes de ajustar regas.",
        ],
        "environment": {
            "lighting_assessment": "Luz indireta aparente",
            "drainage_assessment": "Nao verificavel apenas pela foto",
            "apparent_soil_characteristics": {"texture": "Substrato organico escuro"},
            "growth_space_note": "Vaso proporcional ao porte atual",
            "cultivation_recommendations": ["Manter luz difusa e boa ventilacao."],
        },
        "limitations": (
            "Analise visual baseada apenas nas fotografias enviadas; nao substitui "
            "medicoes fisicas de solo, pH ou exames laboratoriais."
        ),
        "unverifiable_factors": ["pH do solo", "umidade interna do substrato"],
    }


def _sample_request() -> AIAnalysisRequest:
    return AIAnalysisRequest(
        image_bytes=b"\xff\xd8\xff\xe0" + b"0" * 120,
        mime_type="image/jpeg",
        overview_image_bytes=b"\xff\xd8\xff\xe0" + b"1" * 120,
        overview_mime_type="image/jpeg",
        scientific_name="Philodendron burle-marxii",
        common_name="Imbe",
        family="Araceae",
        identification_confidence=0.90,
        confidence_tier="moderate",
    )


def _settings(**overrides) -> Settings:
    base = {
        "gemini_api_key": "AIzaSyFakeTestKey000000000000000000",
        "xai_api_key": "xai-fake-test-key-0000000000000",
        "ai_gemini_timeout_seconds": 45.0,
        "ai_grok_timeout_seconds": 45.0,
        "ai_orchestrator_timeout_seconds": 55.0,
        "ai_max_retries": 1,
        "ai_fallback_enabled": True,
    }
    base.update(overrides)
    return Settings(**base)


def test_settings_validate_timeout_bounds_and_orchestrator_invariant() -> None:
    s = _settings()
    assert s.ai_gemini_timeout_seconds == 45.0
    assert s.ai_grok_timeout_seconds == 45.0
    assert s.ai_orchestrator_timeout_seconds == 55.0

    # Orchestrator timeout MUST be >= individual provider timeouts
    with pytest.raises(ValidationError):
        _settings(ai_gemini_timeout_seconds=45.0, ai_orchestrator_timeout_seconds=30.0)

    # Unlimited / unsafe timeouts are rejected
    with pytest.raises(ValidationError):
        _settings(ai_gemini_timeout_seconds=200.0)


@pytest.mark.parametrize("simulated_seconds", [20.0, 35.0, 44.0])
def test_gemini_succeeds_within_45s_budget_at_20s_35s_44s(simulated_seconds: float) -> None:
    now = [0.0]

    def fake_clock() -> float:
        return now[0]

    class _SlowValidGemini:
        provider_name = "gemini"
        model_name = "gemini-3.8-flash"
        is_configured = True
        timeout_seconds = 45.0

        def analyze(self, request: AIAnalysisRequest, *, timeout_override: float | None = None):
            assert timeout_override is not None and timeout_override >= simulated_seconds
            now[0] += simulated_seconds
            return (
                AIResponseSchema.model_validate(_valid_ai_json()),
                AIUsageMetadata(
                    provider="gemini",
                    model=self.model_name,
                    latency_ms=int(simulated_seconds * 1000),
                ),
            )

    orch = AIOrchestrator(
        _settings(),
        primary_provider=_SlowValidGemini(),  # type: ignore[arg-type]
        fallback_provider=None,
        clock_fn=fake_clock,
        sleep_fn=lambda _: None,
    )
    res = orch.analyze(_sample_request(), request_id="req-slow-gemini")
    assert res.response is not None
    assert res.used_fallback is False
    assert res.total_latency_ms == int(simulated_seconds * 1000)
    assert res.logs[0].schema_valid is True
    assert res.logs[0].http_status == 200


def test_gemini_real_timeout_exceeding_45s_triggers_fallback_without_starving_budget() -> None:
    now = [0.0]
    grok_timeout_seen: list[float] = []

    def fake_clock() -> float:
        return now[0]

    class _TimeoutGemini:
        provider_name = "gemini"
        model_name = "gemini-3.8-flash"
        is_configured = True
        timeout_seconds = 45.0
        calls = 0

        def analyze(self, request: AIAnalysisRequest, *, timeout_override: float | None = None):
            self.calls += 1
            now[0] += 45.0
            raise AIProviderError(
                "Timeout Gemini",
                provider="gemini",
                model=self.model_name,
                error_category="timeout",
                status_for_log="timeout",
                retryable=True,
                fallback_eligible=True,
                latency_ms=45000,
            )

    class _FastGrok:
        provider_name = "grok"
        model_name = "grok-4.7"
        is_configured = True
        timeout_seconds = 45.0

        def analyze(self, request: AIAnalysisRequest, *, timeout_override: float | None = None):
            assert timeout_override is not None
            grok_timeout_seen.append(timeout_override)
            now[0] += 3.0
            return (
                AIResponseSchema.model_validate(_valid_ai_json()),
                AIUsageMetadata(provider="grok", model=self.model_name, latency_ms=3000),
            )

    gemini = _TimeoutGemini()
    orch = AIOrchestrator(
        _settings(),
        primary_provider=gemini,  # type: ignore[arg-type]
        fallback_provider=_FastGrok(),  # type: ignore[arg-type]
        clock_fn=fake_clock,
        sleep_fn=lambda _: None,
    )
    res = orch.analyze(_sample_request(), request_id="req-timeout-fallback")

    # Gemini timed out at 45s leaving only 10s (<15s) -> skips Gemini retry & hands 10s to Grok!
    assert gemini.calls == 1
    assert res.response is not None
    assert res.used_fallback is True
    assert grok_timeout_seen == [pytest.approx(10.0, abs=0.1)]
    assert res.total_latency_ms == 48000
    assert [lg.status for lg in res.logs] == ["timeout", "fallback_success"]


def test_http_503_retries_with_exponential_backoff_and_jitter() -> None:
    sleeps: list[float] = []
    calls = {"count": 0}

    def handler(req: httpx.Request) -> httpx.Response:
        calls["count"] += 1
        if calls["count"] == 1:
            return httpx.Response(
                503,
                json={"error": {"status": "UNAVAILABLE", "message": "Overloaded"}},
            )
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {"content": {"parts": [{"text": json.dumps(_valid_ai_json())}]}}
                ],
                "usageMetadata": {"promptTokenCount": 500, "candidatesTokenCount": 300},
            },
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))
    gemini = GeminiProvider(_settings(), http_client=client)
    orch = AIOrchestrator(
        _settings(ai_max_retries=2),
        primary_provider=gemini,
        fallback_provider=None,
        sleep_fn=lambda s: sleeps.append(s),
        jitter_fn=lambda _a, _b: 0.1,
    )
    res = orch.analyze(_sample_request(), request_id="req-503-retry")
    assert res.response is not None
    assert calls["count"] == 2
    assert sleeps == [pytest.approx(0.35, abs=0.01)]
    assert res.logs[0].http_status == 503
    assert res.logs[1].http_status == 200
    assert res.logs[1].attempt == 2


def test_http_429_respects_retry_after_header_and_falls_back_if_exceeds_budget() -> None:
    # Case 1: Retry-After=2s fits inside 55s budget -> sleeps 2s and succeeds on retry
    sleeps: list[float] = []
    calls = {"count": 0}

    def handler_short(req: httpx.Request) -> httpx.Response:
        calls["count"] += 1
        if calls["count"] == 1:
            return httpx.Response(
                429,
                headers={"Retry-After": "2"},
                json={"error": {"status": "RESOURCE_EXHAUSTED", "message": "Rate limit"}},
            )
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {"content": {"parts": [{"text": json.dumps(_valid_ai_json())}]}}
                ]
            },
        )

    short_client = httpx.Client(transport=httpx.MockTransport(handler_short))
    gemini = GeminiProvider(_settings(), http_client=short_client)
    orch = AIOrchestrator(
        _settings(),
        primary_provider=gemini,
        fallback_provider=None,
        sleep_fn=lambda s: sleeps.append(s),
    )
    res = orch.analyze(_sample_request())
    assert res.response is not None
    assert sleeps == [2.0]

    # Case 2: Retry-After=60s exceeds remaining 55s budget -> skips sleep and falls back immediately
    sleeps2: list[float] = []

    def handler_long(req: httpx.Request) -> httpx.Response:
        return httpx.Response(
            429,
            headers={"Retry-After": "60"},
            json={"error": {"status": "RESOURCE_EXHAUSTED", "message": "Rate limit"}},
        )

    def grok_ok(req: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": json.dumps(_valid_ai_json())}}]},
        )

    orch2 = AIOrchestrator(
        _settings(),
        primary_provider=GeminiProvider(
            _settings(), http_client=httpx.Client(transport=httpx.MockTransport(handler_long))
        ),
        fallback_provider=GrokProvider(
            _settings(), http_client=httpx.Client(transport=httpx.MockTransport(grok_ok))
        ),
        sleep_fn=lambda s: sleeps2.append(s),
    )
    res2 = orch2.analyze(_sample_request())
    assert res2.response is not None
    assert res2.used_fallback is True
    assert sleeps2 == []


def test_grok_http_400_diagnoses_payload_without_blind_retry_and_marks_fallback_failed() -> None:
    grok_calls = {"count": 0}

    def gemini_503(req: httpx.Request) -> httpx.Response:
        return httpx.Response(503, json={"error": {"message": "Unavailable"}})

    def grok_400_generic(req: httpx.Request) -> httpx.Response:
        grok_calls["count"] += 1
        return httpx.Response(
            400,
            json={
                "code": "Client specified an invalid argument",
                "error": {
                    "type": "invalid_request_error",
                    "param": "messages[1].content",
                    "message": "Invalid image payload for key xai-super-secret-leak-99999",
                },
            },
        )

    orch = AIOrchestrator(
        _settings(ai_max_retries=0),
        primary_provider=GeminiProvider(
            _settings(), http_client=httpx.Client(transport=httpx.MockTransport(gemini_503))
        ),
        fallback_provider=GrokProvider(
            _settings(), http_client=httpx.Client(transport=httpx.MockTransport(grok_400_generic))
        ),
        sleep_fn=lambda _: None,
    )
    res = orch.analyze(_sample_request(), request_id="req-grok-400")
    assert res.response is None
    assert res.used_fallback is False
    assert grok_calls["count"] == 1  # No blind retry on generic HTTP 400!
    grok_log = [lg for lg in res.logs if lg.provider == "grok"][0]
    assert grok_log.http_status == 400
    assert grok_log.error_category == "image_unsupported"
    assert grok_log.diagnostic_detail is not None
    assert "param=messages[1].content" in grok_log.diagnostic_detail
    assert "xai-super-secret-leak" not in grok_log.diagnostic_detail
    assert "[REDACTED]" in grok_log.diagnostic_detail
    assert res.degraded_reason == "primary:http_503|fallback:image_unsupported"


def test_orchestrator_hard_deadline_stops_when_total_budget_exhausted() -> None:
    now = [0.0]

    def fake_clock() -> float:
        return now[0]

    class _ExhaustingGemini:
        provider_name = "gemini"
        model_name = "gemini-3.8-flash"
        is_configured = True
        timeout_seconds = 45.0

        def analyze(self, request: AIAnalysisRequest, *, timeout_override: float | None = None):
            now[0] += 54.5
            raise AIProviderError(
                "Timeout",
                provider="gemini",
                model=self.model_name,
                error_category="timeout",
                status_for_log="timeout",
                retryable=True,
                fallback_eligible=True,
                latency_ms=54500,
            )

    grok_called = {"called": False}

    class _NeverCalledGrok:
        provider_name = "grok"
        model_name = "grok-4.7"
        is_configured = True
        timeout_seconds = 45.0

        def analyze(self, request: AIAnalysisRequest, *, timeout_override: float | None = None):
            grok_called["called"] = True
            raise AssertionError("Should not run when < 2s remain in orchestrator deadline")

    orch = AIOrchestrator(
        _settings(ai_orchestrator_timeout_seconds=55.0),
        primary_provider=_ExhaustingGemini(),  # type: ignore[arg-type]
        fallback_provider=_NeverCalledGrok(),  # type: ignore[arg-type]
        clock_fn=fake_clock,
        sleep_fn=lambda _: None,
    )
    res = orch.analyze(_sample_request(), request_id="req-deadline")
    assert res.response is None
    assert grok_called["called"] is False
    assert res.degraded_reason == "orchestrator_timeout"
    assert res.total_latency_ms == 54500
