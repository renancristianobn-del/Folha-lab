"""Pydantic v2 response schemas for service and database health endpoints."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class ServiceInfoResponse(BaseModel):
    """Root metadata payload describing the FolhaLab API."""

    name: str
    slogan: str = "Entenda sua planta. Cuide melhor."
    version: str
    environment: str
    phase: str = "Phase 1 - Foundation"
    docs_url: str = "/docs"


class HealthResponse(BaseModel):
    """Liveness check payload."""

    status: Literal["ok"] = "ok"
    service: str
    version: str
    environment: str
    database_target: Literal["local", "neon"]
    upload_contract: Literal["dual_photo_v2"] = "dual_photo_v2"
    timestamp: datetime


class DatabaseHealthResponse(BaseModel):
    """Readiness check payload for PostgreSQL connectivity."""

    status: Literal["ok", "unavailable"]
    database_target: Literal["local", "neon"]
    database_name: str | None = Field(default=None)
    postgres_version: str | None = Field(default=None)
    server_time: datetime | None = Field(default=None)
    detail: str | None = Field(default=None)
