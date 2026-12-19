"""Phase 7 tests: dual-photo quality, taxonomic reconciliation, RAG, Grok-4 fix, and calibration.

Includes the real-world regression case where a distant planter-box photograph of young
iceberg lettuce (`Lactuca sativa`) was previously misclassified as garden cress
(`Lepidium sativum`) with 74% confidence and dark soil misread as foliar necrosis.
"""

from __future__ import annotations

import json
from io import BytesIO

import httpx
from PIL import Image, ImageDraw

from app.core.config import Settings
from app.integrations.gbif.client import GBIFClient, TaxonomicEnrichmentResult
from app.integrations.plantnet.client import BotanicalCandidate, PlantNetClient
from app.services.ai.gemini_provider import GeminiProvider
from app.services.ai.grok_provider import GrokProvider
from app.services.ai.schemas import AIAnalysisRequest
from app.services.botanical.calibration import (
    CalibrationCase,
    CalibrationPrediction,
    evaluate_calibration_suite,
)
from app.services.botanical.reconciliation_service import (
    UserPlantHypothesis,
    reconcile_identifications,
)
from app.services.diagnosis.visual_health_service import analyze_visual_health
from app.services.image_processing.quality import assess_image_quality
from app.services.knowledge.eppo_client import EPPOClient
from app.services.knowledge.knowledge_service import BotanicalKnowledgeService
from app.services.knowledge.pubmed_client import PubMedClient


def _make_textured_leaf_jpeg(size: tuple[int, int] = (900, 900)) -> bytes:
    """High-resolution, sharp, well-lit green leaf photo with clear vein edges."""
    img = Image.new("RGB", size, color=(48, 138, 66))
    draw = ImageDraw.Draw(img)
    for i in range(0, size[0], 24):
        draw.line([(i, 0), (size[0] - i, size[1])], fill=(92, 176, 98), width=3)
    buf = BytesIO()
    img.save(buf, format="JPEG", quality=92)
    return buf.getvalue()


def _make_distant_soil_seedlings_jpeg() -> bytes:
    """Simulates the real case: mostly dark brown soil with tiny green seedlings."""
    img = Image.new("RGB", (640, 480), color=(62, 46, 36))
    draw = ImageDraw.Draw(img)
    # Small green seedling patches occupying ~4% of frame
    for x, y in ((200, 220), (310, 260), (410, 240)):
        draw.ellipse([x, y, x + 28, y + 22], fill=(64, 150, 72))
    buf = BytesIO()
    img.save(buf, format="JPEG", quality=88)
    return buf.getvalue()


def _make_dark_blurry_jpeg() -> bytes:
    """Very dark, flat/unfocused image with almost zero edges."""
    img = Image.new("RGB", (240, 240), color=(14, 14, 14))
    buf = BytesIO()
    img.save(buf, format="JPEG", quality=80)
    return buf.getvalue()


# ---------------------------------------------------------------------------
# 1. Image quality & soil-vs-necrosis fallback regression
# ---------------------------------------------------------------------------
def test_image_quality_flags_distant_soil_and_unusable_dark_blurry_photos() -> None:
    good_q = assess_image_quality(_make_textured_leaf_jpeg(), capture_role="detail")
    assert good_q.is_usable is True
    assert good_q.can_identify_reliably is True
    assert good_q.quality_tier == "good"
    assert good_q.foliage_coverage > 0.5

    distant_q = assess_image_quality(_make_distant_soil_seedlings_jpeg(), capture_role="detail")
    assert distant_q.foliage_coverage < 0.12
    assert distant_q.can_identify_reliably is False
    assert any("Baixa área foliar" in w for w in distant_q.warnings)

    unusable_q = assess_image_quality(_make_dark_blurry_jpeg(), capture_role="detail")
    assert unusable_q.is_usable is False
    assert unusable_q.quality_tier == "unusable"

    # Deterministic visual fallback must NEVER misread dark soil around seedlings as necrosis
    health, _ = analyze_visual_health(
        image_bytes=_make_distant_soil_seedlings_jpeg(),
        image_type="leaf",
    )
    assert health.general_health == "inconclusive"
    assert health.possible_diseases == []


# ---------------------------------------------------------------------------
# 2. REAL REGRESSION CASE: Alface-americana vs. Mastruço (Lepidium sativum)
# ---------------------------------------------------------------------------
def test_regression_iceberg_lettuce_misclassified_as_lepidium_sativum() -> None:
    """Reproduces the exact production failure: distant seedlings of Lactuca sativa returned
    Lepidium sativum (0.7358) from Pl@ntNet. The new reconciliation engine MUST NOT promote
    Lepidium sativum as a high-confidence confirmed identification.
    """
    detail_q = assess_image_quality(_make_distant_soil_seedlings_jpeg(), capture_role="detail")
    overview_q = assess_image_quality(_make_distant_soil_seedlings_jpeg(), capture_role="overview")

    plantnet_candidates = [
        BotanicalCandidate(
            scientific_name="Lepidium sativum",
            common_name="Mastruço",
            family="Brassicaceae",
            genus="Lepidium",
            confidence_score=0.7358,
            plantnet_reference="gbif:5376565",
        ),
        BotanicalCandidate(
            scientific_name="Eruca vesicaria",
            common_name="Rúcula",
            family="Brassicaceae",
            genus="Eruca",
            confidence_score=0.0377,
        ),
    ]
    top_gbif = TaxonomicEnrichmentResult(
        provider="gbif",
        status="success",
        latency_ms=300,
        matched=True,
        scientific_name="Lepidium sativum",
        accepted_scientific_name="Lepidium sativum",
        taxonomic_status="ACCEPTED",
        family="Brassicaceae",
        genus="Lepidium",
        taxonomic_rank="species",
        gbif_taxon_key=5376565,
        vernacular_names=["Mastruço", "Garden cress"],
    )
    user_gbif_lettuce = TaxonomicEnrichmentResult(
        provider="gbif",
        status="success",
        latency_ms=250,
        matched=True,
        scientific_name="Lactuca sativa",
        accepted_scientific_name="Lactuca sativa",
        taxonomic_status="ACCEPTED",
        family="Asteraceae",
        genus="Lactuca",
        taxonomic_rank="species",
        gbif_taxon_key=3140497,
    )

    # Case A: User declares "Alface americana" -> taxonomic divergence detected + inconclusive!
    rec_with_user = reconcile_identifications(
        candidates=plantnet_candidates,
        top_gbif=top_gbif,
        user_hypothesis=UserPlantHypothesis(common_name="Alface americana"),
        user_gbif=user_gbif_lettuce,
        detail_quality=detail_q,
        overview_quality=overview_q,
        dual_photo_provided=True,
    )
    assert rec_with_user.divergence_detected is True
    assert rec_with_user.user_alignment == "divergent"
    assert rec_with_user.status == "inconclusive"
    assert rec_with_user.confidence_tier == "inconclusive"
    assert rec_with_user.requires_new_photos is True
    assert rec_with_user.user_declared_resolved_scientific_name == "Lactuca sativa"
    assert any("Divergência taxonômica" in c for c in rec_with_user.contrary_evidence)

    # Case B: Even WITHOUT user hint, distant low-foliage photo caps 0.7358 to inconclusive!
    rec_without_user = reconcile_identifications(
        candidates=plantnet_candidates,
        top_gbif=top_gbif,
        user_hypothesis=None,
        user_gbif=None,
        detail_quality=detail_q,
        overview_quality=overview_q,
        dual_photo_provided=True,
    )
    assert rec_without_user.status == "inconclusive"
    assert rec_without_user.confidence_tier == "inconclusive"
    assert rec_without_user.requires_new_photos is True


# ---------------------------------------------------------------------------
# 3. Pl@ntNet multi-image + GBIF synonyms/vernaculars + RAG service
# ---------------------------------------------------------------------------
def test_plantnet_multi_image_sends_two_images_and_matching_organs() -> None:
    captured_body = b""

    def _handler(request: httpx.Request) -> httpx.Response:
        nonlocal captured_body
        captured_body = request.content
        return httpx.Response(
            200,
            json={
                "results": [
                    {
                        "score": 0.89,
                        "species": {
                            "scientificNameWithoutAuthor": "Lactuca sativa",
                            "commonNames": ["Alface"],
                            "family": {"scientificNameWithoutAuthor": "Asteraceae"},
                            "genus": {"scientificNameWithoutAuthor": "Lactuca"},
                        },
                        "gbif": {"id": "3140497"},
                    }
                ]
            },
        )

    settings = Settings(_env_file=None, plantnet_api_key="dummy-pn-key")
    with httpx.Client(transport=httpx.MockTransport(_handler)) as mock_http:
        client = PlantNetClient(settings, http_client=mock_http)
        res = client.identify_many(
            [
                (b"\xff\xd8\xffdetail", "image/jpeg", "leaf"),
                (b"\xff\xd8\xffoverview", "image/jpeg", "whole_plant"),
            ]
        )

    assert res.status == "success"
    assert res.candidates[0].scientific_name == "Lactuca sativa"
    decoded = captured_body.decode("utf-8", errors="ignore")
    assert decoded.count('name="images"') == 2
    assert decoded.count('name="organs"') == 2


def test_gbif_fetches_synonyms_and_vernacular_names_and_reconciles_concordantly() -> None:
    def _handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path.endswith("/species/match"):
            return httpx.Response(
                200,
                json={
                    "usageKey": 3140497,
                    "speciesKey": 3140497,
                    "canonicalName": "Lactuca sativa",
                    "species": "Lactuca sativa",
                    "family": "Asteraceae",
                    "genus": "Lactuca",
                    "rank": "SPECIES",
                    "status": "ACCEPTED",
                    "matchType": "EXACT",
                    "synonym": False,
                },
            )
        if path.endswith("/synonyms"):
            return httpx.Response(
                200,
                json={"results": [{"canonicalName": "Lactuca scariola var. sativa"}]},
            )
        if path.endswith("/vernacularNames"):
            return httpx.Response(
                200,
                json={
                    "results": [
                        {"vernacularName": "Alface", "language": "por"},
                        {"vernacularName": "Lettuce", "language": "eng"},
                    ]
                },
            )
        return httpx.Response(404)

    settings = Settings(_env_file=None)
    with httpx.Client(transport=httpx.MockTransport(_handler)) as mock_http:
        res = GBIFClient(settings, http_client=mock_http).match_species(
            "Lactuca sativa",
            include_details=True,
        )

    assert res.matched is True
    assert "Lactuca scariola var. sativa" in res.synonyms
    assert "Alface" in res.vernacular_names


def test_rag_knowledge_service_curated_pubmed_eppo_and_no_sources_fallback() -> None:
    def _pubmed_handler(request: httpx.Request) -> httpx.Response:
        if "esearch.fcgi" in str(request.url):
            return httpx.Response(200, json={"esearchresult": {"idlist": ["39012345"]}})
        return httpx.Response(
            200,
            json={
                "result": {
                    "39012345": {
                        "title": "Tipburn calcium disorder in Lactuca sativa cultivars.",
                        "fulljournalname": "HortScience",
                        "pubdate": "2024",
                    }
                }
            },
        )

    def _eppo_handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=[{"eppocode": "LACSA", "fullname": "Lactuca sativa"}])

    settings = Settings(_env_file=None, eppo_api_token="dummy-eppo-token")
    with (
        httpx.Client(transport=httpx.MockTransport(_pubmed_handler)) as pm_http,
        httpx.Client(transport=httpx.MockTransport(_eppo_handler)) as eppo_http,
    ):
        svc = BotanicalKnowledgeService(
            settings,
            pubmed_client=PubMedClient(settings, http_client=pm_http),
            eppo_client=EPPOClient(settings, http_client=eppo_http),
        )
        ctx = svc.retrieve_for_species(
            scientific_name="Lactuca sativa",
            family="Asteraceae",
            gbif_taxon_key=3140497,
        )

    assert ctx is not None
    ref_ids = {r.ref_id for r in ctx.references}
    assert "GBIF-3140497" in ref_ids
    assert "CUR-1" in ref_ids
    assert "PMID-39012345" in ref_ids
    assert any(r.source_name == "Embrapa Hortaliças" for r in ctx.references)
    assert "Cálcio (Ca)" in ctx.nutritional_profiles

    # Unknown species with offline/unavailable external API -> zero fabricated citations + warning
    def _offline(_: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("offline")

    with httpx.Client(transport=httpx.MockTransport(_offline)) as off_http:
        svc_off = BotanicalKnowledgeService(
            Settings(_env_file=None),
            pubmed_client=PubMedClient(Settings(_env_file=None), http_client=off_http),
            eppo_client=EPPOClient(Settings(_env_file=None)),
        )
        unknown_ctx = svc_off.retrieve_for_species(scientific_name="Planta ficticia rara")

    assert unknown_ctx is not None
    assert unknown_ctx.references == []
    assert any("Nenhuma referência científica verificada" in w for w in unknown_ctx.warnings)


# ---------------------------------------------------------------------------
# 4. Grok-4 `max_completion_tokens` fix & dual labeled images on Gemini + Grok
# ---------------------------------------------------------------------------
def test_grok_uses_max_completion_tokens_and_both_providers_send_dual_labeled_images() -> None:
    sample_json = {
        "is_inconclusive": False,
        "general_health": "healthy",
        "confidence_level": "medium",
        "morphological_profile": {
            "leaf_shape": "Folhas em roseta com margens onduladas",
            "apparent_growth_stage": "Planta jovem em desenvolvimento",
            "cross_photo_compatibility": "Ambas as fotos mostram a mesma planta",
        },
        "visual_observations": ["Folhas verdes túrgidas sem lesões necróticas visíveis."],
        "hypotheses": [],
        "nutritional_hypotheses": [],
        "alternative_hypotheses": [],
        "water_stress_indicators": {
            "assessment": "no_obvious_visual_sign",
            "visual_note": "Verifique fisicamente o substrato antes de regar.",
        },
        "recommendations": ["Manter luz difusa e monitorar regularmente."],
        "environment": {
            "lighting_assessment": "Luz natural indireta aparente",
            "drainage_assessment": "Não verificável apenas pela fotografia",
            "apparent_soil_characteristics": {"surface_texture": "substrato escuro"},
            "cultivation_recommendations": ["Garantir drenagem livre."],
        },
        "limitations": (
            "Avaliação baseada exclusivamente nas fotografias; não mede pH nem umidade real."
        ),
    }

    req = AIAnalysisRequest(
        image_bytes=b"\xff\xd8\xff\xe0" + b"A" * 64,
        mime_type="image/jpeg",
        overview_image_bytes=b"\xff\xd8\xff\xe0" + b"B" * 64,
        overview_mime_type="image/jpeg",
        scientific_name="Lactuca sativa",
    )

    captured_grok_payload: dict = {}

    def _grok_handler(request: httpx.Request) -> httpx.Response:
        nonlocal captured_grok_payload
        captured_grok_payload = json.loads(request.content.decode("utf-8"))
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": json.dumps(sample_json)}}]},
        )

    with httpx.Client(transport=httpx.MockTransport(_grok_handler)) as mock_http:
        grok = GrokProvider(
            Settings(_env_file=None, xai_api_key="dummy-xai", ai_model_grok="grok-4.7"),
            http_client=mock_http,
        )
        grok_resp, _ = grok.analyze(req)

    assert "max_completion_tokens" in captured_grok_payload
    assert "max_tokens" not in captured_grok_payload
    user_parts = captured_grok_payload["messages"][1]["content"]
    image_parts = [p for p in user_parts if p.get("type") == "image_url"]
    assert len(image_parts) == 2
    assert grok_resp.morphological_profile.leaf_shape.startswith("Folhas em roseta")

    captured_gemini_payload: dict = {}

    def _gemini_handler(request: httpx.Request) -> httpx.Response:
        nonlocal captured_gemini_payload
        captured_gemini_payload = json.loads(request.content.decode("utf-8"))
        return httpx.Response(
            200,
            json={"candidates": [{"content": {"parts": [{"text": json.dumps(sample_json)}]}}]},
        )

    with httpx.Client(transport=httpx.MockTransport(_gemini_handler)) as mock_http:
        gemini = GeminiProvider(
            Settings(
                _env_file=None,
                gemini_api_key="dummy-gem",
                ai_model_gemini="gemini-3.8-flash",
            ),
            http_client=mock_http,
        )
        gemini.analyze(req)

    gem_parts = captured_gemini_payload["contents"][0]["parts"]
    inline_parts = [p for p in gem_parts if "inline_data" in p]
    assert len(inline_parts) == 2


# ---------------------------------------------------------------------------
# 5. Calibration evaluation suite (Top-1, Top-3, inconclusive, high-conf error)
# ---------------------------------------------------------------------------
def test_calibration_evaluation_suite_tracks_metrics_and_zero_high_confidence_errors() -> None:
    good_q = assess_image_quality(_make_textured_leaf_jpeg(), capture_role="detail")
    good_ov = assess_image_quality(_make_textured_leaf_jpeg(), capture_role="overview")
    distant_q = assess_image_quality(_make_distant_soil_seedlings_jpeg(), capture_role="detail")
    blurry_q = assess_image_quality(_make_dark_blurry_jpeg(), capture_role="detail")

    gbif_lettuce = TaxonomicEnrichmentResult(
        provider="gbif",
        status="success",
        latency_ms=100,
        matched=True,
        scientific_name="Lactuca sativa",
        family="Asteraceae",
        genus="Lactuca",
        gbif_taxon_key=3140497,
        vernacular_names=["Alface", "Alface americana"],
    )
    gbif_cress = TaxonomicEnrichmentResult(
        provider="gbif",
        status="success",
        latency_ms=100,
        matched=True,
        scientific_name="Lepidium sativum",
        family="Brassicaceae",
        genus="Lepidium",
        gbif_taxon_key=5376565,
        vernacular_names=["Mastruço"],
    )
    gbif_arugula = TaxonomicEnrichmentResult(
        provider="gbif",
        status="success",
        latency_ms=100,
        matched=True,
        scientific_name="Eruca vesicaria",
        family="Brassicaceae",
        genus="Eruca",
        gbif_taxon_key=5376075,
        vernacular_names=["Rúcula"],
    )

    # Run reconciliation across 5 reference cases:
    # 1) Alface-americana real regression (distant photo, Pl@ntNet guessed Lepidium sativum)
    r1 = reconcile_identifications(
        candidates=[
            BotanicalCandidate("Lepidium sativum", "Mastruço", "Brassicaceae", "Lepidium", 0.74),
            BotanicalCandidate("Lactuca sativa", "Alface", "Asteraceae", "Lactuca", 0.08),
        ],
        top_gbif=gbif_cress,
        user_hypothesis=UserPlantHypothesis(common_name="Alface americana"),
        user_gbif=gbif_lettuce,
        detail_quality=distant_q,
        overview_quality=distant_q,
        dual_photo_provided=True,
    )
    # 2) Clear Lactuca sativa crisp lettuce (dual sharp photos)
    r2 = reconcile_identifications(
        candidates=[
            BotanicalCandidate("Lactuca sativa", "Alface crespa", "Asteraceae", "Lactuca", 0.89),
            BotanicalCandidate("Cichorium endivia", "Escarola", "Asteraceae", "Cichorium", 0.05),
        ],
        top_gbif=gbif_lettuce,
        user_hypothesis=UserPlantHypothesis(common_name="Alface crespa"),
        user_gbif=gbif_lettuce,
        detail_quality=good_q,
        overview_quality=good_ov,
        dual_photo_provided=True,
    )
    # 3) True Lepidium sativum (dual sharp photos)
    r3 = reconcile_identifications(
        candidates=[
            BotanicalCandidate("Lepidium sativum", "Mastruço", "Brassicaceae", "Lepidium", 0.86),
            BotanicalCandidate("Eruca vesicaria", "Rúcula", "Brassicaceae", "Eruca", 0.06),
        ],
        top_gbif=gbif_cress,
        user_hypothesis=None,
        user_gbif=None,
        detail_quality=good_q,
        overview_quality=good_ov,
        dual_photo_provided=True,
    )
    # 4) Visually similar Brassicaceae with tight margin (0.44 vs 0.39) -> low confidence
    r4 = reconcile_identifications(
        candidates=[
            BotanicalCandidate("Eruca vesicaria", "Rúcula", "Brassicaceae", "Eruca", 0.44),
            BotanicalCandidate("Lepidium sativum", "Mastruço", "Brassicaceae", "Lepidium", 0.39),
        ],
        top_gbif=gbif_arugula,
        user_hypothesis=None,
        user_gbif=None,
        detail_quality=good_q,
        overview_quality=good_ov,
        dual_photo_provided=True,
    )
    # 5) Dark blurry unusable image -> inconclusive
    r5 = reconcile_identifications(
        candidates=[
            BotanicalCandidate("Lactuca sativa", "Alface", "Asteraceae", "Lactuca", 0.61),
        ],
        top_gbif=gbif_lettuce,
        user_hypothesis=None,
        user_gbif=None,
        detail_quality=blurry_q,
        overview_quality=blurry_q,
        dual_photo_provided=True,
    )

    cases = [
        CalibrationCase("lettuce-regression", "Lactuca sativa", {"baixa_cobertura_foliar"}),
        CalibrationCase("lettuce-crisp", "Lactuca sativa", {"clorose_marginal"}),
        CalibrationCase("cress-sharp", "Lepidium sativum", set()),
        CalibrationCase("similar-brassicaceae", "Eruca vesicaria", {"perfuracoes"}),
        CalibrationCase("blurry-unusable", None, set()),
    ]
    preds = [
        CalibrationPrediction(
            "lettuce-regression",
            r1.status,
            r1.confidence_tier,
            None if r1.status == "inconclusive" else "Lepidium sativum",
            ["Lepidium sativum", "Lactuca sativa"],
            user_concordant=(r1.user_alignment == "concordant"),
            predicted_symptoms={"baixa_cobertura_foliar"},
            recommendations=["Reenvie fotos aproximadas das folhas em foco."],
        ),
        CalibrationPrediction(
            "lettuce-crisp",
            r2.status,
            r2.confidence_tier,
            "Lactuca sativa",
            ["Lactuca sativa", "Cichorium endivia"],
            user_concordant=(r2.user_alignment == "concordant"),
            predicted_symptoms={"clorose_marginal"},
            recommendations=["Verifique fisicamente a umidade do substrato antes de regar."],
        ),
        CalibrationPrediction(
            "cress-sharp",
            r3.status,
            r3.confidence_tier,
            "Lepidium sativum",
            ["Lepidium sativum", "Eruca vesicaria"],
            recommendations=["Mantenha boa drenagem e luz natural."],
        ),
        CalibrationPrediction(
            "similar-brassicaceae",
            r4.status,
            r4.confidence_tier,
            "Eruca vesicaria",
            ["Eruca vesicaria", "Lepidium sativum"],
            predicted_symptoms={"perfuracoes"},
            recommendations=["Inspecione o verso das folhas para descartar pragas."],
        ),
        CalibrationPrediction(
            "blurry-unusable",
            r5.status,
            r5.confidence_tier,
            None,
            [],
            recommendations=["Fotografe novamente em ambiente iluminado."],
        ),
    ]

    metrics = evaluate_calibration_suite(cases, preds, is_real_labeled_photo_corpus=False)
    assert metrics.high_confidence_error_rate == 0.0
    assert metrics.top1_accuracy == 0.75
    assert metrics.top3_accuracy == 1.0
    assert metrics.inconclusive_rate == 0.4
    assert metrics.symptom_precision == 1.0
    assert metrics.symptom_recall == 1.0
    assert metrics.recommendation_safety_rate == 1.0
    assert metrics.is_empirically_calibrated is False
