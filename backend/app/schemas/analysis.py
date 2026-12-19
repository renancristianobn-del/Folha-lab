"""Pydantic v2 schemas for protected plant analysis, upload, botanical ID, and dashboard stats."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, Field


class PlantImageSummary(BaseModel):
    """Metadata and authenticated download URL for an analysis image."""

    id: uuid.UUID
    image_type: str
    mime_type: str
    file_size: int
    image_url: str
    created_at: datetime


class BotanicalAlternativeItem(BaseModel):
    """Alternative candidate species returned by identification provider."""

    scientific_name: str
    common_name: str | None = None
    family: str | None = None
    genus: str | None = None
    confidence_score: float


class HealthDiagnosticPayload(BaseModel):
    """Structured visual health screening separating observations, hypotheses, and advice."""

    general_health: str
    visible_symptoms: list[str] = Field(default_factory=list)
    possible_diseases: list[dict[str, Any]] = Field(default_factory=list)
    water_stress_indicators: dict[str, Any] = Field(default_factory=dict)
    recommendations: list[str] = Field(default_factory=list)
    confidence_level: str
    created_at: datetime | None = None


class EnvironmentalAssessmentPayload(BaseModel):
    """Structured visual environmental screening and explicit scientific limitations."""

    apparent_soil_characteristics: dict[str, Any] = Field(default_factory=dict)
    lighting_assessment: str
    drainage_assessment: str
    cultivation_recommendations: list[str] = Field(default_factory=list)
    limitations: str
    created_at: datetime | None = None


class PlantAnalysisResponse(BaseModel):
    """Protected plant analysis summary scoped to the authenticated owner."""

    id: uuid.UUID
    user_id: uuid.UUID
    status: str
    botanical_species_id: uuid.UUID | None = None
    scientific_name: str | None = None
    common_name: str | None = None
    family: str | None = None
    genus: str | None = None
    confidence_score: Decimal | None = None
    thumbnail_url: str | None = None
    created_at: datetime
    updated_at: datetime


class PlantAnalysisDetailResponse(PlantAnalysisResponse):
    """Complete analysis report including images, alternatives, visual health, and limitations."""

    gbif_taxon_key: int | None = None
    taxonomic_rank: str | None = None
    identification_provider: str | None = None
    identification_notice: str | None = None
    diagnosis_provider: str | None = None
    diagnosis_model: str | None = None
    diagnosis_used_fallback: bool = False
    diagnosis_notice: str | None = None
    images: list[PlantImageSummary] = Field(default_factory=list)
    alternatives: list[BotanicalAlternativeItem] = Field(default_factory=list)
    health_diagnostic: HealthDiagnosticPayload | None = None
    environmental_assessment: EnvironmentalAssessmentPayload | None = None


class PlantAnalysisListResponse(BaseModel):
    """Paginated list of analyses owned by the authenticated user."""

    items: list[PlantAnalysisResponse]
    count: int
    total: int


class DashboardStatsResponse(BaseModel):
    """Real aggregate counters strictly scoped to the authenticated user."""

    total_analyses: int
    identified_species_count: int
    recent_analyses_7d: int
    conclusive_analyses_count: int
