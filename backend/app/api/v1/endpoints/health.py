"""Health check endpoints for liveness and PostgreSQL readiness."""

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Response, status

from app.core.config import Settings, get_settings
from app.core.database import DatabaseHealthResult, check_database_health
from app.schemas.health import DatabaseHealthResponse, HealthResponse

router = APIRouter(prefix="/health", tags=["Health"])


def get_db_health_checker():
    """Indirection dependency allowing clean test overrides without a live DB."""
    return check_database_health


@router.get(
    "",
    response_model=HealthResponse,
    summary="Liveness check da API",
)
def get_health(settings: Settings = Depends(get_settings)) -> HealthResponse:
    """Return service liveness metadata without requiring database connectivity."""
    return HealthResponse(
        status="ok",
        service=settings.app_name,
        version=settings.app_version,
        environment=settings.app_env,
        database_target=settings.database_target,
        upload_contract="dual_photo_v2",
        timestamp=datetime.now(UTC),
    )


@router.get(
    "/db",
    response_model=DatabaseHealthResponse,
    summary="Readiness check do PostgreSQL",
    responses={
        status.HTTP_200_OK: {"description": "PostgreSQL acessivel e respondendo"},
        status.HTTP_503_SERVICE_UNAVAILABLE: {"description": "PostgreSQL indisponivel"},
    },
)
def get_database_health(
    response: Response,
    settings: Settings = Depends(get_settings),
    health_checker=Depends(get_db_health_checker),
) -> DatabaseHealthResponse:
    """Execute a lightweight explicit SQL query to verify PostgreSQL readiness."""
    result: DatabaseHealthResult = health_checker(settings)
    if not result.connected:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return DatabaseHealthResponse(
            status="unavailable",
            database_target=settings.database_target,
            detail=result.error,
        )

    return DatabaseHealthResponse(
        status="ok",
        database_target=settings.database_target,
        database_name=result.database_name,
        postgres_version=result.postgres_version,
        server_time=result.server_time,
    )
