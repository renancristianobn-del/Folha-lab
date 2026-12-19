"""Explicit parameterized SQL repository for `plant_analyses` with strict user isolation."""

import uuid
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session


@dataclass(frozen=True)
class AnalysisSummaryRecord:
    """Projection of a user's plant analysis joined with species and primary thumbnail."""

    id: uuid.UUID
    user_id: uuid.UUID
    status: str
    botanical_species_id: uuid.UUID | None
    scientific_name: str | None
    common_name: str | None
    family: str | None
    genus: str | None
    confidence_score: Decimal | None
    primary_image_id: uuid.UUID | None
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True)
class AnalysisDetailRecord:
    """Full analysis aggregate scoped strictly to the owning user."""

    summary: AnalysisSummaryRecord
    gbif_taxon_key: int | None
    taxonomic_rank: str | None
    images: list[dict[str, Any]]
    alternatives: list[dict[str, Any]]
    identification_provider: str | None
    health_diagnostic: dict[str, Any] | None
    environmental_assessment: dict[str, Any] | None
    diagnosis_provider: str | None = None
    diagnosis_model: str | None = None
    diagnosis_used_fallback: bool = False
    diagnosis_error_category: str | None = None


@dataclass(frozen=True)
class UserDashboardStats:
    """Real SQL aggregate indicators for the authenticated user's dashboard."""

    total_analyses: int
    identified_species_count: int
    recent_analyses_7d: int
    conclusive_analyses_count: int


SQL_INSERT_ANALYSIS = text(
    """
    INSERT INTO plant_analyses (user_id, status)
    VALUES (:user_id, :status)
    RETURNING id, user_id, status, botanical_species_id, confidence_score, created_at, updated_at
    """
)

SQL_UPDATE_ANALYSIS_RESULT = text(
    """
    UPDATE plant_analyses
    SET
        status = :status,
        botanical_species_id = :botanical_species_id,
        confidence_score = :confidence_score
    WHERE id = :analysis_id
      AND user_id = :user_id
    RETURNING id, user_id, status, botanical_species_id, confidence_score, created_at, updated_at
    """
)

SQL_COUNT_USER_ANALYSES = text(
    """
    SELECT COUNT(*)
    FROM plant_analyses
    WHERE user_id = :user_id
    """
)

SQL_LIST_USER_ANALYSES = text(
    """
    SELECT
        pa.id,
        pa.user_id,
        pa.status,
        pa.botanical_species_id,
        bs.scientific_name,
        bs.common_name,
        bs.family,
        bs.genus,
        pa.confidence_score,
        (
            SELECT img.id
            FROM plant_images AS img
            WHERE img.analysis_id = pa.id
            ORDER BY img.created_at ASC
            LIMIT 1
        ) AS primary_image_id,
        pa.created_at,
        pa.updated_at
    FROM plant_analyses AS pa
    LEFT JOIN botanical_species AS bs
        ON bs.id = pa.botanical_species_id
    WHERE pa.user_id = :user_id
    ORDER BY pa.created_at DESC
    LIMIT :limit OFFSET :offset
    """
)

SQL_GET_USER_ANALYSIS_BY_ID = text(
    """
    SELECT
        pa.id,
        pa.user_id,
        pa.status,
        pa.botanical_species_id,
        bs.scientific_name,
        bs.common_name,
        bs.family,
        bs.genus,
        bs.gbif_taxon_key,
        bs.taxonomic_rank,
        pa.confidence_score,
        (
            SELECT img.id
            FROM plant_images AS img
            WHERE img.analysis_id = pa.id
            ORDER BY img.created_at ASC
            LIMIT 1
        ) AS primary_image_id,
        pa.created_at,
        pa.updated_at
    FROM plant_analyses AS pa
    LEFT JOIN botanical_species AS bs
        ON bs.id = pa.botanical_species_id
    WHERE pa.id = :analysis_id
      AND pa.user_id = :user_id
    """
)

SQL_GET_LATEST_IDENTIFICATION = text(
    """
    SELECT provider, alternatives
    FROM plant_identifications
    WHERE analysis_id = :analysis_id
    ORDER BY created_at DESC
    LIMIT 1
    """
)

SQL_GET_HEALTH_DIAGNOSTIC = text(
    """
    SELECT
        general_health,
        visible_symptoms,
        possible_diseases,
        water_stress_indicators,
        recommendations,
        confidence_level,
        created_at
    FROM health_diagnostics
    WHERE analysis_id = :analysis_id
    """
)

SQL_GET_ENVIRONMENTAL_ASSESSMENT = text(
    """
    SELECT
        apparent_soil_characteristics,
        lighting_assessment,
        drainage_assessment,
        cultivation_recommendations,
        limitations,
        created_at
    FROM environmental_assessments
    WHERE analysis_id = :analysis_id
    """
)

SQL_GET_IMAGES_FOR_ANALYSIS = text(
    """
    SELECT id, image_type, mime_type, file_size, created_at
    FROM plant_images
    WHERE analysis_id = :analysis_id
    ORDER BY created_at ASC
    """
)

SQL_GET_LATEST_MULTIMODAL_LOG = text(
    """
    SELECT provider, model, status, error_category
    FROM ai_provider_logs
    WHERE analysis_id = :analysis_id
      AND operation = 'multimodal_diagnosis'
    ORDER BY
        CASE WHEN status IN ('success', 'fallback_success') THEN 0 ELSE 1 END ASC,
        created_at DESC
    LIMIT 1
    """
)

SQL_USER_DASHBOARD_STATS = text(
    """
    SELECT
        COUNT(*) AS total_analyses,
        COUNT(DISTINCT botanical_species_id)
            FILTER (WHERE botanical_species_id IS NOT NULL) AS identified_species_count,
        COUNT(*) FILTER (WHERE created_at >= NOW() - INTERVAL '7 days') AS recent_analyses_7d,
        COUNT(*) FILTER (WHERE status = 'completed') AS conclusive_analyses_count
    FROM plant_analyses
    WHERE user_id = :user_id
    """
)


def _row_to_summary(row) -> AnalysisSummaryRecord:
    return AnalysisSummaryRecord(
        id=row["id"],
        user_id=row["user_id"],
        status=row["status"],
        botanical_species_id=row["botanical_species_id"],
        scientific_name=row.get("scientific_name"),
        common_name=row.get("common_name"),
        family=row.get("family"),
        genus=row.get("genus"),
        confidence_score=row["confidence_score"],
        primary_image_id=row.get("primary_image_id"),
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


def create_analysis(
    session: Session,
    *,
    user_id: uuid.UUID,
    status: str = "pending",
) -> AnalysisSummaryRecord:
    """Create a new plant analysis record scoped strictly to `user_id`."""
    row = (
        session.execute(
            SQL_INSERT_ANALYSIS,
            {"user_id": user_id, "status": status},
        )
        .mappings()
        .one()
    )
    return _row_to_summary(row)


def update_analysis_result(
    session: Session,
    *,
    analysis_id: uuid.UUID,
    user_id: uuid.UUID,
    status: str,
    botanical_species_id: uuid.UUID | None,
    confidence_score: Decimal | None,
) -> AnalysisSummaryRecord:
    """Update status, consolidated species FK, and confidence for an owned analysis."""
    row = (
        session.execute(
            SQL_UPDATE_ANALYSIS_RESULT,
            {
                "analysis_id": analysis_id,
                "user_id": user_id,
                "status": status,
                "botanical_species_id": botanical_species_id,
                "confidence_score": confidence_score,
            },
        )
        .mappings()
        .one()
    )
    return _row_to_summary(row)


def count_analyses_for_user(session: Session, *, user_id: uuid.UUID) -> int:
    """Return total analyses belonging to `user_id`."""
    return int(session.execute(SQL_COUNT_USER_ANALYSES, {"user_id": user_id}).scalar_one())


def list_analyses_for_user(
    session: Session,
    *,
    user_id: uuid.UUID,
    limit: int = 20,
    offset: int = 0,
) -> list[AnalysisSummaryRecord]:
    """List analyses belonging exclusively to the authenticated user."""
    rows = (
        session.execute(
            SQL_LIST_USER_ANALYSES,
            {"user_id": user_id, "limit": limit, "offset": offset},
        )
        .mappings()
        .all()
    )
    return [_row_to_summary(row) for row in rows]


def get_analysis_for_user(
    session: Session,
    *,
    analysis_id: uuid.UUID,
    user_id: uuid.UUID,
) -> AnalysisSummaryRecord | None:
    """Fetch a single analysis summary only if owned by `user_id`."""
    row = (
        session.execute(
            SQL_GET_USER_ANALYSIS_BY_ID,
            {"analysis_id": analysis_id, "user_id": user_id},
        )
        .mappings()
        .first()
    )
    return _row_to_summary(row) if row else None


def get_analysis_detail_for_user(
    session: Session,
    *,
    analysis_id: uuid.UUID,
    user_id: uuid.UUID,
) -> AnalysisDetailRecord | None:
    """Fetch complete analysis detail (images, IDs, health, environment) owned by `user_id`."""
    base_row = (
        session.execute(
            SQL_GET_USER_ANALYSIS_BY_ID,
            {"analysis_id": analysis_id, "user_id": user_id},
        )
        .mappings()
        .first()
    )
    if base_row is None:
        return None

    image_rows = (
        session.execute(SQL_GET_IMAGES_FOR_ANALYSIS, {"analysis_id": analysis_id}).mappings().all()
    )
    ident_row = (
        session.execute(SQL_GET_LATEST_IDENTIFICATION, {"analysis_id": analysis_id})
        .mappings()
        .first()
    )
    health_row = (
        session.execute(SQL_GET_HEALTH_DIAGNOSTIC, {"analysis_id": analysis_id})
        .mappings()
        .first()
    )
    env_row = (
        session.execute(SQL_GET_ENVIRONMENTAL_ASSESSMENT, {"analysis_id": analysis_id})
        .mappings()
        .first()
    )
    ai_log_row = (
        session.execute(SQL_GET_LATEST_MULTIMODAL_LOG, {"analysis_id": analysis_id})
        .mappings()
        .first()
    )

    diagnosis_provider: str | None = None
    diagnosis_model: str | None = None
    diagnosis_used_fallback = False
    diagnosis_error_category: str | None = None
    if ai_log_row is not None:
        if ai_log_row["status"] in ("success", "fallback_success"):
            diagnosis_provider = str(ai_log_row["provider"])
            diagnosis_model = ai_log_row["model"]
            diagnosis_used_fallback = ai_log_row["status"] == "fallback_success"
        else:
            diagnosis_provider = "preliminary_visual"
            diagnosis_error_category = ai_log_row["error_category"]
    elif health_row is not None:
        diagnosis_provider = "preliminary_visual"

    return AnalysisDetailRecord(
        summary=_row_to_summary(base_row),
        gbif_taxon_key=base_row["gbif_taxon_key"],
        taxonomic_rank=base_row["taxonomic_rank"],
        images=[dict(row) for row in image_rows],
        alternatives=list(ident_row["alternatives"]) if ident_row else [],
        identification_provider=ident_row["provider"] if ident_row else None,
        health_diagnostic=dict(health_row) if health_row else None,
        environmental_assessment=dict(env_row) if env_row else None,
        diagnosis_provider=diagnosis_provider,
        diagnosis_model=diagnosis_model,
        diagnosis_used_fallback=diagnosis_used_fallback,
        diagnosis_error_category=diagnosis_error_category,
    )


def get_dashboard_stats_for_user(session: Session, *, user_id: uuid.UUID) -> UserDashboardStats:
    """Compute real aggregate indicators strictly for `user_id`."""
    row = session.execute(SQL_USER_DASHBOARD_STATS, {"user_id": user_id}).mappings().one()
    return UserDashboardStats(
        total_analyses=int(row["total_analyses"]),
        identified_species_count=int(row["identified_species_count"]),
        recent_analyses_7d=int(row["recent_analyses_7d"]),
        conclusive_analyses_count=int(row["conclusive_analyses_count"]),
    )
