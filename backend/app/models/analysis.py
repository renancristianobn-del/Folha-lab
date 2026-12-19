"""Plant analyses, image metadata, identifications, diagnostics, assessments, and AI logs."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

if TYPE_CHECKING:
    from app.models.botanical import BotanicalSpecies
    from app.models.user import User


class PlantAnalysis(Base):
    """Aggregate root for a user's botanical analysis session."""

    __tablename__ = "plant_analyses"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'processing', 'completed', 'failed', 'inconclusive')",
            name="status_valid",
        ),
        CheckConstraint(
            "confidence_score IS NULL OR (confidence_score >= 0 AND confidence_score <= 1)",
            name="confidence_score_range",
        ),
        Index("ix_plant_analyses_user_created_at", "user_id", text("created_at DESC")),
        Index("ix_plant_analyses_status_created_at", "status", text("created_at DESC")),
        Index(
            "ix_plant_analyses_species_id",
            "botanical_species_id",
            postgresql_where=text("botanical_species_id IS NOT NULL"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        server_default=text("'pending'"),
    )
    botanical_species_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("botanical_species.id", ondelete="SET NULL"),
        nullable=True,
    )
    confidence_score: Mapped[Decimal | None] = mapped_column(Numeric(5, 4), nullable=True)
    user_declared_common_name: Mapped[str | None] = mapped_column(String(160), nullable=True)
    user_declared_scientific_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    user_declared_cultivar: Mapped[str | None] = mapped_column(String(120), nullable=True)
    taxonomic_divergence_detected: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        server_default=text("FALSE"),
    )
    idempotency_key: Mapped[str | None] = mapped_column(String(128), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("NOW()"),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("NOW()"),
    )

    user: Mapped["User"] = relationship(back_populates="analyses")
    botanical_species: Mapped["BotanicalSpecies | None"] = relationship(
        back_populates="analyses"
    )
    images: Mapped[list["PlantImage"]] = relationship(
        back_populates="analysis",
        cascade="all, delete-orphan",
    )
    identifications: Mapped[list["PlantIdentification"]] = relationship(
        back_populates="analysis",
        cascade="all, delete-orphan",
    )
    health_diagnostic: Mapped["HealthDiagnostic | None"] = relationship(
        back_populates="analysis",
        uselist=False,
        cascade="all, delete-orphan",
    )
    environmental_assessment: Mapped["EnvironmentalAssessment | None"] = relationship(
        back_populates="analysis",
        uselist=False,
        cascade="all, delete-orphan",
    )
    ai_logs: Mapped[list["AIProviderLog"]] = relationship(back_populates="analysis")


class PlantImage(Base):
    """Metadata and external storage reference for uploaded plant/soil/environment photos."""

    __tablename__ = "plant_images"
    __table_args__ = (
        CheckConstraint(
            "image_type IN ('leaf', 'whole_plant', 'flower', 'fruit', 'stem', "
            "'soil', 'environment', 'other')",
            name="image_type_valid",
        ),
        CheckConstraint(
            "mime_type IN ('image/jpeg', 'image/png', 'image/webp')",
            name="mime_type_allowed",
        ),
        CheckConstraint(
            "file_size > 0 AND file_size <= 20971520",
            name="file_size_bounds",
        ),
        CheckConstraint(
            "capture_role IN ('detail', 'overview', 'legacy')",
            name="capture_role_valid",
        ),
        CheckConstraint(
            "jsonb_typeof(quality_metrics) = 'object'",
            name="quality_metrics_is_object",
        ),
        Index("ix_plant_images_analysis_id", "analysis_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    analysis_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("plant_analyses.id", ondelete="CASCADE"),
        nullable=False,
    )
    image_type: Mapped[str] = mapped_column(String(32), nullable=False)
    capture_role: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        server_default=text("'legacy'"),
    )
    storage_path: Mapped[str] = mapped_column(String(512), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(64), nullable=False)
    file_size: Mapped[int] = mapped_column(Integer, nullable=False)
    quality_metrics: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        server_default=text("'{}'::jsonb"),
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("NOW()"),
    )

    analysis: Mapped[PlantAnalysis] = relationship(back_populates="images")


class PlantIdentification(Base):
    """Botanical species identification results from Pl@ntNet and GBIF consolidation."""

    __tablename__ = "plant_identifications"
    __table_args__ = (
        CheckConstraint(
            "provider IN ('plantnet', 'gbif', 'consolidated')",
            name="provider_valid",
        ),
        CheckConstraint(
            "confidence_score >= 0 AND confidence_score <= 1",
            name="confidence_score_range",
        ),
        CheckConstraint(
            "jsonb_typeof(alternatives) = 'array'",
            name="alternatives_is_array",
        ),
        Index(
            "ix_plant_identifications_analysis_confidence",
            "analysis_id",
            text("confidence_score DESC"),
        ),
        Index(
            "ix_plant_identifications_species_id",
            "botanical_species_id",
            postgresql_where=text("botanical_species_id IS NOT NULL"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    analysis_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("plant_analyses.id", ondelete="CASCADE"),
        nullable=False,
    )
    botanical_species_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("botanical_species.id", ondelete="SET NULL"),
        nullable=True,
    )
    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    confidence_score: Mapped[Decimal] = mapped_column(Numeric(5, 4), nullable=False)
    alternatives: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB,
        nullable=False,
        server_default=text("'[]'::jsonb"),
    )
    raw_response: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    reconciliation_report: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        server_default=text("'{}'::jsonb"),
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("NOW()"),
    )

    analysis: Mapped[PlantAnalysis] = relationship(back_populates="identifications")
    botanical_species: Mapped["BotanicalSpecies | None"] = relationship(
        back_populates="identifications"
    )


class HealthDiagnostic(Base):
    """Visual health assessment clearly separating observations, hypotheses, and care advice."""

    __tablename__ = "health_diagnostics"
    __table_args__ = (
        UniqueConstraint("analysis_id", name="uq_health_diagnostics_analysis_id"),
        CheckConstraint(
            "general_health IN ('healthy', 'mild_stress', 'moderate_stress', "
            "'severe_stress', 'inconclusive')",
            name="general_health_valid",
        ),
        CheckConstraint(
            "confidence_level IN ('low', 'medium', 'high')",
            name="confidence_level_valid",
        ),
        CheckConstraint(
            "jsonb_typeof(visible_symptoms) = 'array'",
            name="visible_symptoms_is_array",
        ),
        CheckConstraint(
            "jsonb_typeof(possible_diseases) = 'array'",
            name="possible_diseases_is_array",
        ),
        CheckConstraint(
            "jsonb_typeof(water_stress_indicators) = 'object'",
            name="water_stress_is_object",
        ),
        CheckConstraint(
            "jsonb_typeof(recommendations) = 'array'",
            name="recommendations_is_array",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    analysis_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("plant_analyses.id", ondelete="CASCADE"),
        nullable=False,
    )
    general_health: Mapped[str] = mapped_column(String(32), nullable=False)
    visible_symptoms: Mapped[list[str]] = mapped_column(
        JSONB,
        nullable=False,
        server_default=text("'[]'::jsonb"),
    )
    possible_diseases: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB,
        nullable=False,
        server_default=text("'[]'::jsonb"),
    )
    water_stress_indicators: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        server_default=text("'{}'::jsonb"),
    )
    recommendations: Mapped[list[str]] = mapped_column(
        JSONB,
        nullable=False,
        server_default=text("'[]'::jsonb"),
    )
    confidence_level: Mapped[str] = mapped_column(String(16), nullable=False)
    morphological_profile: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        server_default=text("'{}'::jsonb"),
    )
    nutritional_hypotheses: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB,
        nullable=False,
        server_default=text("'[]'::jsonb"),
    )
    alternative_hypotheses: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB,
        nullable=False,
        server_default=text("'[]'::jsonb"),
    )
    scientific_references: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB,
        nullable=False,
        server_default=text("'[]'::jsonb"),
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("NOW()"),
    )

    analysis: Mapped[PlantAnalysis] = relationship(back_populates="health_diagnostic")


class EnvironmentalAssessment(Base):
    """Visual assessment of apparent soil, lighting, drainage, and scientific limitations."""

    __tablename__ = "environmental_assessments"
    __table_args__ = (
        UniqueConstraint("analysis_id", name="uq_environmental_assessments_analysis_id"),
        CheckConstraint(
            "jsonb_typeof(apparent_soil_characteristics) = 'object'",
            name="apparent_soil_is_object",
        ),
        CheckConstraint(
            "jsonb_typeof(cultivation_recommendations) = 'array'",
            name="cultivation_recommendations_is_array",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    analysis_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("plant_analyses.id", ondelete="CASCADE"),
        nullable=False,
    )
    apparent_soil_characteristics: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        server_default=text("'{}'::jsonb"),
    )
    lighting_assessment: Mapped[str] = mapped_column(String(64), nullable=False)
    drainage_assessment: Mapped[str] = mapped_column(String(64), nullable=False)
    cultivation_recommendations: Mapped[list[str]] = mapped_column(
        JSONB,
        nullable=False,
        server_default=text("'[]'::jsonb"),
    )
    limitations: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("NOW()"),
    )

    analysis: Mapped[PlantAnalysis] = relationship(back_populates="environmental_assessment")


class AIProviderLog(Base):
    """Operational telemetry for AI/botanical providers (never stores secrets or raw PII)."""

    __tablename__ = "ai_provider_logs"
    __table_args__ = (
        CheckConstraint(
            "provider IN ('gemini', 'grok', 'plantnet', 'gbif', 'pubmed', 'eppo')",
            name="provider_valid",
        ),
        CheckConstraint(
            "status IN ('success', 'fallback_success', 'error', 'timeout', 'rate_limited')",
            name="status_valid",
        ),
        CheckConstraint("latency_ms >= 0", name="latency_non_negative"),
        Index(
            "ix_ai_provider_logs_analysis_id",
            "analysis_id",
            postgresql_where=text("analysis_id IS NOT NULL"),
        ),
        Index(
            "ix_ai_provider_logs_provider_created_at",
            "provider",
            text("created_at DESC"),
        ),
        Index(
            "ix_ai_provider_logs_errors",
            text("created_at DESC"),
            postgresql_where=text("status <> 'success'"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    analysis_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("plant_analyses.id", ondelete="SET NULL"),
        nullable=True,
    )
    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    model: Mapped[str | None] = mapped_column(String(100), nullable=True)
    operation: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    latency_ms: Mapped[int] = mapped_column(Integer, nullable=False)
    error_category: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("NOW()"),
    )

    analysis: Mapped[PlantAnalysis | None] = relationship(back_populates="ai_logs")
