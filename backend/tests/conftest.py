"""Shared pytest fixtures for FolhaLab backend foundation tests."""

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


@pytest.fixture
def test_settings() -> Settings:
    """Return isolated test settings without relying on local `.env` files."""
    return Settings(
        _env_file=None,
        app_env="test",
        app_debug=False,
        database_target="local",
        database_url_local="postgresql+psycopg://test_user:test_pass@localhost:5432/folhalab_test",
    )


@pytest.fixture
def client(test_settings: Settings) -> TestClient:
    """Return a FastAPI TestClient wired to isolated test settings."""
    app = create_app(settings=test_settings)
    with TestClient(app) as test_client:
        yield test_client
