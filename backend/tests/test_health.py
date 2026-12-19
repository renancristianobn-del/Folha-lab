"""Tests for root metadata and health check endpoints."""

from datetime import UTC, datetime

from fastapi.testclient import TestClient

from app.api.v1.endpoints.health import get_db_health_checker
from app.core.config import Settings
from app.core.database import DatabaseHealthResult
from app.main import create_app


def test_root_endpoint_returns_service_metadata(client: TestClient) -> None:
    response = client.get("/")
    assert response.status_code == 200
    payload = response.json()
    assert payload["name"] == "FolhaLab API"
    assert payload["slogan"] == "Entenda sua planta. Cuide melhor."
    assert payload["phase"] == "Phase 1 - Foundation"


def test_liveness_health_endpoint(client: TestClient) -> None:
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["database_target"] == "local"
    assert payload["upload_contract"] == "dual_photo_v2"
    assert "timestamp" in payload


def test_database_health_endpoint_ok(test_settings: Settings) -> None:
    app = create_app(settings=test_settings)

    def fake_healthy_checker(_: Settings) -> DatabaseHealthResult:
        return DatabaseHealthResult(
            connected=True,
            database_target="local",
            database_name="folhalab_test",
            postgres_version="PostgreSQL 16.4",
            server_time=datetime(2026, 12, 17, 14, 0, tzinfo=UTC),
        )

    app.dependency_overrides[get_db_health_checker] = lambda: fake_healthy_checker

    with TestClient(app) as test_client:
        response = test_client.get("/api/v1/health/db")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["database_name"] == "folhalab_test"
    assert payload["postgres_version"] == "PostgreSQL 16.4"


def test_database_health_endpoint_unavailable(test_settings: Settings) -> None:
    app = create_app(settings=test_settings)

    def fake_unhealthy_checker(_: Settings) -> DatabaseHealthResult:
        return DatabaseHealthResult(
            connected=False,
            database_target="local",
            error="Database connection failed (OperationalError).",
        )

    app.dependency_overrides[get_db_health_checker] = lambda: fake_unhealthy_checker

    with TestClient(app) as test_client:
        response = test_client.get("/api/v1/health/db")

    assert response.status_code == 503
    payload = response.json()
    assert payload["status"] == "unavailable"
    assert "OperationalError" in payload["detail"]
    assert "test_pass" not in str(payload)
