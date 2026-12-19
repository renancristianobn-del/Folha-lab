"""Pydantic v2 schemas for Phase 7 dual-photo analysis, reconciliation, RAG references & stats."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, Field


class PlantImageSummary(BaseModel):
    """Metadata, capture role, quality report, and authenticated download URL."""

    id: uuid.UUID
    image_type: str
    capture_role: str = "legacy"
    mime_type: str
    file_size: int
    image_url: str
    quality_metrics: dict[str, Any] | None = None
    created_at: datetime


class UserDeclaredPlantPayload(BaseModel):
    """Optional contextual identification informed by the user (hypothesis only)."""

    common_name: str | None = None
    scientific_name: str | None = None
    cultivar: str | None = None


class TaxonomicReconciliationPayload(BaseModel):
    """Auditable reconciliation separating raw score, evidence support index, and calibration."""

    status: str
    confidence_tier: str
    raw_provider_score: float | None = None
    top_margin: float | None = None
    evidence_support_index: float | None = None
    calibrated_probability: float | None = None
    calibration_status: str = "not_empirically_validated"
    calibration_note: str | None = None
    missing_evidences: list[str] = Field(default_factory=list)
    evidence_breakdown: dict[str, Any] = Field(default_factory=dict)
    divergence_detected: bool = False
    user_alignment: str = "not_provided"
    user_declared_resolved_scientific_name: str | None = None
    user_declared_resolved_family: str | None = None
    favorable_evidence: list[str] = Field(default_factory=list)
    contrary_evidence: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    requires_new_photos: bool = False
    summary_notice: str = ""


class ProviderExecutionSummary(BaseModel):
    """Safe operational summary of an external provider invoked during an analysis."""

    provider: str
    model: str | None = None
    operation: str
    status: str
    latency_ms: int
    error_category: str | None = None


class BotanicalAlternativeItem(BaseModel):
    """Alternative candidate species returned by identification provider."""

    scientific_name: str
    common_name: str | None = None
    family: str | None = None
    genus: str | None = None
    confidence_score: float


class ScientificReferencePayload(BaseModel):
    """Verifiable scientific or institutional source consulted for the identified species."""

    ref_id: str
    source_name: str
    source_tier: str
    topic: str
    title: str
    url: str
    retrieved_at: str
    summary: str | None = None


class HealthDiagnosticPayload(BaseModel):
    """Structured visual health, morphology, phytosanitary, and nutritional report."""

    general_health: str
    visible_symptoms: list[str] = Field(default_factory=list)
    possible_diseases: list[dict[str, Any]] = Field(default_factory=list)
    water_stress_indicators: dict[str, Any] = Field(default_factory=dict)
    recommendations: list[str] = Field(default_factory=list)
    confidence_level: str
    morphological_profile: dict[str, Any] | None = None
    nutritional_hypotheses: list[dict[str, Any]] = Field(default_factory=list)
    alternative_hypotheses: list[dict[str, Any]] = Field(default_factory=list)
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
    image_count: int = 0
    taxonomic_divergence_detected: bool = False
    user_declared_plant: UserDeclaredPlantPayload | None = None
    created_at: datetime
    updated_at: datetime


class PlantAnalysisDetailResponse(PlantAnalysisResponse):
    """Complete 11-section botanical & phytosanitary analysis report."""

    gbif_taxon_key: int | None = None
    taxonomic_rank: str | None = None
    identification_provider: str | None = None
    identification_notice: str | None = None
    diagnosis_provider: str | None = None
    diagnosis_model: str | None = None
    diagnosis_used_fallback: bool = False
    diagnosis_error_category: str | None = None
    diagnosis_notice: str | None = None
    providers_participated: list[ProviderExecutionSummary] = Field(default_factory=list)
    reconciliation: TaxonomicReconciliationPayload | None = None
    images: list[PlantImageSummary] = Field(default_factory=list)
    alternatives: list[BotanicalAlternativeItem] = Field(default_factory=list)
    health_diagnostic: HealthDiagnosticPayload | None = None
    environmental_assessment: EnvironmentalAssessmentPayload | None = None
    scientific_references: list[ScientificReferencePayload] = Field(default_factory=list)
    knowledge_warnings: list[str] = Field(default_factory=list)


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
