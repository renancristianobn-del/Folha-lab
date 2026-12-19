"""FastAPI application factory and entrypoint for FolhaLab."""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_v1_router
from app.core.config import Settings, get_settings
from app.core.csrf import CSRFAndSecurityHeadersMiddleware
from app.core.logging import configure_logging
from app.schemas.health import ServiceInfoResponse

logger = logging.getLogger("folhalab.main")


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create and configure a FastAPI application instance."""
    active_settings = settings or get_settings()
    configure_logging(active_settings.log_level)

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        logger.info(
            "Starting %s v%s (env=%s, db_target=%s, db=%s)",
            active_settings.app_name,
            active_settings.app_version,
            active_settings.app_env,
            active_settings.database_target,
            active_settings.safe_database_url,
        )
        yield
        logger.info("Shutting down %s", active_settings.app_name)

    application = FastAPI(
        title=active_settings.app_name,
        version=active_settings.app_version,
        description=(
            "API da plataforma open source de inteligencia botanica FolhaLab. "
            "Entenda sua planta. Cuide melhor."
        ),
        debug=active_settings.app_debug,
        lifespan=lifespan,
    )

    application.add_middleware(
        CSRFAndSecurityHeadersMiddleware,
        settings=active_settings,
    )
    application.add_middleware(
        CORSMiddleware,
        allow_origins=active_settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=[
            "Authorization",
            "Content-Type",
            "X-Requested-With",
            "X-Request-ID",
            "Idempotency-Key",
        ],
        expose_headers=[
            "X-Request-ID",
            "Deprecation",
            "X-FolhaLab-Upload-Contract",
        ],
    )

    application.include_router(api_v1_router, prefix=active_settings.api_v1_prefix)

    if settings is not None:
        application.dependency_overrides[get_settings] = lambda: settings

    @application.get("/", response_model=ServiceInfoResponse, tags=["Service"])
    def read_root() -> ServiceInfoResponse:
        return ServiceInfoResponse(
            name=active_settings.app_name,
            version=active_settings.app_version,
            environment=active_settings.app_env,
        )

    return application


app = create_app()
