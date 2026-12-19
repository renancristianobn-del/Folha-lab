"""Non-destructive PostgreSQL/Neon integration tests using transactional SAVEPOINT rollback.

All database writes performed during these tests execute inside an outer transaction
that is rolled back unconditionally on teardown, leaving zero test rows behind in Neon.
Automatically skipped when no live PostgreSQL connection is reachable (e.g., offline CI).
"""

import uuid
from decimal import Decimal
from io import BytesIO
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.v1.endpoints.analyses import (
    get_ai_orchestrator,
    get_botanical_service,
    get_knowledge_service,
    get_storage,
)
from app.api.v1.endpoints.auth import get_login_rate_limiter
from app.core.config import Settings, get_settings
from app.core.database import build_engine, check_database_health, get_db_session
from app.core.rate_limit import LoginRateLimiter
from app.core.security import ACCESS_COOKIE_NAME, REFRESH_COOKIE_NAME
from app.integrations.gbif.client import TaxonomicEnrichmentResult
from app.integrations.plantnet.client import BotanicalCandidate, IdentificationProviderResult
from app.main import create_app
from app.services.ai.errors import AIProviderError
from app.services.ai.orchestrator import AIOrchestrator
from app.services.ai.schemas import AIResponseSchema, AIUsageMetadata
from app.services.botanical.identification_service import BotanicalIdentificationService
from app.services.image_processing.storage import LocalFileStorage
from app.services.knowledge.knowledge_service import BotanicalKnowledgeService

CSRF_HEADERS = {
    "Origin": "http://localhost:3000",
    "X-Requested-With": "XMLHttpRequest",
}


def _live_settings() -> Settings:
    return get_settings()


def _require_live_postgres() -> Settings:
    settings = _live_settings()
    health = check_database_health(settings)
    if not health.connected:
        pytest.skip(
            f"PostgreSQL ({settings.database_target}) indisponivel para teste de integracao."
        )
    return settings


@pytest.fixture
def db_session():
    """Provide a PostgreSQL session wrapped in a rolled-back outer transaction."""
    settings = _require_live_postgres()
    engine = build_engine(settings)
    connection = engine.connect()
    outer_tx = connection.begin()
    session = Session(bind=connection, join_transaction_mode="create_savepoint")
    try:
        yield session
    finally:
        session.close()
        outer_tx.rollback()
        connection.close()
        engine.dispose()


@pytest.fixture
def auth_client(db_session: Session):
    """FastAPI TestClient wired to the rolled-back PostgreSQL session and isolated rate limiter."""
    settings = _live_settings()
    test_limiter = LoginRateLimiter()
    app = create_app(settings=settings)
    app.dependency_overrides[get_db_session] = lambda: db_session
    app.dependency_overrides[get_login_rate_limiter] = lambda: test_limiter

    with TestClient(app) as client:
        yield client


@pytest.mark.integration
def test_neon_postgresql_connection_and_schema() -> None:
    settings = _require_live_postgres()
    health = check_database_health(settings)
    assert health.connected is True
    assert health.database_name is not None
    assert health.postgres_version is not None
    assert "PostgreSQL" in health.postgres_version


@pytest.mark.integration
def test_schema_relationships_and_on_delete_behavior(db_session: Session) -> None:
    suffix = uuid.uuid4().hex[:8]
    user_id = db_session.execute(
        text(
            """
            INSERT INTO users (name, email, password_hash)
            VALUES (:name, :email, :password_hash)
            RETURNING id
            """
        ),
        {
            "name": "Pesquisadora FolhaLab",
            "email": f"rel-{suffix}@folhalab.test",
            "password_hash": "$argon2id$v=19$m=65536,t=3,p=4$test$hash",
        },
    ).scalar_one()

    species_id = db_session.execute(
        text(
            """
            INSERT INTO botanical_species (
                scientific_name, common_name, family, genus, taxonomic_rank, gbif_taxon_key
            )
            VALUES (:sci, :common, 'Araceae', 'Monstera', 'species', :gbif)
            RETURNING id
            """
        ),
        {
            "sci": f"Monstera testifolia {suffix}",
            "common": "Costela teste",
            "gbif": 900000000 + int(suffix[:4], 16),
        },
    ).scalar_one()

    analysis_id = db_session.execute(
        text(
            """
            INSERT INTO plant_analyses (user_id, status, botanical_species_id, confidence_score)
            VALUES (:uid, 'completed', :sid, :conf)
            RETURNING id
            """
        ),
        {"uid": user_id, "sid": species_id, "conf": Decimal("0.9125")},
    ).scalar_one()

    db_session.execute(
        text(
            """
            INSERT INTO plant_images (analysis_id, image_type, storage_path, mime_type, file_size)
            VALUES (:aid, 'leaf', 'uploads/test/leaf.webp', 'image/webp', 120400)
            """
        ),
        {"aid": analysis_id},
    )

    db_session.execute(
        text(
            """
            INSERT INTO plant_identifications (
                analysis_id, botanical_species_id, provider, confidence_score, alternatives
            )
            VALUES (
                :aid, :sid, 'plantnet', 0.9125,
                '[{"scientific_name": "Monstera deliciosa"}]'::jsonb
            )
            """
        ),
        {"aid": analysis_id, "sid": species_id},
    )

    db_session.execute(
        text(
            """
            INSERT INTO health_diagnostics (
                analysis_id, general_health, visible_symptoms, possible_diseases,
                water_stress_indicators, recommendations, confidence_level
            )
            VALUES (
                :aid, 'mild_stress', '["amarelamento leve"]'::jsonb, '[]'::jsonb,
                '{"underwatering_signal": false}'::jsonb,
                '["ajustar luminosidade"]'::jsonb, 'medium'
            )
            """
        ),
        {"aid": analysis_id},
    )

    db_session.execute(
        text(
            """
            INSERT INTO environmental_assessments (
                analysis_id, apparent_soil_characteristics, lighting_assessment,
                drainage_assessment, cultivation_recommendations, limitations
            )
            VALUES (
                :aid, '{"texture": "arenoso aparente"}'::jsonb, 'luz indireta moderada',
                'aparente boa drenagem', '["verificar umidade fisica do substrato"]'::jsonb,
                'Avaliacao puramente visual; nao mede pH nem umidade real do solo.'
            )
            """
        ),
        {"aid": analysis_id},
    )

    log_id = db_session.execute(
        text(
            """
            INSERT INTO ai_provider_logs (
                analysis_id, provider, model, operation, status, latency_ms
            )
            VALUES (:aid, 'gemini', 'gemini-2.5-flash', 'visual_diagnosis', 'success', 420)
            RETURNING id
            """
        ),
        {"aid": analysis_id},
    ).scalar_one()

    # Verify multi-table JOIN works across the full relational graph
    joined = (
        db_session.execute(
            text(
                """
                SELECT u.name, bs.scientific_name, hd.general_health, ea.lighting_assessment
                FROM plant_analyses AS pa
                INNER JOIN users AS u ON u.id = pa.user_id
                INNER JOIN botanical_species AS bs ON bs.id = pa.botanical_species_id
                INNER JOIN health_diagnostics AS hd ON hd.analysis_id = pa.id
                INNER JOIN environmental_assessments AS ea ON ea.analysis_id = pa.id
                WHERE pa.id = :aid
                """
            ),
            {"aid": analysis_id},
        )
        .mappings()
        .one()
    )
    assert joined["name"] == "Pesquisadora FolhaLab"
    assert joined["general_health"] == "mild_stress"

    # ON DELETE CASCADE removes child entities; ON DELETE SET NULL keeps ai_provider_logs
    db_session.execute(text("DELETE FROM plant_analyses WHERE id = :aid"), {"aid": analysis_id})
    img_count = db_session.execute(
        text("SELECT COUNT(*) FROM plant_images WHERE analysis_id = :aid"),
        {"aid": analysis_id},
    ).scalar_one()
    log_row = (
        db_session.execute(
            text("SELECT analysis_id FROM ai_provider_logs WHERE id = :lid"),
            {"lid": log_id},
        )
        .mappings()
        .one()
    )
    assert img_count == 0
    assert log_row["analysis_id"] is None


@pytest.mark.integration
def test_database_constraints_reject_invalid_data(db_session: Session) -> None:
    suffix = uuid.uuid4().hex[:8]
    uid = db_session.execute(
        text(
            """
            INSERT INTO users (name, email, password_hash)
            VALUES ('Constraint Test', :email, '$argon2id$v=19$m=65536,t=3,p=4$test$hash')
            RETURNING id
            """
        ),
        {"email": f"ck-{suffix}@folhalab.test"},
    ).scalar_one()

    # 1. Duplicate email rejected by uq_users_email
    with pytest.raises(IntegrityError), db_session.begin_nested():
        db_session.execute(
            text(
                """
                INSERT INTO users (name, email, password_hash)
                VALUES ('Duplicate', :email, '$argon2id$v=19$m=65536,t=3,p=4$test$hash')
                """
            ),
            {"email": f"ck-{suffix}@folhalab.test"},
        )

    # 2. Unnormalized uppercase email rejected by ck_users_email_normalized
    with pytest.raises(IntegrityError), db_session.begin_nested():
        db_session.execute(
            text(
                """
                INSERT INTO users (name, email, password_hash)
                VALUES ('Upper Case', :email, '$argon2id$v=19$m=65536,t=3,p=4$test$hash')
                """
            ),
            {"email": f"UPPER-{suffix}@FOLHALAB.TEST"},
        )

    # 3. Confidence score > 1 rejected by ck_plant_analyses_confidence_score_range
    with pytest.raises(IntegrityError), db_session.begin_nested():
        db_session.execute(
            text(
                """
                INSERT INTO plant_analyses (user_id, status, confidence_score)
                VALUES (:uid, 'completed', 1.5000)
                """
            ),
            {"uid": uid},
        )

    # 4. Disallowed MIME type rejected by ck_plant_images_mime_type_allowed
    aid = db_session.execute(
        text("INSERT INTO plant_analyses (user_id, status) VALUES (:uid, 'pending') RETURNING id"),
        {"uid": uid},
    ).scalar_one()
    with pytest.raises(IntegrityError), db_session.begin_nested():
        db_session.execute(
            text(
                """
                INSERT INTO plant_images (
                    analysis_id, image_type, storage_path, mime_type, file_size
                )
                VALUES (:aid, 'leaf', 'uploads/bad.exe', 'application/octet-stream', 1024)
                """
            ),
            {"aid": aid},
        )

    # 5. Negative latency rejected by ck_ai_provider_logs_latency_non_negative
    with pytest.raises(IntegrityError), db_session.begin_nested():
        db_session.execute(
            text(
                """
                INSERT INTO ai_provider_logs (provider, operation, status, latency_ms)
                VALUES ('gemini', 'diagnosis', 'error', -5)
                """
            )
        )


@pytest.mark.integration
def test_auth_register_duplicate_login_refresh_logout_and_rate_limit(
    auth_client: TestClient,
) -> None:
    email = f"auth-{uuid.uuid4().hex[:8]}@example.com"
    password = "FolhaSegura123"

    # 1. Protected endpoint rejects unauthenticated call
    assert auth_client.get("/api/v1/auth/me").status_code == 401

    # 2. Invalid Bearer token rejected
    assert (
        auth_client.get(
            "/api/v1/auth/me",
            headers={"Authorization": "Bearer invalid.jwt.token"},
        ).status_code
        == 401
    )

    # 3. Register succeeds and sets HttpOnly cookies
    reg_resp = auth_client.post(
        "/api/v1/auth/register",
        json={"name": "Renan Botanica", "email": email, "password": password},
    )
    assert reg_resp.status_code == 201
    reg_data = reg_resp.json()
    assert reg_data["user"]["email"] == email
    assert "password_hash" not in reg_data["user"]
    assert ACCESS_COOKIE_NAME in auth_client.cookies
    assert REFRESH_COOKIE_NAME in auth_client.cookies

    # 4. Duplicate email returns 409 Conflict
    dup_resp = auth_client.post(
        "/api/v1/auth/register",
        json={"name": "Outro Usuario", "email": email.upper(), "password": password},
        headers=CSRF_HEADERS,
    )
    assert dup_resp.status_code == 409

    # 5. Protected `/auth/me` and `/auth/sessions` succeed with active cookie session
    me_resp = auth_client.get("/api/v1/auth/me")
    assert me_resp.status_code == 200
    assert me_resp.json()["email"] == email

    sessions_resp = auth_client.get("/api/v1/auth/sessions")
    assert sessions_resp.status_code == 200
    assert len(sessions_resp.json()) == 1
    assert sessions_resp.json()[0]["is_current"] is True

    # 6. CSRF protection blocks cookie-authenticated mutations missing header or with evil Origin
    missing_csrf = auth_client.post("/api/v1/auth/refresh")
    assert missing_csrf.status_code == 403

    evil_origin = auth_client.post(
        "/api/v1/auth/refresh",
        headers={
            "Origin": "https://attacker.example",
            "X-Requested-With": "XMLHttpRequest",
        },
    )
    assert evil_origin.status_code == 403

    # 7. Refresh rotates refresh token and rejects replay of old rotated token
    old_refresh = auth_client.cookies.get(REFRESH_COOKIE_NAME)
    refresh_resp = auth_client.post("/api/v1/auth/refresh", headers=CSRF_HEADERS)
    assert refresh_resp.status_code == 200
    assert refresh_resp.headers.get("cache-control") == "no-store"
    assert refresh_resp.headers.get("x-content-type-options") == "nosniff"
    new_refresh = auth_client.cookies.get(REFRESH_COOKIE_NAME)
    assert new_refresh is not None and new_refresh != old_refresh

    # Explicitly replay the old refresh token -> MUST be rejected with 401
    auth_client.cookies.set(REFRESH_COOKIE_NAME, old_refresh, path="/api/v1/auth")
    replay_resp = auth_client.post("/api/v1/auth/refresh", headers=CSRF_HEADERS)
    assert replay_resp.status_code == 401

    # Restore valid new refresh cookie and verify logout revokes session immediately
    auth_client.cookies.set(REFRESH_COOKIE_NAME, new_refresh, path="/api/v1/auth")
    logout_resp = auth_client.post("/api/v1/auth/logout", headers=CSRF_HEADERS)
    assert logout_resp.status_code == 200
    assert auth_client.get("/api/v1/auth/me").status_code == 401

    # 8. Invalid login attempts trigger 401 and 429 even when attacker spoofs X-Forwarded-For
    settings = _live_settings()
    for idx in range(settings.auth_login_max_attempts):
        bad_login = auth_client.post(
            "/api/v1/auth/login",
            json={"email": email, "password": "SenhaErrada999"},
            headers={**CSRF_HEADERS, "X-Forwarded-For": f"198.51.100.{idx + 1}"},
        )
        assert bad_login.status_code == 401

    throttled = auth_client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
        headers={**CSRF_HEADERS, "X-Forwarded-For": "198.51.100.250"},
    )
    assert throttled.status_code == 429
    assert "Retry-After" in throttled.headers


@pytest.mark.integration
def test_strict_data_isolation_between_users(db_session: Session) -> None:
    settings = _live_settings()
    app = create_app(settings=settings)
    app.dependency_overrides[get_db_session] = lambda: db_session
    app.dependency_overrides[get_login_rate_limiter] = lambda: LoginRateLimiter()

    email_a = f"user-a-{uuid.uuid4().hex[:8]}@example.com"
    email_b = f"user-b-{uuid.uuid4().hex[:8]}@example.com"

    with TestClient(app) as client_a, TestClient(app) as client_b:
        assert (
            client_a.post(
                "/api/v1/auth/register",
                json={"name": "Usuario A", "email": email_a, "password": "SenhaValida123"},
            ).status_code
            == 201
        )
        assert (
            client_b.post(
                "/api/v1/auth/register",
                json={"name": "Usuario B", "email": email_b, "password": "SenhaValida123"},
            ).status_code
            == 201
        )

        # User A creates an analysis (with valid CSRF header)
        assert client_a.post("/api/v1/analyses").status_code == 403
        created_resp = client_a.post("/api/v1/analyses", headers=CSRF_HEADERS)
        assert created_resp.status_code == 201
        analysis_id = created_resp.json()["id"]

        # User A can list and read their own analysis
        list_a = client_a.get("/api/v1/analyses")
        assert list_a.status_code == 200
        assert list_a.json()["count"] == 1
        assert list_a.json()["items"][0]["id"] == analysis_id

        detail_a = client_a.get(f"/api/v1/analyses/{analysis_id}")
        assert detail_a.status_code == 200

        # User B MUST NOT see User A's analysis in list or direct lookup
        list_b = client_b.get("/api/v1/analyses")
        assert list_b.status_code == 200
        assert list_b.json()["count"] == 0

        detail_b = client_b.get(f"/api/v1/analyses/{analysis_id}")
        assert detail_b.status_code == 404


class _StubPlantNetProvider:
    def __init__(self, candidates: list[BotanicalCandidate]) -> None:
        self._candidates = candidates

    def identify(self, *, image_bytes: bytes, mime_type: str, image_type: str):
        return IdentificationProviderResult(
            provider="plantnet",
            status="success",
            latency_ms=85,
            candidates=self._candidates,
            sanitized_response={"results_count": len(self._candidates)},
        )

    def identify_many(self, images: list[tuple[bytes, str, str]]):
        return IdentificationProviderResult(
            provider="plantnet",
            status="success",
            latency_ms=92,
            candidates=self._candidates,
            sanitized_response={"results_count": len(self._candidates), "images_sent": len(images)},
        )


class _StubGBIFProvider:
    def match_species(
        self,
        scientific_name: str,
        *,
        include_details: bool = False,
    ) -> TaxonomicEnrichmentResult:
        return TaxonomicEnrichmentResult(
            provider="gbif",
            status="success",
            latency_ms=42,
            matched=True,
            scientific_name=scientific_name,
            accepted_scientific_name=scientific_name,
            family="Araceae",
            genus="Monstera",
            taxonomic_rank="species",
            gbif_taxon_key=2868241,
            taxonomic_status="ACCEPTED",
        )


def _create_sample_leaf_jpeg(*, offset: int = 0) -> bytes:
    """Create a sharp, well-lit 640x640 textured foliage JPEG so quality checks pass."""
    img = Image.new("RGB", (640, 640), color=(64, 134, 76))
    draw = ImageDraw.Draw(img)
    for x in range(40, 600, 32):
        draw.line([(x, 30), (x + 12, 610)], fill=(28, 90, 40), width=3)
    for y in range(40, 600, 28):
        draw.line([(30, y), (610, y + 10)], fill=(116, 178, 94), width=2)
    draw.ellipse([90 + offset, 90, 550 - offset, 550], outline=(20, 72, 34), width=5)
    buf = BytesIO()
    img.save(buf, format="JPEG", quality=92)
    return buf.getvalue()


@pytest.mark.integration
def test_upload_botanical_identification_stats_and_image_isolation(
    db_session: Session,
    tmp_path: Path,
) -> None:
    settings = _live_settings()
    storage = LocalFileStorage(tmp_path)
    stub_service = BotanicalIdentificationService(
        settings,
        identification_provider=_StubPlantNetProvider(
            [
                BotanicalCandidate(
                    scientific_name="Monstera deliciosa",
                    common_name="Costela-de-adao",
                    family="Araceae",
                    genus="Monstera",
                    confidence_score=0.885,
                    plantnet_reference="gbif:2868241",
                )
            ]
        ),
        taxonomic_provider=_StubGBIFProvider(),
    )

    stub_ai_response = AIResponseSchema.model_validate(
        {
            "is_inconclusive": False,
            "general_health": "healthy",
            "confidence_level": "medium",
            "visual_observations": ["Folhagem verde uniforme sem manchas extensas visiveis."],
            "hypotheses": [],
            "water_stress_indicators": {
                "assessment": "no_obvious_visual_sign",
                "visual_note": "Sem sinais visuais de murcha; confirmar umidade no substrato.",
            },
            "recommendations": ["Manter luz indireta e verificar o substrato antes de regar."],
            "environment": {
                "lighting_assessment": "Iluminacao indireta moderada aparente",
                "drainage_assessment": "Nao verificavel apenas pela fotografia",
                "apparent_soil_characteristics": {"surface_texture": "nao visivel"},
                "growth_space_note": "Espaco adequado aparente.",
                "cultivation_recommendations": ["Garantir boa drenagem no recipiente."],
            },
            "limitations": (
                "Avaliacao puramente visual; nao mede pH, umidade real ou nutrientes do solo."
            ),
            "unverifiable_factors": ["pH do solo", "umidade real do substrato"],
        }
    )

    class _TimeoutGemini:
        provider_name = "gemini"
        model_name = "gemini-3.8-flash"
        is_configured = True

        def analyze(self, request):
            raise AIProviderError(
                "Simulated timeout",
                provider="gemini",
                model="gemini-3.8-flash",
                error_category="timeout",
                status_for_log="timeout",
                retryable=False,
                fallback_eligible=True,
                latency_ms=100,
            )

    class _HealthyGrok:
        provider_name = "grok"
        model_name = "grok-4.7"
        is_configured = True

        def analyze(self, request):
            return stub_ai_response, AIUsageMetadata(
                provider="grok",
                model="grok-4.7",
                latency_ms=150,
            )

    stub_orchestrator = AIOrchestrator(
        settings,
        primary_provider=_TimeoutGemini(),
        fallback_provider=_HealthyGrok(),
        sleep_fn=lambda _: None,
    )

    app = create_app(settings=settings)
    app.dependency_overrides[get_db_session] = lambda: db_session
    app.dependency_overrides[get_login_rate_limiter] = lambda: LoginRateLimiter()
    app.dependency_overrides[get_storage] = lambda: storage
    app.dependency_overrides[get_botanical_service] = lambda: stub_service
    app.dependency_overrides[get_knowledge_service] = lambda: BotanicalKnowledgeService(
        settings, enable_live_external=False
    )
    app.dependency_overrides[get_ai_orchestrator] = lambda: stub_orchestrator

    email_a = f"upload-a-{uuid.uuid4().hex[:8]}@example.com"
    email_b = f"upload-b-{uuid.uuid4().hex[:8]}@example.com"

    with TestClient(app) as client_a, TestClient(app) as client_b:
        assert (
            client_a.post(
                "/api/v1/auth/register",
                json={"name": "Botanica A", "email": email_a, "password": "SenhaValida123"},
            ).status_code
            == 201
        )
        assert (
            client_b.post(
                "/api/v1/auth/register",
                json={"name": "Botanica B", "email": email_b, "password": "SenhaValida123"},
            ).status_code
            == 201
        )

        # Invalid file disguised as .jpg MUST be rejected with 422
        bad_resp = client_a.post(
            "/api/v1/analyses/upload",
            headers=CSRF_HEADERS,
            files={
                "detail_image": ("fake.jpg", b"not-a-real-image", "image/jpeg"),
                "overview_image": ("geral.jpg", _create_sample_leaf_jpeg(), "image/jpeg"),
            },
        )
        assert bad_resp.status_code == 422

        # Missing overview photo MUST be rejected with 422
        missing_second = client_a.post(
            "/api/v1/analyses/upload",
            headers=CSRF_HEADERS,
            files={"detail_image": ("folha.jpg", _create_sample_leaf_jpeg(), "image/jpeg")},
        )
        assert missing_second.status_code == 422

        # Valid dual-photo pair executes full pipeline and persists safely across domain tables
        upload_resp = client_a.post(
            "/api/v1/analyses/upload",
            headers=CSRF_HEADERS,
            files={
                "detail_image": ("folha.jpg", _create_sample_leaf_jpeg(offset=0), "image/jpeg"),
                "overview_image": ("planta.jpg", _create_sample_leaf_jpeg(offset=16), "image/jpeg"),
            },
        )
        assert upload_resp.status_code == 201
        detail = upload_resp.json()
        assert detail["status"] == "completed"
        assert detail["scientific_name"] == "Monstera deliciosa"
        assert detail["family"] == "Araceae"
        assert detail["gbif_taxon_key"] == 2868241
        assert len(detail["images"]) == 2
        assert detail["reconciliation"] is not None
        assert len(detail["scientific_references"]) >= 1
        assert detail["health_diagnostic"]["general_health"] == "healthy"
        assert "pH" in detail["environmental_assessment"]["limitations"]
        assert detail["diagnosis_provider"] == "grok"
        assert detail["diagnosis_used_fallback"] is True

        # Verify ai_provider_logs persisted both Gemini timeout and Grok fallback_success
        ai_logs = (
            db_session.execute(
                text(
                    """
                    SELECT provider, status
                    FROM ai_provider_logs
                    WHERE analysis_id = :aid AND operation = 'multimodal_diagnosis'
                    ORDER BY created_at ASC
                    """
                ),
                {"aid": detail["id"]},
            )
            .mappings()
            .all()
        )
        assert {(row["provider"], row["status"]) for row in ai_logs} == {
            ("gemini", "timeout"),
            ("grok", "fallback_success"),
        }

        # Real stats endpoint reflects exact counts for User A and 0 for User B
        stats_a = client_a.get("/api/v1/analyses/stats").json()
        assert stats_a["total_analyses"] == 1
        assert stats_a["identified_species_count"] == 1
        assert stats_a["conclusive_analyses_count"] == 1

        stats_b = client_b.get("/api/v1/analyses/stats").json()
        assert stats_b["total_analyses"] == 0

        # Image streaming enforces strict user isolation for BOTH photos
        for img_entry in detail["images"]:
            image_url = img_entry["image_url"]
            img_a = client_a.get(image_url)
            assert img_a.status_code == 200
            assert img_a.headers["content-type"] == "image/jpeg"

            img_b = client_b.get(image_url)
            assert img_b.status_code == 404
