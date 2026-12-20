"""Phase 7.9 automated regression & verification tests across Frentes A, B, and C.

Covers:
- Frente A: Gemini thinkingConfig + 400 retry + 404 model_unavailable fallback; Grok
  max_completion_tokens + HTTP 400 parameter compatibility retry + granular errors + log redaction.
- Frente B: Taxonomic confidence engine separating raw score, non-double-counting evidence
  support index, and calibrated probability (None until real corpus); Philodendron burle-marxii
  missing-AI cap vs multimodal confirmation vs contradiction; Platt, Isotonic (PAVA), Temperature
  Scaling, Brier Score, ECE, reliability curve, and confusion matrix.
- Frente C: Mobile JPEG/PNG/WebP uploads, EXIF portrait auto-orientation + strip, HEIC/HEIF
  magic-byte rejection, oversized & decompression-bomb guards.
"""

from __future__ import annotations

import json
from io import BytesIO

import httpx
import pytest
from PIL import Image, ImageDraw

from app.core.config import Settings
from app.integrations.gbif.client import TaxonomicEnrichmentResult
from app.integrations.plantnet.client import BotanicalCandidate
from app.services.ai.base import prepare_ai_vision_image, sanitize_provider_error
from app.services.ai.gemini_provider import GeminiProvider
from app.services.ai.grok_provider import GrokProvider
from app.services.ai.orchestrator import AIOrchestrator
from app.services.ai.schemas import AIAnalysisRequest
from app.services.botanical.calibration import (
    CalibrationCase,
    CalibrationPrediction,
    IsotonicCalibrator,
    PlattLogisticCalibrator,
    StatisticalCalibrationRegistry,
    TemperatureScalingCalibrator,
    compute_brier_score,
    compute_confusion_matrix,
    compute_ece,
    compute_reliability_curve,
    evaluate_calibration_suite,
)
from app.services.botanical.reconciliation_service import (
    MultimodalMorphologyEvidence,
    reconcile_identifications,
)
from app.services.image_processing.quality import ImageQualityReport
from app.services.image_processing.validator import (
    ImageValidationError,
    is_heic_or_heif_magic_bytes,
    validate_and_normalize_image,
)


def _sample_ai_json_v79() -> dict:
    return {
        "is_inconclusive": False,
        "general_health": "healthy",
        "confidence_level": "medium",
        "morphological_profile": {
            "leaf_shape": "Folhas alongadas cordado-sagitadas brilhantes",
            "coloration": "Verde-escuro uniforme",
            "visual_texture": "Superfície lisa coriácea",
            "venation": "Nervura central clara com secundárias arqueadas",
            "margins": "Margens inteiras",
            "leaf_arrangement": "Alterna em touceira densa",
            "plant_structure": "Herbácea perene trepadeira/compacta",
            "apparent_growth_stage": "Planta adulta em desenvolvimento ativo",
            "cross_photo_compatibility": (
                "Compatível — ambas as fotografias mostram a mesma planta."
            ),
            "morphological_species_compatibility": "compatible",
            "morphological_compatibility_rationale": (
                "Folhas estreitas cordadas e pecíolos compatíveis com Philodendron burle-marxii."
            ),
        },
        "visual_observations": ["Folhagem turgescente sem manchas necróticas extensas."],
        "hypotheses": [],
        "nutritional_hypotheses": [],
        "alternative_hypotheses": [],
        "water_stress_indicators": {
            "assessment": "no_obvious_visual_sign",
            "visual_note": "Confirme fisicamente a umidade do substrato antes de regar.",
        },
        "recommendations": ["Manter luz indireta difusa e substrato aerado."],
        "environment": {
            "lighting_assessment": "Iluminação indireta moderada aparente",
            "drainage_assessment": "Não verificável apenas pela fotografia",
            "apparent_soil_characteristics": {"surface_texture": "substrato escuro aparente"},
            "growth_space_note": "Vaso proporcional ao porte atual.",
            "cultivation_recommendations": ["Garantir drenagem livre no vaso."],
        },
        "limitations": (
            "Avaliação baseada nas fotografias enviadas; não mede pH, umidade real ou nutrientes."
        ),
        "unverifiable_factors": ["pH do solo", "umidade interna do substrato"],
    }


def _make_image(
    fmt: str,
    size: tuple[int, int] = (400, 300),
    *,
    exif_orientation: int | None = None,
) -> bytes:
    img = Image.new("RGB", size, color=(46, 134, 68))
    draw = ImageDraw.Draw(img)
    draw.rectangle([40, 40, size[0] - 40, size[1] - 40], outline=(24, 80, 38), width=4)
    buf = BytesIO()
    if fmt == "JPEG" and exif_orientation is not None:
        exif = img.getexif()
        exif[0x0112] = exif_orientation
        img.save(buf, format="JPEG", exif=exif.tobytes())
    else:
        img.save(buf, format=fmt)
    return buf.getvalue()


# ---------------------------------------------------------------------------
# FRENTE A — Gemini & Grok diagnostics, thinkingConfig, Grok 400 retry, fallback
# ---------------------------------------------------------------------------


def test_gemini_sends_thinking_budget_and_retries_without_it_on_400() -> None:
    calls: list[dict] = []

    def _handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        calls.append(body)
        if len(calls) == 1:
            return httpx.Response(
                400,
                json={
                    "error": {
                        "status": "INVALID_ARGUMENT",
                        "message": "Unknown name thinkingConfig",
                    }
                },
            )
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {"content": {"parts": [{"text": json.dumps(_sample_ai_json_v79())}]}}
                ],
                "usageMetadata": {"promptTokenCount": 400, "candidatesTokenCount": 250},
            },
        )

    settings = Settings(
        _env_file=None,
        gemini_api_key="dummy-gem-key",
        ai_model_gemini="gemini-3.8-flash",
        ai_gemini_thinking_budget=0,
    )
    large_jpeg = _make_image("JPEG", (1800, 1400))
    req = AIAnalysisRequest(
        image_bytes=large_jpeg,
        mime_type="image/jpeg",
        overview_image_bytes=large_jpeg,
        overview_mime_type="image/jpeg",
        scientific_name="Philodendron burle-marxii",
    )

    with httpx.Client(transport=httpx.MockTransport(_handler)) as mock_http:
        result, usage = GeminiProvider(settings, http_client=mock_http).analyze(req)

    assert len(calls) == 2
    assert calls[0]["generationConfig"]["thinkingConfig"] == {"thinkingLevel": "low"}
    assert "thinkingConfig" not in calls[1]["generationConfig"]
    assert result.morphological_profile.morphological_species_compatibility == "compatible"
    assert usage.provider == "gemini"


def test_grok_retries_minimal_payload_on_400_unsupported_param_and_redacts_secrets() -> None:
    calls: list[dict] = []

    def _handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        calls.append(body)
        if len(calls) == 1:
            return httpx.Response(
                400,
                json={"code": "400", "error": "Argument not supported: response_format"},
            )
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": json.dumps(_sample_ai_json_v79())}}],
                "usage": {"prompt_tokens": 350, "completion_tokens": 220},
            },
        )

    settings = Settings(
        _env_file=None,
        xai_api_key="xai-dummy-secret-999999999999",
        ai_model_grok="grok-4.7",
    )
    req = AIAnalysisRequest(
        image_bytes=_make_image("JPEG", (1400, 1000)),
        mime_type="image/jpeg",
        scientific_name="Philodendron burle-marxii",
    )

    with httpx.Client(transport=httpx.MockTransport(_handler)) as mock_http:
        result, usage = GrokProvider(settings, http_client=mock_http).analyze(req)

    assert len(calls) == 2
    assert "max_completion_tokens" in calls[0]
    assert "max_tokens" not in calls[0]
    assert "response_format" not in calls[1]
    assert "temperature" not in calls[1]
    assert "max_completion_tokens" not in calls[1]
    assert result.general_health == "healthy"
    assert usage.provider == "grok"

    sanitized = sanitize_provider_error(
        "Failed with key=AIzaSy123456789012345678901234567890 Bearer xai-secret123456789"
    )
    assert "AIzaSy" not in sanitized
    assert "xai-secret" not in sanitized
    assert "[REDACTED]" in sanitized


def test_gemini_404_model_unavailable_triggers_grok_fallback_and_vision_resize() -> None:
    resized, mime = prepare_ai_vision_image(
        _make_image("JPEG", (2000, 1500)),
        "image/jpeg",
        max_dimension_px=1024,
    )
    assert mime == "image/jpeg"
    with Image.open(BytesIO(resized)) as out_img:
        assert max(out_img.size) <= 1024

    def _gem_404(_: httpx.Request) -> httpx.Response:
        return httpx.Response(
            404,
            json={"error": {"status": "NOT_FOUND", "message": "Model not found"}},
        )

    def _grok_ok(_: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": json.dumps(_sample_ai_json_v79())}}]},
        )

    settings = Settings(
        _env_file=None,
        gemini_api_key="dummy-gem",
        xai_api_key="dummy-xai",
        ai_fallback_enabled=True,
        ai_max_retries=1,
    )
    req = AIAnalysisRequest(image_bytes=_make_image("JPEG", (640, 640)), mime_type="image/jpeg")

    with (
        httpx.Client(transport=httpx.MockTransport(_gem_404)) as gem_http,
        httpx.Client(transport=httpx.MockTransport(_grok_ok)) as grok_http,
    ):
        orch = AIOrchestrator(
            settings,
            primary_provider=GeminiProvider(settings, http_client=gem_http),
            fallback_provider=GrokProvider(settings, http_client=grok_http),
            sleep_fn=lambda _: None,
        )
        outcome = orch.analyze(req)

    assert outcome.used_fallback is True
    assert outcome.response is not None
    assert outcome.logs[0].error_category == "model_unavailable"
    assert outcome.logs[1].status == "fallback_success"


# ---------------------------------------------------------------------------
# FRENTE B — Taxonomic Confidence Engine & Statistical Calibration Suite
# ---------------------------------------------------------------------------


def test_philodendron_burle_marxii_confidence_separates_raw_support_and_calibration() -> None:
    good_q = ImageQualityReport(
        capture_role="detail",
        width=1200,
        height=900,
        blur_score=14.0,
        avg_brightness=0.48,
        foliage_coverage=0.52,
        resolution_adequate=True,
        is_usable=True,
        can_identify_reliably=True,
        quality_tier="good",
    )
    cands = [
        BotanicalCandidate(
            scientific_name="Philodendron burle-marxii",
            common_name="Filodendro",
            family="Araceae",
            genus="Philodendron",
            confidence_score=0.90,
        ),
        BotanicalCandidate(
            scientific_name="Philodendron hederaceum",
            common_name="Jiboia-verde",
            family="Araceae",
            genus="Philodendron",
            confidence_score=0.08,
        ),
    ]
    gbif_ok = TaxonomicEnrichmentResult(
        provider="gbif",
        status="success",
        latency_ms=40,
        matched=True,
        scientific_name="Philodendron burle-marxii",
        taxonomic_status="ACCEPTED",
        family="Araceae",
        genus="Philodendron",
        gbif_taxon_key=2871001,
    )

    # 1. When Gemini & Grok BOTH fail -> missing evidence REDUCES support & caps at moderate
    rep_no_ai = reconcile_identifications(
        candidates=cands,
        top_gbif=gbif_ok,
        user_hypothesis=None,
        user_gbif=None,
        detail_quality=good_q,
        overview_quality=good_q,
        dual_photo_provided=True,
        multimodal_evidence=MultimodalMorphologyEvidence(
            provider_used="none",
            species_compatibility="unavailable",
        ),
    )
    assert rep_no_ai.raw_provider_score == 0.90
    assert rep_no_ai.top_margin == 0.82
    assert rep_no_ai.confidence_tier == "moderate"
    assert rep_no_ai.evidence_support_index <= 0.85
    assert rep_no_ai.calibrated_probability is None
    assert rep_no_ai.calibration_status == "not_empirically_validated"
    assert len(rep_no_ai.missing_evidences) >= 1

    # 2. When Gemini confirms morphological compatibility -> high support, STILL uncalibrated prob
    rep_with_ai = reconcile_identifications(
        candidates=cands,
        top_gbif=gbif_ok,
        user_hypothesis=None,
        user_gbif=None,
        detail_quality=good_q,
        overview_quality=good_q,
        dual_photo_provided=True,
        multimodal_evidence=MultimodalMorphologyEvidence(
            provider_used="gemini",
            species_compatibility="compatible",
            cross_photo_compatible=True,
        ),
    )
    assert rep_with_ai.confidence_tier == "high"
    assert rep_with_ai.evidence_support_index > rep_no_ai.evidence_support_index
    assert rep_with_ai.calibrated_probability is None
    assert rep_with_ai.calibration_status == "not_empirically_validated"
    visual_sig = rep_with_ai.evidence_breakdown["visual_signal"]
    assert visual_sig["taxonomic_distance_top1_top2"] == "same_genus"  # type: ignore[index]

    # 3. When multimodal AI flags morphological contradiction -> inconclusive
    rep_contra = reconcile_identifications(
        candidates=cands,
        top_gbif=gbif_ok,
        user_hypothesis=None,
        user_gbif=None,
        detail_quality=good_q,
        overview_quality=good_q,
        dual_photo_provided=True,
        multimodal_evidence=MultimodalMorphologyEvidence(
            provider_used="gemini",
            species_compatibility="contradictory",
            cross_photo_compatible=True,
        ),
    )
    assert rep_contra.status == "inconclusive"
    assert rep_contra.confidence_tier == "inconclusive"


def test_statistical_calibrators_metrics_and_empirical_corpus_gate() -> None:
    scores = [0.15, 0.25, 0.35, 0.45, 0.55, 0.65, 0.75, 0.85, 0.92, 0.96]
    labels = [0, 0, 0, 0, 1, 0, 1, 1, 1, 1]

    brier = compute_brier_score(scores, labels)
    ece = compute_ece(scores, labels, num_bins=5)
    curve = compute_reliability_curve(scores, labels, num_bins=5)
    assert brier is not None and 0.0 <= brier <= 1.0
    assert ece is not None and 0.0 <= ece <= 1.0
    assert len(curve) >= 2

    temp = TemperatureScalingCalibrator().fit(scores, labels)
    platt = PlattLogisticCalibrator().fit(scores, labels)
    iso = IsotonicCalibrator().fit(scores, labels)

    assert temp.is_fitted and 0.0 <= temp.predict_proba(0.9) <= 1.0
    assert platt.is_fitted and platt.predict_proba(0.9) > platt.predict_proba(0.2)
    assert iso.is_fitted and iso.predict_proba(0.95) >= iso.predict_proba(0.2)

    # Empirical gate refuses empirically_validated without N >= 200 real labeled samples
    registry = StatisticalCalibrationRegistry()
    assert registry.estimate(0.90).calibrated_probability is None
    assert registry.estimate(0.90).calibration_status == "not_empirically_validated"

    registry.register_fitted_calibrator(
        calibrator=temp,
        method="temperature_scaling",
        corpus_size=10,
        distinct_species=4,
        is_real_field_corpus=False,
    )
    est = registry.estimate(0.90)
    assert est.calibrated_probability is None
    assert est.calibration_status == "experimental"

    matrix = compute_confusion_matrix(
        ["Lactuca sativa", "Philodendron burle-marxii"],
        ["Lepidium sativum", "Philodendron burle-marxii"],
    )
    assert matrix["lactuca sativa"]["lepidium sativum"] == 1
    assert matrix["philodendron burle marxii"]["philodendron burle marxii"] == 1

    suite_metrics = evaluate_calibration_suite(
        [CalibrationCase(case_id="c1", expected_scientific_name="Philodendron burle-marxii")],
        [
            CalibrationPrediction(
                case_id="c1",
                status="completed",
                confidence_tier="high",
                predicted_top1="Philodendron burle-marxii",
                predicted_score=0.90,
            )
        ],
    )
    assert suite_metrics.brier_score is not None
    assert suite_metrics.is_empirically_calibrated is False


# ---------------------------------------------------------------------------
# FRENTE C — Mobile image formats, EXIF orientation, HEIC detection, limits
# ---------------------------------------------------------------------------


def test_mobile_image_validator_handles_jpeg_png_webp_exif_rotation_and_heic_rejection() -> None:
    # 1. JPEG, PNG, and WebP normalize cleanly
    formats = (("JPEG", "image/jpeg"), ("PNG", "image/png"), ("WEBP", "image/webp"))
    for fmt, expected_mime in formats:
        raw = _make_image(fmt, (640, 480))
        processed = validate_and_normalize_image(raw, max_size_bytes=10 * 1024 * 1024)
        assert processed.mime_type == "image/jpeg"
        assert processed.original_mime_type == expected_mime
        assert processed.width == 640 and processed.height == 480

    # 2. Smartphone EXIF orientation=6 (90° CW portrait) is transposed cleanly and EXIF stripped
    rotated_raw = _make_image("JPEG", (640, 480), exif_orientation=6)
    transposed = validate_and_normalize_image(rotated_raw, max_size_bytes=10 * 1024 * 1024)
    assert transposed.width == 480 and transposed.height == 640
    with Image.open(BytesIO(transposed.content)) as out_img:
        assert len(out_img.getexif()) == 0

    # 3. HEIC / HEIF magic bytes are explicitly detected and rejected with actionable message
    fake_heic = b"\x00\x00\x00\x18ftypheic\x00\x00\x00\x00heicmif1"
    assert is_heic_or_heif_magic_bytes(fake_heic) is True
    with pytest.raises(ImageValidationError) as exc_info:
        validate_and_normalize_image(fake_heic, max_size_bytes=10 * 1024 * 1024)
    assert "HEIC/HEIF" in str(exc_info.value)

    # 4. Decompression-bomb pixel cap enforced
    with pytest.raises(ImageValidationError):
        validate_and_normalize_image(
            _make_image("JPEG", (640, 480)),
            max_size_bytes=10 * 1024 * 1024,
            max_pixels=100_000,
        )
