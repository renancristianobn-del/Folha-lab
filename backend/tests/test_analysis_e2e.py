"""End-to-end and regression tests for the FolhaLab photographic analysis pipeline.

Covers:
- Unhandled server exceptions preserving CORS headers (`Access-Control-Allow-Origin`) and
  `X-Request-ID` so cross-origin browsers never misclassify 500s as connection failures.
- Full E2E upload flow with cookie auth + cross-site CSRF headers + Pillow EXIF stripping +
  ImageKit private upload + Pl@ntNet/GBIF + Gemini (and Grok fallback) + authenticated image read.
- StorageError -> 502 with CORS headers and rollback.
- Post-upload persistence failure -> DB rollback + orphaned ImageKit delete + 500 JSON with CORS.
- Corrupted image -> 422 with CORS headers before touching external storage.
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
from PIL import Image

from app.api.dependencies import get_current_user
from app.api.v1.endpoints.analyses import (
    get_ai_orchestrator,
    get_botanical_service,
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
from app.services.image_processing.storage import StorageError
from app.services.imagekit_storage import ImageKitStorage

VERCEL_ORIGIN = "https://folha-lab.vercel.app"
FAKE_IK_PRIVATE_KEY = "private_e2e_test_key_never_logged_123456"


def _make_jpeg_with_exif() -> bytes:
    buf = BytesIO()
    img = Image.new("RGB", (220, 180), color=(42, 130, 74))
    exif = img.getexif()
    exif[0x010F] = "TestCamera"
    img.save(buf, format="JPEG", exif=exif.tobytes())
    return buf.getvalue()


def _sample_ai_response() -> AIResponseSchema:
    return AIResponseSchema.model_validate(
        {
            "is_inconclusive": False,
            "general_health": "mild_stress",
            "confidence_level": "medium",
            "visual_observations": ["Leve amarelamento nas bordas de duas folhas visiveis."],
            "hypotheses": [
                {
                    "category": "estresse_hidrico_ou_luminoso",
                    "label": "Possivel variacao de luminosidade ou umidade do substrato",
                    "certainty": "hipotese_visual_nao_confirmada",
                }
            ],
            "water_stress_indicators": {
                "assessment": "mild_visual_variation_unconfirmed",
                "visual_note": "Verifique fisicamente o substrato antes de ajustar a rega.",
            },
            "recommendations": ["Mantenha luz indireta difusa e inspecione o substrato ao toque."],
            "environment": {
                "lighting_assessment": "Iluminacao indireta aparente",
                "drainage_assessment": "Nao verificavel apenas por foto",
                "apparent_soil_characteristics": {"surface_texture": "substrato escuro aparente"},
                "growth_space_note": "Vaso de porte medio.",
                "cultivation_recommendations": ["Confirmar drenagem livre no fundo do vaso."],
            },
            "limitations": (
                "Avaliacao baseada exclusivamente na fotografia; nao mede pH, umidade real "
                "ou composicao quimica do solo."
            ),
            "unverifiable_factors": ["pH do solo", "umidade real interna"],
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


def test_full_e2e_upload_imagekit_botanical_grok_fallback_and_authenticated_read(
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
        name="Renan Botanico",
        email="renan@example.com",
        password_hash="argon2",
        is_active=True,
        created_at=now,
        updated_at=now,
    )
    other_user = UserRecord(
        id=other_user_id,
        name="Outro Usuario",
        email="outro@example.com",
        password_hash="argon2",
        is_active=True,
        created_at=now,
        updated_at=now,
    )

    fake_ik = _FakeImageKitClient()
    storage = ImageKitStorage(settings, client=fake_ik, http_client=fake_ik.build_http())
    dummy_db = _DummySession()
    persisted: dict[str, Any] = {"logs": []}

    monkeypatch.setattr(
        analysis_repository,
        "create_analysis",
        lambda db, *, user_id, status="pending": AnalysisSummaryRecord(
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

    def _insert_image(db, **kwargs: Any) -> PlantImageRecord:
        rec = PlantImageRecord(
            id=kwargs["image_id"],
            analysis_id=kwargs["analysis_id"],
            image_type=kwargs["image_type"],
            storage_path=kwargs["storage_path"],
            mime_type=kwargs["mime_type"],
            file_size=kwargs["file_size"],
            created_at=now,
        )
        persisted["image"] = rec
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

    def _get_detail(db, *, analysis_id: uuid.UUID, user_id: uuid.UUID):
        if user_id != owner_id:
            return None
        img: PlantImageRecord = persisted["image"]
        health = persisted["health"]
        env = persisted["env"]
        return AnalysisDetailRecord(
            summary=AnalysisSummaryRecord(
                id=analysis_id,
                user_id=owner_id,
                status="completed",
                botanical_species_id=species_id,
                scientific_name="Monstera deliciosa",
                common_name="Costela-de-adao",
                family="Araceae",
                genus="Monstera",
                confidence_score=Decimal("0.9100"),
                primary_image_id=img.id,
                created_at=now,
                updated_at=now,
            ),
            gbif_taxon_key=2868241,
            taxonomic_rank="species",
            images=[
                {
                    "id": img.id,
                    "image_type": img.image_type,
                    "mime_type": img.mime_type,
                    "file_size": img.file_size,
                    "created_at": img.created_at,
                }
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
        )

    monkeypatch.setattr(analysis_repository, "get_analysis_detail_for_user", _get_detail)
    monkeypatch.setattr(
        botanical_repository,
        "get_image_for_user",
        lambda db, *, analysis_id, image_id, user_id: (
            persisted["image"]
            if user_id == owner_id and persisted["image"].id == image_id
            else None
        ),
    )

    class _FakeBotanicalService:
        def run_identification(self, db, **kwargs: Any) -> ConsolidatedIdentification:
            return ConsolidatedIdentification(
                is_conclusive=True,
                status="completed",
                botanical_species_id=species_id,
                scientific_name="Monstera deliciosa",
                common_name="Costela-de-adao",
                family="Araceae",
                genus="Monstera",
                taxonomic_rank="species",
                gbif_taxon_key=2868241,
                confidence_score=Decimal("0.9100"),
                alternatives=[],
                notice="Identificacao provavel consolidada via Pl@ntNet e GBIF.",
            )

    class _GeminiTimeoutProvider:
        provider_name = "gemini"
        model_name = "gemini-3.8-flash"
        is_configured = True

        def analyze(self, request: AIAnalysisRequest):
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

    active_user = {"user": owner}
    app.dependency_overrides[get_current_user] = lambda: active_user["user"]
    app.dependency_overrides[get_db_session] = lambda: dummy_db
    app.dependency_overrides[get_storage] = lambda: storage
    app.dependency_overrides[get_botanical_service] = lambda: _FakeBotanicalService()
    app.dependency_overrides[get_ai_orchestrator] = lambda: orchestrator

    client = TestClient(app)
    client.cookies.set(ACCESS_COOKIE_NAME, "cookie-session-active")

    # 1. Preflight OPTIONS must pass for Vercel origin
    opt = client.options(
        "/api/v1/analyses/upload",
        headers={
            "Origin": VERCEL_ORIGIN,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "x-requested-with",
        },
    )
    assert opt.status_code == 200
    assert opt.headers.get("access-control-allow-origin") == VERCEL_ORIGIN
    assert opt.headers.get("access-control-allow-credentials") == "true"

    # 2. Multipart POST with cross-site CSRF headers & EXIF JPEG
    upload = client.post(
        "/api/v1/analyses/upload",
        headers={
            "Origin": VERCEL_ORIGIN,
            "Sec-Fetch-Site": "cross-site",
            "X-Requested-With": "XMLHttpRequest",
            "Accept": "application/json",
        },
        files={"file": ("monstera.jpg", _make_jpeg_with_exif(), "image/jpeg")},
        data={"image_type": "leaf"},
    )
    assert upload.status_code == 201
    assert upload.headers.get("access-control-allow-origin") == VERCEL_ORIGIN
    assert upload.headers.get("x-request-id")
    assert dummy_db.committed is True

    body = upload.json()
    assert body["scientific_name"] == "Monstera deliciosa"
    assert body["diagnosis_provider"] == "grok"
    assert body["diagnosis_used_fallback"] is True
    assert len(body["images"]) == 1

    # Verify ImageKit stored the file privately with EXIF stripped
    assert len(fake_ik.store) == 1
    stored_path, stored_bytes = next(iter(fake_ik.store.values()))
    assert stored_path.startswith(f"/folhalab/analyses/{owner_id}/{analysis_id}/")
    with Image.open(BytesIO(stored_bytes)) as normalized:
        assert len(normalized.getexif()) == 0

    # 3. Owner retrieves image via authenticated endpoint
    image_url = body["images"][0]["image_url"]
    img_ok = client.get(image_url, headers={"Origin": VERCEL_ORIGIN})
    assert img_ok.status_code == 200
    assert img_ok.content == stored_bytes
    assert img_ok.headers["cache-control"] == "private, max-age=300"

    # 4. Another user is blocked (404)
    active_user["user"] = other_user
    img_forbidden = client.get(image_url, headers={"Origin": VERCEL_ORIGIN})
    assert img_forbidden.status_code == 404


def test_storage_failure_returns_502_and_post_upload_failure_deletes_orphan_with_cors(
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
        lambda db, *, user_id, status="pending": AnalysisSummaryRecord(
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
        files={"file": ("broken.jpg", b"\xff\xd8\xff\xe0corrupted", "image/jpeg")},
        data={"image_type": "leaf"},
    )
    assert bad_img.status_code == 422
    assert bad_img.headers.get("access-control-allow-origin") == VERCEL_ORIGIN

    # Storage failure returns 502 WITH CORS headers and DB rollback
    resp_502 = client.post(
        "/api/v1/analyses/upload",
        headers=headers,
        files={"file": ("leaf.jpg", _make_jpeg_with_exif(), "image/jpeg")},
        data={"image_type": "leaf"},
    )
    assert resp_502.status_code == 502
    assert resp_502.headers.get("access-control-allow-origin") == VERCEL_ORIGIN
    assert dummy_db.rolled_back is True

    # Post-upload DB error rolls back, deletes orphaned ImageKit file, and returns 500 JSON + CORS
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
        files={"file": ("leaf.jpg", _make_jpeg_with_exif(), "image/jpeg")},
        data={"image_type": "leaf"},
    )
    assert resp_500.status_code == 500
    assert resp_500.headers.get("access-control-allow-origin") == VERCEL_ORIGIN
    assert resp_500.headers.get("x-request-id")
    assert dummy_db_2.rolled_back is True
    assert len(fake_ik.deleted_ids) == 1
    assert len(fake_ik.store) == 0
