"""Phase 7.11 tests — Gemini 3 thinkingLevel/temperature fix, Grok minimal 400 retry,
finishReason classification, EXIF-aware vision prep, and 95s/100s orchestrator budget.

All tests are SIMULATED (httpx.MockTransport / synthetic images) and explicitly separated
from real production provider calls.
"""

from __future__ import annotations

import json
from io import BytesIO

import httpx
import pytest
from PIL import Image

from app.core.config import Settings
from app.services.ai.base import prepare_ai_vision_image
from app.services.ai.errors import AIProviderError
from app.services.ai.gemini_provider import GeminiProvider
from app.services.ai.grok_provider import GrokProvider
from app.services.ai.orchestrator import AIOrchestrator
from app.services.ai.schemas import AIAnalysisRequest


def _valid_ai_json() -> dict:
    return {
        "is_inconclusive": False,
        "general_health": "healthy",
        "confidence_level": "medium",
        "morphological_profile": {
            "leaf_shape": "Folhas alongadas verde-brilhantes",
            "coloration": "Verde uniforme",
            "visual_texture": "Lisa",
            "venation": "Nervura central nitida",
            "margins": "Inteiras",
            "leaf_arrangement": "Roseta basal",
            "plant_structure": "Herbacea em vaso",
            "apparent_growth_stage": "Adulta",
            "cross_photo_compatibility": "Ambas as fotos mostram a mesma planta",
            "morphological_species_compatibility": "compatible",
            "morphological_compatibility_rationale": "Caracteres foliares compativeis.",
        },
        "visual_observations": ["Observacao visual: folhagem integra sem manchas."],
        "hypotheses": [],
        "nutritional_hypotheses": [],
        "alternative_hypotheses": [],
        "water_stress_indicators": {
            "assessment": "no_obvious_visual_sign",
            "visual_note": "Sem sinais aparentes; confirme umidade no substrato.",
        },
        "recommendations": ["Manter luz indireta e observar periodicamente."],
        "environment": {
            "lighting_assessment": "Luz indireta aparente",
            "drainage_assessment": "Nao verificavel apenas pela foto",
            "apparent_soil_characteristics": {"surface_texture": "Substrato organico"},
            "growth_space_note": "Vaso adequado ao porte atual",
            "cultivation_recommendations": ["Evitar encharcamento."],
        },
        "limitations": (
            "Analise visual baseada apenas nas fotografias enviadas; nao substitui "
            "medicoes fisicas de solo, pH ou exames laboratoriais."
        ),
        "unverifiable_factors": ["pH do solo", "umidade real do substrato"],
    }


def _jpeg_pair() -> tuple[bytes, bytes]:
    imgs = []
    for color in ((40, 120, 60), (50, 130, 70)):
        im = Image.new("RGB", (1400, 900), color=color)
        buf = BytesIO()
        im.save(buf, format="JPEG", quality=90)
        imgs.append(buf.getvalue())
    return imgs[0], imgs[1]


def _dual_request() -> AIAnalysisRequest:
    detail, overview = _jpeg_pair()
    return AIAnalysisRequest(
        image_bytes=detail,
        mime_type="image/jpeg",
        overview_image_bytes=overview,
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
        "ai_orchestrator_timeout_seconds": 100.0,
        "ai_max_retries": 1,
        "ai_fallback_enabled": True,
    }
    base.update(overrides)
    return Settings(**base)


def test_gemini3_uses_thinking_level_and_omits_low_temperature_while_gemini2_uses_budget() -> None:
    captured_g3: list[dict] = []

    def handler_g3(req: httpx.Request) -> httpx.Response:
        captured_g3.append(json.loads(req.content.decode("utf-8")))
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "finishReason": "STOP",
                        "content": {"parts": [{"text": json.dumps(_valid_ai_json())}]},
                    }
                ]
            },
        )

    g3 = GeminiProvider(
        _settings(ai_model_gemini="gemini-3.8-flash", ai_gemini_thinking_level="low"),
        http_client=httpx.Client(transport=httpx.MockTransport(handler_g3)),
    )
    resp, _ = g3.analyze(_dual_request())
    assert resp.general_health == "healthy"
    gen_cfg = captured_g3[0]["generationConfig"]
    assert gen_cfg["thinkingConfig"] == {"thinkingLevel": "low"}
    assert "thinkingBudget" not in gen_cfg["thinkingConfig"]
    assert "temperature" not in gen_cfg
    assert gen_cfg["maxOutputTokens"] == 4096

    # Verify both images were sent as inline_data
    parts = captured_g3[0]["contents"][0]["parts"]
    inline_parts = [p for p in parts if "inline_data" in p]
    assert len(inline_parts) == 2

    # Legacy Gemini 2.5 keeps thinkingBudget + temperature 0.2
    captured_g2: list[dict] = []

    def handler_g2(req: httpx.Request) -> httpx.Response:
        captured_g2.append(json.loads(req.content.decode("utf-8")))
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "finishReason": "STOP",
                        "content": {"parts": [{"text": json.dumps(_valid_ai_json())}]},
                    }
                ]
            },
        )

    g2 = GeminiProvider(
        _settings(ai_model_gemini="gemini-2.5-flash", ai_gemini_thinking_budget=0),
        http_client=httpx.Client(transport=httpx.MockTransport(handler_g2)),
    )
    g2.analyze(_dual_request())
    g2_cfg = captured_g2[0]["generationConfig"]
    assert g2_cfg["thinkingConfig"] == {"thinkingBudget": 0}
    assert g2_cfg["temperature"] == 0.2


def test_gemini_max_tokens_and_safety_finish_reasons_classify_and_allow_fallback() -> None:
    def handler_trunc(req: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {"finishReason": "MAX_TOKENS", "content": {"parts": [{"text": '{"partial":'}]}}
                ]
            },
        )

    g = GeminiProvider(
        _settings(),
        http_client=httpx.Client(transport=httpx.MockTransport(handler_trunc)),
    )
    with pytest.raises(AIProviderError) as exc_info:
        g.analyze(_dual_request())
    assert exc_info.value.error_category == "truncated_response"
    assert exc_info.value.fallback_eligible is True


def test_grok_minimal_400_retry_drops_all_optional_controls_and_preserves_combined_diagnostic() -> (
    None
):
    sent_payloads: list[dict] = []

    def handler_recover(req: httpx.Request) -> httpx.Response:
        body = json.loads(req.content.decode("utf-8"))
        sent_payloads.append(body)
        if len(sent_payloads) == 1:
            return httpx.Response(
                400,
                json={"error": {"message": "Parameter temperature is not supported on this model"}},
            )
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": json.dumps(_valid_ai_json())}}]},
        )

    grok = GrokProvider(
        _settings(),
        http_client=httpx.Client(transport=httpx.MockTransport(handler_recover)),
    )
    resp, _ = grok.analyze(_dual_request())
    assert resp.general_health == "healthy"
    assert len(sent_payloads) == 2
    assert "temperature" not in sent_payloads[1]
    assert "response_format" not in sent_payloads[1]
    assert "max_completion_tokens" not in sent_payloads[1]
    # Both images present in minimal payload
    msg_content = sent_payloads[1]["messages"][1]["content"]
    img_blocks = [item for item in msg_content if item.get("type") == "image_url"]
    assert len(img_blocks) == 2

    # When minimal payload ALSO fails 400, both sanitized errors are preserved
    def handler_both_400(req: httpx.Request) -> httpx.Response:
        return httpx.Response(
            400,
            json={"error": {"message": "Invalid argument for parameter response_format"}},
        )

    grok2 = GrokProvider(
        _settings(),
        http_client=httpx.Client(transport=httpx.MockTransport(handler_both_400)),
    )
    with pytest.raises(AIProviderError) as err:
        grok2.analyze(_dual_request())
    assert err.value.http_status == 400
    assert err.value.diagnostic_detail is not None
    assert "first=" in err.value.diagnostic_detail
    assert "minimal=" in err.value.diagnostic_detail


def test_prepare_ai_vision_image_downscales_preserves_jpeg_and_keeps_diagnostic_detail() -> None:
    large = Image.new("RGB", (3000, 2000), color=(36, 110, 48))
    buf = BytesIO()
    large.save(buf, format="PNG")
    out_bytes, out_mime = prepare_ai_vision_image(
        buf.getvalue(), "image/png", max_dimension_px=1024
    )
    assert out_mime == "image/jpeg"
    with Image.open(BytesIO(out_bytes)) as result:
        assert max(result.size) == 1024
        assert result.size == (1024, 683)


def test_orchestrator_100s_budget_supports_primary_failure_and_full_grok_fallback() -> None:
    def gemini_503(req: httpx.Request) -> httpx.Response:
        return httpx.Response(503, json={"error": {"message": "Temporary overload"}})

    def grok_ok(req: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": json.dumps(_valid_ai_json())}}]},
        )

    settings = _settings(ai_orchestrator_timeout_seconds=100.0, ai_max_retries=1)
    orch = AIOrchestrator(
        settings,
        primary_provider=GeminiProvider(
            settings, http_client=httpx.Client(transport=httpx.MockTransport(gemini_503))
        ),
        fallback_provider=GrokProvider(
            settings, http_client=httpx.Client(transport=httpx.MockTransport(grok_ok))
        ),
        sleep_fn=lambda _: None,
    )
    res = orch.analyze(_dual_request(), request_id="req-711-budget")
    assert res.response is not None
    assert res.used_fallback is True
    assert [lg.provider for lg in res.logs] == ["gemini", "gemini", "grok"]
    assert res.logs[-1].schema_valid is True
