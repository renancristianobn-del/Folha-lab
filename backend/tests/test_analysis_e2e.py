"""End-to-end and regression tests for the FolhaLab Phase 7 dual-photo analysis pipeline.

Covers:
- Unhandled server exceptions preserving CORS headers (`Access-Control-Allow-Origin`) and
  `X-Request-ID` so cross-origin browsers never misclassify 500s as connection failures.
- Mandatory dual-photo validation (`detail_image` + `overview_image`) and low-quality photo gate.
- Full E2E dual-photo upload with cookie auth + cross-site CSRF headers + Pillow EXIF stripping +
  ImageKit private upload (2 files) + Pl@ntNet/GBIF reconciliation + species-conditioned curated
  RAG + Grok fallback + authenticated image read & cross-user isolation for both photos.
- `Idempotency-Key` deduplication preventing duplicate uploads on retry.
- StorageError -> 502 with CORS headers and atomic rollback cleanup.
- Post-upload persistence failure -> DB rollback + orphaned ImageKit delete (both files) + 500 JSON.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from decimal import Decimal
from io import BytesIO
from types import SimpleNamespace
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient
from imagekitio import ImageKit
from PIL import Image, ImageDraw

from app.api.dependencies import get_current_user
from app.api.v1.endpoints.analyses import (
    get_ai_orchestrator,
    get_botanical_service,
    get_knowledge_service,
    get_storage,
)
from app.core.config import Settings
from app.core.database import get_db_session
from app.core.security import ACCESS_COOKIE_NAME
from app.main import create_app
from app.repositories import analysis_repository, botanical_repository
from app.repositories.analysis_repository import AnalysisDetailRecord, AnalysisSummaryRecord
from app.repositories.botanical_repository import PlantImageRecord
from app.repositories.user_repository import UserRecord
from app.services.ai.errors import AIProviderError
from app.services.ai.orchestrator import AIOrchestrator
from app.services.ai.schemas import AIAnalysisRequest, AIResponseSchema, AIUsageMetadata
from app.services.botanical.identification_service import ConsolidatedIdentification
from app.services.botanical.reconciliation_service import TaxonomicReconciliationReport
from app.services.image_processing.storage import StorageError
from app.services.imagekit_storage import ImageKitStorage
from app.services.knowledge.knowledge_service import BotanicalKnowledgeService

VERCEL_ORIGIN = "https://folha-lab.vercel.app"
FAKE_IK_PRIVATE_KEY = "private_e2e_test_key_never_logged_123456"


def _make_textured_leaf_jpeg_with_exif(*, seed_offset: int = 0) -> bytes:
    """Create a sharp, well-lit, green-foliage 640x640 JPEG with EXIF so quality checks pass."""
    img = Image.new("RGB", (640, 640), color=(68, 128, 72))
    draw = ImageDraw.Draw(img)
    # Draw crisp leaf blades, midribs, and secondary veins for strong edge/sharpness metrics
    for x in range(40, 600, 32):
        draw.line([(x, 30), (x + 12, 610)], fill=(28, 92, 42), width=3)
    for y in range(40, 600, 28):
        draw.line([(30, y), (610, y + 10)], fill=(115, 178, 92), width=2)
    draw.ellipse(
        [100 + seed_offset, 100, 540 - seed_offset, 540],
        outline=(22, 74, 34),
        width=5,
    )
    buf = BytesIO()
    exif = img.getexif()
    exif[0x010F] = "TestCamera"
    img.save(buf, format="JPEG", quality=92, exif=exif.tobytes())
    return buf.getvalue()


def _make_dark_blurry_jpeg() -> bytes:
    """Create a tiny dark flat JPEG that MUST fail the Phase 7 quality gate (422)."""
    buf = BytesIO()
    Image.new("RGB", (200, 200), color=(8, 8, 8)).save(buf, format="JPEG")
    return buf.getvalue()


def _sample_ai_response() -> AIResponseSchema:
    return AIResponseSchema.model_validate(
        {
            "is_inconclusive": False,
            "general_health": "mild_stress",
            "confidence_level": "medium",
            "morphological_profile": {
                "leaf_shape": "Folhas obovadas em roseta basal aparente",
                "coloration": "Verde-claro uniforme com leve variação marginal",
                "visual_texture": "Superfície levemente enrugada visível no detalhamento",
                "venation": "Nervura central evidente com ramificações finas",
                "margins": "Margens levemente onduladas sem necrose extensa",
                "leaf_arrangement": "Disposição em roseta jovem",
                "plant_structure": "Porte herbáceo rasteiro em estádio inicial",
                "apparent_growth_stage": "Plântula / estádio vegetativo inicial",
                "cross_photo_compatibility": "Fotografias A e B compatíveis entre si.",
            },
            "visual_observations": [
                "Leve amarelamento discreto nas bordas de duas folhas mais velhas "
                "visíveis na Fotografia A."
            ],
            "hypotheses": [
                {
                    "category": "estresse_hidrico_ou_luminoso",
                    "label": (
                        "Possível variação de luminosidade ou umidade superficial "
                        "do substrato"
                    ),
                    "certainty": "hipotese_visual_nao_confirmada",
                    "qualitative_confidence": "medium",
                    "supporting_symptoms": ["Amarelamento discreto em bordas foliares basais."],
                    "non_matching_symptoms": ["Ausência de murcha generalizada na Fotografia B."],
                    "other_possible_causes": ["Aclimatação inicial após transplante."],
                    "confirmation_method": (
                        "Avaliar umidade do substrato ao toque em 3 cm e monitorar insolação."
                    ),
                    "reference_ids": ["CURATED-LACTUCA-01"],
                }
            ],
            "nutritional_hypotheses": [
                {
                    "nutrient": "Nitrogênio (N)",
                    "leaf_age_affected": "Folhas mais velhas",
                    "symptom_pattern": "Clorose marginal discreta em folhas basais.",
                    "status": "hypothesis",
                    "qualitative_confidence": "low",
                    "supporting_symptoms": ["Clorose discreta em folhas basais."],
                    "non_matching_symptoms": [
                        "Folhas jovens permanecem verde-claras sem estagnação evidente."
                    ],
                    "confirmation_method": (
                        "Análise química de solo/substrato ou análise foliar em laboratório."
                    ),
                    "reference_ids": ["CURATED-LACTUCA-02"],
                }
            ],
            "alternative_hypotheses": [
                {
                    "cause": "Aclimatação juvenil pós-germinação",
                    "rationale": (
                        "Variação natural de pigmentação em estádio inicial "
                        "de desenvolvimento."
                    ),
                    "qualitative_confidence": "medium",
                }
            ],
            "water_stress_indicators": {
                "assessment": "mild_visual_variation_unconfirmed",
                "visual_note": "Verifique fisicamente o substrato antes de ajustar a rega.",
            },
            "recommendations": [
                "Acompanhe a evolução das folhas novas nos próximos 5 a 7 dias "
                "sob luz natural adequada."
            ],
            "environment": {
                "lighting_assessment": "Iluminação difusa aparente no canteiro",
                "drainage_assessment": "Não verificável apenas pela fotografia",
                "apparent_soil_characteristics": {
                    "surface_texture": "substrato escuro superficial aparente",
                    "compaction_signs": "não verificável com segurança",
                },
                "growth_space_note": "Espaçamento inicial moderado entre plântulas.",
                "cultivation_recommendations": [
                    "Confirmar drenagem livre no recipiente antes de ajustar a frequência de rega."
                ],
            },
            "limitations": (
                "Avaliação baseada exclusivamente nas fotografias; não mede pH, umidade real, "
                "salinidade ou teores de nutrientes do solo."
            ),
            "unverifiable_factors": [
                "pH do solo",
                "umidade real nas camadas profundas do substrato",
                "teor químico de nutrientes",
            ],
        }
    )


class _DummySession:
    def __init__(self) -> None:
        self.committed = False
        self.rolled_back = False

    def commit(self) -> None:
        self.committed = True

    def rollback(self) -> None:
        self.rolled_back = True


class _FakeImageKitClient:
    def __init__(self) -> None:
        self.store: dict[str, tuple[str, bytes]] = {}
        self.deleted_ids: list[str] = []
        self.helper = ImageKit(private_key=FAKE_IK_PRIVATE_KEY).helper
        self.assets = SimpleNamespace(list=lambda **kwargs: [])
        self.files = SimpleNamespace(
            upload=self._upload,
            delete=self._delete,
            get=self._get,
        )

    def _upload(self, **kwargs: Any) -> SimpleNamespace:
        file_arg = kwargs["file"]
        content = file_arg[1] if isinstance(file_arg, tuple) else file_arg
        file_path = f"{str(kwargs['folder']).rstrip('/')}/{kwargs['file_name']}"
        file_id = f"ik_e2e_{uuid.uuid4().hex[:12]}"
        self.store[file_id] = (file_path, content)
        return SimpleNamespace(
            file_id=file_id,
            file_path=file_path,
            is_private_file=kwargs.get("is_private_file", False),
        )

    def _delete(self, file_id: str, **kwargs: Any) -> None:
        self.deleted_ids.append(file_id)
        self.store.pop(file_id, None)

    def _get(self, file_id: str, **kwargs: Any) -> SimpleNamespace:
        file_path, content = self.store[file_id]
        return SimpleNamespace(file_id=file_id, file_path=file_path, size=len(content))

    def build_http(self) -> httpx.Client:
        def _handler(request: httpx.Request) -> httpx.Response:
            if "ik-s" not in request.url.params or "ik-t" not in request.url.params:
                return httpx.Response(401)
            path = request.url.path.removeprefix("/folhalab_e2e")
            for _, (stored_path, payload) in self.store.items():
                if stored_path == path:
                    return httpx.Response(200, content=payload)
            return httpx.Response(404)

        return httpx.Client(transport=httpx.MockTransport(_handler))


def _e2e_settings() -> Settings:
    return Settings(
        _env_file=None,
        cors_origins=VERCEL_ORIGIN,
        auth_cookie_samesite="none",
        auth_cookie_secure=True,
        storage_backend="imagekit",
        imagekit_private_key=FAKE_IK_PRIVATE_KEY,
        imagekit_public_key="public_e2e_test_key",
        imagekit_url_endpoint="https://ik.imagekit.io/folhalab_e2e",
        ai_fallback_enabled=True,
        ai_max_retries=1,
    )


def test_unhandled_server_exception_preserves_cors_and_request_id() -> None:
    app = create_app(_e2e_settings())

    @app.post("/api/v1/_regression_unhandled_boom")
    def _boom() -> dict:
        raise RuntimeError("sensitive internal error should never leak")

    client = TestClient(app, raise_server_exceptions=False)
    response = client.post(
        "/api/v1/_regression_unhandled_boom",
        headers={
            "Origin": VERCEL_ORIGIN,
            "X-Requested-With": "XMLHttpRequest",
            "Accept": "application/json",
        },
    )

    assert response.status_code == 500
    assert response.headers.get("access-control-allow-origin") == VERCEL_ORIGIN
    assert response.headers.get("access-control-allow-credentials") == "true"
    assert response.headers.get("x-request-id")
    payload = response.json()
    assert "detail" in payload
    assert "sensitive internal error" not in payload["detail"]

    # Malicious or malformed X-Request-ID must never be reflected into logs or headers
    injected = client.get(
        "/api/v1/health",
        headers={"X-Request-ID": "bad header; injected=1"},
    )
    assert injected.status_code == 200
    safe_id = injected.headers.get("x-request-id", "")
    assert len(safe_id) == 32
    assert safe_id.isalnum()
    assert "injected" not in safe_id


def test_full_e2e_dual_upload_reconciliation_rag_grok_fallback_and_idempotency(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = _e2e_settings()
    app = create_app(settings)
    now = datetime.now(UTC)
    owner_id = uuid.uuid4()
    other_user_id = uuid.uuid4()
    analysis_id = uuid.uuid4()
    species_id = uuid.uuid4()

    owner = UserRecord(
        id=owner_id,
        name="Renan Botânico",
        email="renan@example.com",
        password_hash="argon2",
        is_active=True,
        created_at=now,
        updated_at=now,
    )
    other_user = UserRecord(
        id=other_user_id,
        name="Outro Usuário",
        email="outro@example.com",
        password_hash="argon2",
        is_active=True,
        created_at=now,
        updated_at=now,
    )

    fake_ik = _FakeImageKitClient()
    storage = ImageKitStorage(settings, client=fake_ik, http_client=fake_ik.build_http())
    dummy_db = _DummySession()
    persisted: dict[str, Any] = {"images": [], "logs": [], "idem": {}}

    monkeypatch.setattr(
        analysis_repository,
        "get_analysis_id_by_idempotency_key",
        lambda db, *, user_id, idempotency_key: persisted["idem"].get((user_id, idempotency_key)),
    )

    def _create_analysis(
        db,
        *,
        user_id,
        status="pending",
        user_declared_common_name=None,
        user_declared_scientific_name=None,
        user_declared_cultivar=None,
        idempotency_key=None,
    ):
        if idempotency_key:
            persisted["idem"][(user_id, idempotency_key)] = analysis_id
        persisted["user_declared"] = {
            "common_name": user_declared_common_name,
            "scientific_name": user_declared_scientific_name,
            "cultivar": user_declared_cultivar,
        }
        return AnalysisSummaryRecord(
            id=analysis_id,
            user_id=user_id,
            status=status,
            botanical_species_id=None,
            scientific_name=None,
            common_name=None,
            family=None,
            genus=None,
            confidence_score=None,
            primary_image_id=None,
            created_at=now,
            updated_at=now,
            user_declared_common_name=user_declared_common_name,
            user_declared_scientific_name=user_declared_scientific_name,
            user_declared_cultivar=user_declared_cultivar,
        )

    monkeypatch.setattr(analysis_repository, "create_analysis", _create_analysis)

    def _insert_image(db, **kwargs: Any) -> PlantImageRecord:
        rec = PlantImageRecord(
            id=kwargs["image_id"],
            analysis_id=kwargs["analysis_id"],
            image_type=kwargs["image_type"],
            capture_role=kwargs.get("capture_role", "legacy"),
            storage_path=kwargs["storage_path"],
            mime_type=kwargs["mime_type"],
            file_size=kwargs["file_size"],
            quality_metrics=kwargs.get("quality_metrics"),
            created_at=now,
        )
        persisted["images"].append(rec)
        return rec

    monkeypatch.setattr(botanical_repository, "insert_plant_image", _insert_image)
    monkeypatch.setattr(
        botanical_repository,
        "insert_ai_provider_log",
        lambda db, **kwargs: persisted["logs"].append(kwargs) or uuid.uuid4(),
    )
    monkeypatch.setattr(
        botanical_repository,
        "upsert_health_diagnostic",
        lambda db, **kwargs: persisted.update({"health": kwargs}) or uuid.uuid4(),
    )
    monkeypatch.setattr(
        botanical_repository,
        "upsert_environmental_assessment",
        lambda db, **kwargs: persisted.update({"env": kwargs}) or uuid.uuid4(),
    )
    monkeypatch.setattr(
        analysis_repository,
        "update_analysis_result",
        lambda db, **kwargs: persisted.update({"result": kwargs}),
    )

    reconciliation_report = TaxonomicReconciliationReport(
        status="inconclusive",
        confidence_tier="inconclusive",
        raw_provider_score=0.7358,
        top_margin=0.6981,
        divergence_detected=True,
        user_alignment="divergent",
        user_declared_resolved_scientific_name="Lactuca sativa",
        user_declared_resolved_family="Asteraceae",
        favorable_evidence=["Correspondência visual Pl@ntNet para Lepidium sativum."],
        contrary_evidence=[
            "Hipótese informada pelo usuário aponta família distinta (Asteraceae vs Brassicaceae)."
        ],
        limitations=["Plântulas jovens exigem fotos mais próximas de margens e nervuras."],
        requires_new_photos=True,
        summary_notice=(
            "Divergência taxonômica detectada entre a sugestão visual e a espécie informada. "
            "Nenhuma espécie foi confirmada definitivamente."
        ),
    )

    def _get_detail(db, *, analysis_id: uuid.UUID, user_id: uuid.UUID):
        if user_id != owner_id:
            return None
        imgs: list[PlantImageRecord] = persisted["images"]
        health = persisted["health"]
        env = persisted["env"]
        decl = persisted["user_declared"]
        return AnalysisDetailRecord(
            summary=AnalysisSummaryRecord(
                id=analysis_id,
                user_id=owner_id,
                status="inconclusive",
                botanical_species_id=species_id,
                scientific_name="Lactuca sativa",
                common_name="Alface americana",
                family="Asteraceae",
                genus="Lactuca",
                confidence_score=Decimal("0.7358"),
                primary_image_id=imgs[0].id,
                created_at=now,
                updated_at=now,
                user_declared_common_name=decl["common_name"],
                user_declared_scientific_name=decl["scientific_name"],
                user_declared_cultivar=decl["cultivar"],
                taxonomic_divergence_detected=True,
                image_count=len(imgs),
            ),
            gbif_taxon_key=3140497,
            taxonomic_rank="species",
            images=[
                {
                    "id": img.id,
                    "image_type": img.image_type,
                    "capture_role": img.capture_role,
                    "mime_type": img.mime_type,
                    "file_size": img.file_size,
                    "quality_metrics": img.quality_metrics,
                    "created_at": img.created_at,
                }
                for img in imgs
            ],
            alternatives=[],
            identification_provider="consolidated",
            health_diagnostic={
                "general_health": health["general_health"],
                "visible_symptoms": health["visible_symptoms"],
                "possible_diseases": health["possible_diseases"],
                "water_stress_indicators": health["water_stress_indicators"],
                "recommendations": health["recommendations"],
                "confidence_level": health["confidence_level"],
                "morphological_profile": health.get("morphological_profile"),
                "nutritional_hypotheses": health.get("nutritional_hypotheses", []),
                "alternative_hypotheses": health.get("alternative_hypotheses", []),
                "created_at": now,
            },
            environmental_assessment={
                "apparent_soil_characteristics": env["apparent_soil_characteristics"],
                "lighting_assessment": env["lighting_assessment"],
                "drainage_assessment": env["drainage_assessment"],
                "cultivation_recommendations": env["cultivation_recommendations"],
                "limitations": env["limitations"],
                "created_at": now,
            },
            diagnosis_provider="grok",
            diagnosis_model="grok-4.7",
            diagnosis_used_fallback=True,
            reconciliation_report=reconciliation_report.to_dict(),
            scientific_references=health.get("scientific_references", []),
        )

    monkeypatch.setattr(analysis_repository, "get_analysis_detail_for_user", _get_detail)
    monkeypatch.setattr(
        botanical_repository,
        "get_image_for_user",
        lambda db, *, analysis_id, image_id, user_id: next(
            (img for img in persisted["images"] if user_id == owner_id and img.id == image_id),
            None,
        ),
    )

    class _FakeBotanicalService:
        def run_identification(self, db, **kwargs: Any) -> ConsolidatedIdentification:
            assert kwargs.get("overview_image_bytes") is not None
            assert kwargs.get("user_hypothesis") is not None
            return ConsolidatedIdentification(
                is_conclusive=False,
                status="inconclusive",
                botanical_species_id=species_id,
                scientific_name="Lactuca sativa",
                common_name="Alface americana",
                family="Asteraceae",
                genus="Lactuca",
                taxonomic_rank="species",
                gbif_taxon_key=3140497,
                confidence_score=Decimal("0.7358"),
                alternatives=[],
                notice=reconciliation_report.summary_notice,
                reconciliation=reconciliation_report,
                divergence_detected=True,
            )

    class _GeminiTimeoutProvider:
        provider_name = "gemini"
        model_name = "gemini-3.8-flash"
        is_configured = True

        def analyze(self, request: AIAnalysisRequest):
            assert request.overview_image_bytes is not None
            raise AIProviderError(
                "Timeout Gemini",
                provider="gemini",
                model="gemini-3.8-flash",
                error_category="timeout",
                status_for_log="timeout",
                retryable=True,
                fallback_eligible=True,
                latency_ms=1000,
            )

    class _GrokSuccessProvider:
        provider_name = "grok"
        model_name = "grok-4.7"
        is_configured = True

        def analyze(self, request: AIAnalysisRequest):
            assert request.overview_image_bytes is not None
            assert request.scientific_knowledge_context
            return _sample_ai_response(), AIUsageMetadata(
                provider="grok",
                model="grok-4.7",
                latency_ms=420,
            )

    orchestrator = AIOrchestrator(
        settings,
        primary_provider=_GeminiTimeoutProvider(),  # type: ignore[arg-type]
        fallback_provider=_GrokSuccessProvider(),  # type: ignore[arg-type]
        sleep_fn=lambda _: None,
    )
    offline_knowledge = BotanicalKnowledgeService(settings, enable_live_external=False)

    active_user = {"user": owner}
    app.dependency_overrides[get_current_user] = lambda: active_user["user"]
    app.dependency_overrides[get_db_session] = lambda: dummy_db
    app.dependency_overrides[get_storage] = lambda: storage
    app.dependency_overrides[get_botanical_service] = lambda: _FakeBotanicalService()
    app.dependency_overrides[get_knowledge_service] = lambda: offline_knowledge
    app.dependency_overrides[get_ai_orchestrator] = lambda: orchestrator

    client = TestClient(app)
    client.cookies.set(ACCESS_COOKIE_NAME, "cookie-session-active")

    # 1. Preflight OPTIONS must allow Vercel origin + X-Requested-With + Idempotency-Key
    opt = client.options(
        "/api/v1/analyses/upload",
        headers={
            "Origin": VERCEL_ORIGIN,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "x-requested-with, idempotency-key",
        },
    )
    assert opt.status_code == 200
    assert opt.headers.get("access-control-allow-origin") == VERCEL_ORIGIN
    assert opt.headers.get("access-control-allow-credentials") == "true"

    csrf_headers = {
        "Origin": VERCEL_ORIGIN,
        "Sec-Fetch-Site": "cross-site",
        "X-Requested-With": "XMLHttpRequest",
        "Accept": "application/json",
        "Idempotency-Key": "fl-e2e-idem-0001",
    }

    # 2. Single-photo legacy upload MUST be rejected with 422
    single_resp = client.post(
        "/api/v1/analyses/upload",
        headers=csrf_headers,
        files={"detail_image": ("detalhe.jpg", _make_textured_leaf_jpeg_with_exif(), "image/jpeg")},
    )
    assert single_resp.status_code == 422
    assert single_resp.headers.get("access-control-allow-origin") == VERCEL_ORIGIN

    # 3. Unusable dark/flat photo MUST be rejected with 422 BEFORE hitting ImageKit
    dark_resp = client.post(
        "/api/v1/analyses/upload",
        headers=csrf_headers,
        files={
            "detail_image": ("escuro.jpg", _make_dark_blurry_jpeg(), "image/jpeg"),
            "overview_image": ("geral.jpg", _make_textured_leaf_jpeg_with_exif(), "image/jpeg"),
        },
    )
    assert dark_resp.status_code == 422
    assert len(fake_ik.store) == 0

    # 4. Valid dual-photo multipart POST with optional user species hypothesis
    upload = client.post(
        "/api/v1/analyses/upload",
        headers=csrf_headers,
        files={
            "detail_image": (
                "detalhe.jpg",
                _make_textured_leaf_jpeg_with_exif(seed_offset=0),
                "image/jpeg",
            ),
            "overview_image": (
                "geral.jpg",
                _make_textured_leaf_jpeg_with_exif(seed_offset=18),
                "image/jpeg",
            ),
        },
        data={
            "user_declared_common_name": "Alface americana",
            "user_declared_scientific_name": "Lactuca sativa",
        },
    )
    assert upload.status_code == 201
    assert upload.headers.get("access-control-allow-origin") == VERCEL_ORIGIN
    assert upload.headers.get("x-request-id")
    assert dummy_db.committed is True

    body = upload.json()
    assert body["taxonomic_divergence_detected"] is True
    assert body["reconciliation"]["divergence_detected"] is True
    assert body["user_declared_plant"]["common_name"] == "Alface americana"
    assert body["diagnosis_provider"] == "grok"
    assert body["diagnosis_used_fallback"] is True
    assert len(body["images"]) == 2
    assert {img["capture_role"] for img in body["images"]} == {"detail", "overview"}
    assert body["health_diagnostic"]["morphological_profile"]["leaf_shape"]
    # Scientific guard: when identification is inconclusive/divergent, species-specific
    # nutritional hypotheses MUST be suppressed even if the model returned one.
    assert body["health_diagnostic"]["nutritional_hypotheses"] == []
    assert len(body["scientific_references"]) >= 1

    # Verify ImageKit stored BOTH files privately with EXIF stripped
    assert len(fake_ik.store) == 2
    for stored_path, stored_bytes in fake_ik.store.values():
        assert stored_path.startswith(f"/folhalab/analyses/{owner_id}/{analysis_id}/")
        with Image.open(BytesIO(stored_bytes)) as normalized:
            assert len(normalized.getexif()) == 0

    # 5. Retrying with the same Idempotency-Key returns the existing analysis without re-uploading
    retry = client.post(
        "/api/v1/analyses/upload",
        headers=csrf_headers,
        files={
            "detail_image": ("detalhe.jpg", _make_textured_leaf_jpeg_with_exif(), "image/jpeg"),
            "overview_image": ("geral.jpg", _make_textured_leaf_jpeg_with_exif(), "image/jpeg"),
        },
    )
    assert retry.status_code == 201
    assert retry.json()["id"] == body["id"]
    assert len(fake_ik.store) == 2

    # 6. Owner retrieves BOTH images via authenticated endpoint; other user gets 404
    for img_item in body["images"]:
        img_ok = client.get(img_item["image_url"], headers={"Origin": VERCEL_ORIGIN})
        assert img_ok.status_code == 200
        assert img_ok.headers["cache-control"] == "private, max-age=300"

    active_user["user"] = other_user
    for img_item in body["images"]:
        img_forbidden = client.get(img_item["image_url"], headers={"Origin": VERCEL_ORIGIN})
        assert img_forbidden.status_code == 404


def test_storage_failure_returns_502_and_post_upload_failure_deletes_both_orphans_with_cors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = _e2e_settings()
    app = create_app(settings)
    now = datetime.now(UTC)
    owner_id = uuid.uuid4()
    analysis_id = uuid.uuid4()

    owner = UserRecord(
        id=owner_id,
        name="Renan",
        email="renan@example.com",
        password_hash="argon2",
        is_active=True,
        created_at=now,
        updated_at=now,
    )
    dummy_db = _DummySession()

    monkeypatch.setattr(
        analysis_repository,
        "create_analysis",
        lambda db, *, user_id, status="pending", **kwargs: AnalysisSummaryRecord(
            id=analysis_id,
            user_id=user_id,
            status=status,
            botanical_species_id=None,
            scientific_name=None,
            common_name=None,
            family=None,
            genus=None,
            confidence_score=None,
            primary_image_id=None,
            created_at=now,
            updated_at=now,
        ),
    )

    class _FailingStorage:
        def save(self, content: bytes, *, storage_path: str, mime_type: str):
            raise StorageError("ImageKit unreachable")

    app.dependency_overrides[get_current_user] = lambda: owner
    app.dependency_overrides[get_db_session] = lambda: dummy_db
    app.dependency_overrides[get_storage] = lambda: _FailingStorage()
    app.dependency_overrides[get_knowledge_service] = lambda: BotanicalKnowledgeService(
        settings, enable_live_external=False
    )

    client = TestClient(app)
    client.cookies.set(ACCESS_COOKIE_NAME, "cookie-session-active")
    headers = {
        "Origin": VERCEL_ORIGIN,
        "Sec-Fetch-Site": "cross-site",
        "X-Requested-With": "XMLHttpRequest",
    }

    # Corrupted file rejected BEFORE calling storage
    bad_img = client.post(
        "/api/v1/analyses/upload",
        headers=headers,
        files={
            "detail_image": ("broken.jpg", b"\xff\xd8\xff\xe0corrupted", "image/jpeg"),
            "overview_image": ("geral.jpg", _make_textured_leaf_jpeg_with_exif(), "image/jpeg"),
        },
    )
    assert bad_img.status_code == 422
    assert bad_img.headers.get("access-control-allow-origin") == VERCEL_ORIGIN

    # Storage failure returns 502 WITH CORS headers and DB rollback
    resp_502 = client.post(
        "/api/v1/analyses/upload",
        headers=headers,
        files={
            "detail_image": ("detalhe.jpg", _make_textured_leaf_jpeg_with_exif(), "image/jpeg"),
            "overview_image": ("geral.jpg", _make_textured_leaf_jpeg_with_exif(), "image/jpeg"),
        },
    )
    assert resp_502.status_code == 502
    assert resp_502.headers.get("access-control-allow-origin") == VERCEL_ORIGIN
    assert dummy_db.rolled_back is True

    # Post-upload DB error rolls back, deletes BOTH orphaned ImageKit files, and returns 500 JSON
    fake_ik = _FakeImageKitClient()
    ik_storage = ImageKitStorage(settings, client=fake_ik, http_client=fake_ik.build_http())
    dummy_db_2 = _DummySession()
    app.dependency_overrides[get_db_session] = lambda: dummy_db_2
    app.dependency_overrides[get_storage] = lambda: ik_storage

    def _boom_insert(db, **kwargs: Any):
        raise RuntimeError("simulated DB constraint/connection drop")

    monkeypatch.setattr(botanical_repository, "insert_plant_image", _boom_insert)

    resp_500 = client.post(
        "/api/v1/analyses/upload",
        headers=headers,
        files={
            "detail_image": ("detalhe.jpg", _make_textured_leaf_jpeg_with_exif(), "image/jpeg"),
            "overview_image": ("geral.jpg", _make_textured_leaf_jpeg_with_exif(), "image/jpeg"),
        },
    )
    assert resp_500.status_code == 500
    assert resp_500.headers.get("access-control-allow-origin") == VERCEL_ORIGIN
    assert resp_500.headers.get("x-request-id")
    assert dummy_db_2.rolled_back is True
    assert len(fake_ik.deleted_ids) == 2
    assert len(fake_ik.store) == 0


def test_deprecated_legacy_single_photo_transition_preserves_rigor_and_headers(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Progressive deploy transition: legacy `file` works safely with Deprecation headers."""
    settings = _e2e_settings()
    app = create_app(settings)
    now = datetime.now(UTC)
    owner_id = uuid.uuid4()
    analysis_id = uuid.uuid4()

    owner = UserRecord(
        id=owner_id,
        name="Renan",
        email="renan@example.com",
        password_hash="argon2",
        is_active=True,
        created_at=now,
        updated_at=now,
    )
    fake_ik = _FakeImageKitClient()
    storage = ImageKitStorage(settings, client=fake_ik, http_client=fake_ik.build_http())
    dummy_db = _DummySession()
    persisted: dict[str, Any] = {"images": []}

    monkeypatch.setattr(
        analysis_repository,
        "create_analysis",
        lambda db, *, user_id, status="pending", **kwargs: AnalysisSummaryRecord(
            id=analysis_id,
            user_id=user_id,
            status=status,
            botanical_species_id=None,
            scientific_name=None,
            common_name=None,
            family=None,
            genus=None,
            confidence_score=None,
            primary_image_id=None,
            created_at=now,
            updated_at=now,
        ),
    )

    def _insert_img(db, **kwargs: Any) -> PlantImageRecord:
        rec = PlantImageRecord(
            id=kwargs["image_id"],
            analysis_id=kwargs["analysis_id"],
            image_type=kwargs["image_type"],
            capture_role=kwargs.get("capture_role", "legacy"),
            storage_path=kwargs["storage_path"],
            mime_type=kwargs["mime_type"],
            file_size=kwargs["file_size"],
            quality_metrics=kwargs.get("quality_metrics"),
            created_at=now,
        )
        persisted["images"].append(rec)
        return rec

    monkeypatch.setattr(botanical_repository, "insert_plant_image", _insert_img)
    monkeypatch.setattr(
        botanical_repository,
        "insert_ai_provider_log",
        lambda db, **kw: uuid.uuid4(),
    )
    monkeypatch.setattr(
        botanical_repository,
        "upsert_health_diagnostic",
        lambda db, **kw: persisted.update({"health": kw}) or uuid.uuid4(),
    )
    monkeypatch.setattr(
        botanical_repository,
        "upsert_environmental_assessment",
        lambda db, **kw: persisted.update({"env": kw}) or uuid.uuid4(),
    )
    monkeypatch.setattr(analysis_repository, "update_analysis_result", lambda db, **kw: None)

    def _get_detail(db, *, analysis_id: uuid.UUID, user_id: uuid.UUID):
        img = persisted["images"][0]
        return AnalysisDetailRecord(
            summary=AnalysisSummaryRecord(
                id=analysis_id,
                user_id=owner_id,
                status="completed",
                botanical_species_id=None,
                scientific_name="Monstera deliciosa",
                common_name="Costela-de-adão",
                family="Araceae",
                genus="Monstera",
                confidence_score=Decimal("0.8200"),
                primary_image_id=img.id,
                created_at=now,
                updated_at=now,
                image_count=1,
            ),
            gbif_taxon_key=2868241,
            taxonomic_rank="species",
            images=[
                {
                    "id": img.id,
                    "image_type": img.image_type,
                    "capture_role": img.capture_role,
                    "mime_type": img.mime_type,
                    "file_size": img.file_size,
                    "quality_metrics": img.quality_metrics,
                    "created_at": img.created_at,
                }
            ],
            alternatives=[],
            identification_provider="consolidated",
            health_diagnostic={**persisted["health"], "created_at": now},
            environmental_assessment={**persisted["env"], "created_at": now},
            diagnosis_provider="grok",
            diagnosis_model="grok-4.7",
            diagnosis_used_fallback=False,
        )

    monkeypatch.setattr(analysis_repository, "get_analysis_detail_for_user", _get_detail)

    class _SingleCheckBotanical:
        def run_identification(self, db, **kwargs: Any) -> ConsolidatedIdentification:
            # Must receive single photo (overview_image_bytes=None) so dual_photo_provided=False
            assert kwargs.get("overview_image_bytes") is None
            return ConsolidatedIdentification(
                is_conclusive=True,
                status="completed",
                botanical_species_id=None,
                scientific_name="Monstera deliciosa",
                common_name="Costela-de-adão",
                family="Araceae",
                genus="Monstera",
                taxonomic_rank="species",
                gbif_taxon_key=2868241,
                confidence_score=Decimal("0.8200"),
                alternatives=[],
                notice="Identificação moderada em foto única.",
                reconciliation=TaxonomicReconciliationReport(
                    status="completed",
                    confidence_tier="moderate",
                    raw_provider_score=0.82,
                    top_margin=0.60,
                    divergence_detected=False,
                    user_alignment="not_provided",
                    user_declared_resolved_scientific_name=None,
                    user_declared_resolved_family=None,
                    favorable_evidence=["Correspondência moderada."],
                    contrary_evidence=[],
                    limitations=["Apenas uma fotografia disponível."],
                    requires_new_photos=False,
                    summary_notice="Identificação moderada em foto única.",
                ),
            )

    class _SingleOkProvider:
        provider_name = "gemini"
        model_name = "gemini-3.8-flash"
        is_configured = True

        def analyze(self, request: AIAnalysisRequest):
            assert request.overview_image_bytes is None
            return _sample_ai_response(), AIUsageMetadata(
                provider="gemini",
                model="gemini-3.8-flash",
                latency_ms=120,
            )

    app.dependency_overrides[get_current_user] = lambda: owner
    app.dependency_overrides[get_db_session] = lambda: dummy_db
    app.dependency_overrides[get_storage] = lambda: storage
    app.dependency_overrides[get_botanical_service] = lambda: _SingleCheckBotanical()
    app.dependency_overrides[get_knowledge_service] = lambda: BotanicalKnowledgeService(
        settings, enable_live_external=False
    )
    app.dependency_overrides[get_ai_orchestrator] = lambda: AIOrchestrator(
        settings,
        primary_provider=_SingleOkProvider(),  # type: ignore[arg-type]
        fallback_provider=None,
    )

    client = TestClient(app)
    client.cookies.set(ACCESS_COOKIE_NAME, "cookie-session-active")
    headers = {
        "Origin": VERCEL_ORIGIN,
        "Sec-Fetch-Site": "cross-site",
        "X-Requested-With": "XMLHttpRequest",
    }

    # Unusable dark legacy photo is STILL blocked with 422 before touching storage
    bad_legacy = client.post(
        "/api/v1/analyses/upload",
        headers=headers,
        files={"file": ("escuro.jpg", _make_dark_blurry_jpeg(), "image/jpeg")},
        data={"image_type": "leaf"},
    )
    assert bad_legacy.status_code == 422
    assert len(fake_ik.store) == 0

    # Valid legacy Phase 6 upload succeeds with Deprecation header & transition notice
    ok_legacy = client.post(
        "/api/v1/analyses/upload",
        headers=headers,
        files={"file": ("folha.jpg", _make_textured_leaf_jpeg_with_exif(), "image/jpeg")},
        data={"image_type": "leaf"},
    )
    assert ok_legacy.status_code == 201
    assert ok_legacy.headers.get("deprecation") == "true"
    assert ok_legacy.headers.get("x-folhalab-upload-contract") == "legacy-single-photo-deprecated"
    payload = ok_legacy.json()
    assert len(payload["images"]) == 1
    assert payload["images"][0]["capture_role"] == "legacy"
    notice_lower = (payload["identification_notice"] or "").lower()
    assert "modo transitório de fotografia única" in notice_lower
