"""Explicit parameterized SQL repository for `plant_analyses` with strict user isolation.

Supports seamless operation across schema revisions `0003_auth_sessions` and
`0004_phase7_multimodal_rag` without breaking existing Neon queries prior to migration.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.repositories.botanical_repository import has_phase7_schema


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
    image_count: int = 0
    taxonomic_divergence_detected: bool = False
    user_declared_common_name: str | None = None
    user_declared_scientific_name: str | None = None
    user_declared_cultivar: str | None = None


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
    reconciliation_report: dict[str, Any] | None = None
    scientific_references: list[dict[str, Any]] = field(default_factory=list)
    provider_logs: list[dict[str, Any]] = field(default_factory=list)


@dataclass(frozen=True)
class UserDashboardStats:
    """Real SQL aggregate indicators for the authenticated user's dashboard."""

    total_analyses: int
    identified_species_count: int
    recent_analyses_7d: int
    conclusive_analyses_count: int


SQL_INSERT_ANALYSIS_V3 = text(
    """
    INSERT INTO plant_analyses (user_id, status)
    VALUES (:user_id, :status)
    RETURNING id, user_id, status, botanical_species_id, confidence_score, created_at, updated_at
    """
)

SQL_INSERT_ANALYSIS_V4 = text(
    """
    INSERT INTO plant_analyses (
        user_id,
        status,
        user_declared_common_name,
        user_declared_scientific_name,
        user_declared_cultivar,
        idempotency_key
    )
    VALUES (
        :user_id,
        :status,
        :user_declared_common_name,
        :user_declared_scientific_name,
        :user_declared_cultivar,
        :idempotency_key
    )
    RETURNING
        id,
        user_id,
        status,
        botanical_species_id,
        confidence_score,
        taxonomic_divergence_detected,
        user_declared_common_name,
        user_declared_scientific_name,
        user_declared_cultivar,
        created_at,
        updated_at
    """
)

SQL_GET_ID_BY_IDEMPOTENCY_V4 = text(
    """
    SELECT id
    FROM plant_analyses
    WHERE user_id = :user_id
      AND idempotency_key = :idempotency_key
    LIMIT 1
    """
)

SQL_UPDATE_ANALYSIS_RESULT_V3 = text(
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

SQL_UPDATE_ANALYSIS_RESULT_V4 = text(
    """
    UPDATE plant_analyses
    SET
        status = :status,
        botanical_species_id = :botanical_species_id,
        confidence_score = :confidence_score,
        taxonomic_divergence_detected = :taxonomic_divergence_detected
    WHERE id = :analysis_id
      AND user_id = :user_id
    RETURNING
        id,
        user_id,
        status,
        botanical_species_id,
        confidence_score,
        taxonomic_divergence_detected,
        user_declared_common_name,
        user_declared_scientific_name,
        user_declared_cultivar,
        created_at,
        updated_at
    """
)

SQL_COUNT_USER_ANALYSES = text(
    """
    SELECT COUNT(*)
    FROM plant_analyses
    WHERE user_id = :user_id
    """
)

SQL_LIST_USER_ANALYSES_V3 = text(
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
        (
            SELECT COUNT(*)
            FROM plant_images AS img
            WHERE img.analysis_id = pa.id
        ) AS image_count,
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

SQL_LIST_USER_ANALYSES_V4 = text(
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
        pa.taxonomic_divergence_detected,
        pa.user_declared_common_name,
        pa.user_declared_scientific_name,
        pa.user_declared_cultivar,
        (
            SELECT img.id
            FROM plant_images AS img
            WHERE img.analysis_id = pa.id
            ORDER BY img.created_at ASC
            LIMIT 1
        ) AS primary_image_id,
        (
            SELECT COUNT(*)
            FROM plant_images AS img
            WHERE img.analysis_id = pa.id
        ) AS image_count,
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

SQL_GET_USER_ANALYSIS_BY_ID_V3 = text(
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
        (
            SELECT COUNT(*)
            FROM plant_images AS img
            WHERE img.analysis_id = pa.id
        ) AS image_count,
        pa.created_at,
        pa.updated_at
    FROM plant_analyses AS pa
    LEFT JOIN botanical_species AS bs
        ON bs.id = pa.botanical_species_id
    WHERE pa.id = :analysis_id
      AND pa.user_id = :user_id
    """
)

SQL_GET_USER_ANALYSIS_BY_ID_V4 = text(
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
        pa.taxonomic_divergence_detected,
        pa.user_declared_common_name,
        pa.user_declared_scientific_name,
        pa.user_declared_cultivar,
        (
            SELECT img.id
            FROM plant_images AS img
            WHERE img.analysis_id = pa.id
            ORDER BY img.created_at ASC
            LIMIT 1
        ) AS primary_image_id,
        (
            SELECT COUNT(*)
            FROM plant_images AS img
            WHERE img.analysis_id = pa.id
        ) AS image_count,
        pa.created_at,
        pa.updated_at
    FROM plant_analyses AS pa
    LEFT JOIN botanical_species AS bs
        ON bs.id = pa.botanical_species_id
    WHERE pa.id = :analysis_id
      AND pa.user_id = :user_id
    """
)

SQL_GET_LATEST_IDENTIFICATION_V3 = text(
    """
    SELECT provider, alternatives, raw_response
    FROM plant_identifications
    WHERE analysis_id = :analysis_id
    ORDER BY created_at DESC
    LIMIT 1
    """
)

SQL_GET_LATEST_IDENTIFICATION_V4 = text(
    """
    SELECT provider, alternatives, raw_response, reconciliation_report
    FROM plant_identifications
    WHERE analysis_id = :analysis_id
    ORDER BY created_at DESC
    LIMIT 1
    """
)

SQL_GET_HEALTH_DIAGNOSTIC_V3 = text(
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

SQL_GET_HEALTH_DIAGNOSTIC_V4 = text(
    """
    SELECT
        general_health,
        visible_symptoms,
        possible_diseases,
        water_stress_indicators,
        recommendations,
        confidence_level,
        morphological_profile,
        nutritional_hypotheses,
        alternative_hypotheses,
        scientific_references,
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

SQL_GET_IMAGES_FOR_ANALYSIS_V3 = text(
    """
    SELECT id, image_type, mime_type, file_size, created_at
    FROM plant_images
    WHERE analysis_id = :analysis_id
    ORDER BY created_at ASC
    """
)

SQL_GET_IMAGES_FOR_ANALYSIS_V4 = text(
    """
    SELECT id, image_type, capture_role, mime_type, file_size, quality_metrics, created_at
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

SQL_LIST_ANALYSIS_PROVIDER_LOGS = text(
    """
    SELECT provider, model, operation, status, latency_ms, error_category
    FROM ai_provider_logs
    WHERE analysis_id = :analysis_id
    ORDER BY created_at ASC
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
        image_count=int(row.get("image_count") or 0),
        taxonomic_divergence_detected=bool(row.get("taxonomic_divergence_detected") or False),
        user_declared_common_name=row.get("user_declared_common_name"),
        user_declared_scientific_name=row.get("user_declared_scientific_name"),
        user_declared_cultivar=row.get("user_declared_cultivar"),
    )


def get_analysis_id_by_idempotency_key(
    session: Session,
    *,
    user_id: uuid.UUID,
    idempotency_key: str,
) -> uuid.UUID | None:
    """Return existing analysis ID for `(user_id, idempotency_key)` when schema 0004 is active."""
    if not has_phase7_schema(session):
        return None
    return session.execute(
        SQL_GET_ID_BY_IDEMPOTENCY_V4,
        {"user_id": user_id, "idempotency_key": idempotency_key},
    ).scalar_one_or_none()


def create_analysis(
    session: Session,
    *,
    user_id: uuid.UUID,
    status: str = "pending",
    user_declared_common_name: str | None = None,
    user_declared_scientific_name: str | None = None,
    user_declared_cultivar: str | None = None,
    idempotency_key: str | None = None,
) -> AnalysisSummaryRecord:
    """Create a new plant analysis record scoped strictly to `user_id`."""
    if has_phase7_schema(session):
        row = (
            session.execute(
                SQL_INSERT_ANALYSIS_V4,
                {
                    "user_id": user_id,
                    "status": status,
                    "user_declared_common_name": user_declared_common_name,
                    "user_declared_scientific_name": user_declared_scientific_name,
                    "user_declared_cultivar": user_declared_cultivar,
                    "idempotency_key": idempotency_key,
                },
            )
            .mappings()
            .one()
        )
        return _row_to_summary(row)

    row = (
        session.execute(
            SQL_INSERT_ANALYSIS_V3,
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
    taxonomic_divergence_detected: bool = False,
) -> AnalysisSummaryRecord:
    """Update status, consolidated species FK, divergence flag, and confidence."""
    if has_phase7_schema(session):
        row = (
            session.execute(
                SQL_UPDATE_ANALYSIS_RESULT_V4,
                {
                    "analysis_id": analysis_id,
                    "user_id": user_id,
                    "status": status,
                    "botanical_species_id": botanical_species_id,
                    "confidence_score": confidence_score,
                    "taxonomic_divergence_detected": taxonomic_divergence_detected,
                },
            )
            .mappings()
            .one()
        )
        return _row_to_summary(row)

    row = (
        session.execute(
            SQL_UPDATE_ANALYSIS_RESULT_V3,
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
    sql = SQL_LIST_USER_ANALYSES_V4 if has_phase7_schema(session) else SQL_LIST_USER_ANALYSES_V3
    rows = (
        session.execute(
            sql,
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
    sql = (
        SQL_GET_USER_ANALYSIS_BY_ID_V4
        if has_phase7_schema(session)
        else SQL_GET_USER_ANALYSIS_BY_ID_V3
    )
    row = (
        session.execute(
            sql,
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
    """Fetch complete analysis detail (images, IDs, reconciliation, health, environment, RAG)."""
    v4 = has_phase7_schema(session)
    base_row = (
        session.execute(
            SQL_GET_USER_ANALYSIS_BY_ID_V4 if v4 else SQL_GET_USER_ANALYSIS_BY_ID_V3,
            {"analysis_id": analysis_id, "user_id": user_id},
        )
        .mappings()
        .first()
    )
    if base_row is None:
        return None

    image_rows = (
        session.execute(
            SQL_GET_IMAGES_FOR_ANALYSIS_V4 if v4 else SQL_GET_IMAGES_FOR_ANALYSIS_V3,
            {"analysis_id": analysis_id},
        )
        .mappings()
        .all()
    )
    ident_row = (
        session.execute(
            SQL_GET_LATEST_IDENTIFICATION_V4 if v4 else SQL_GET_LATEST_IDENTIFICATION_V3,
            {"analysis_id": analysis_id},
        )
        .mappings()
        .first()
    )
    health_row = (
        session.execute(
            SQL_GET_HEALTH_DIAGNOSTIC_V4 if v4 else SQL_GET_HEALTH_DIAGNOSTIC_V3,
            {"analysis_id": analysis_id},
        )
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
    provider_log_rows = (
        session.execute(SQL_LIST_ANALYSIS_PROVIDER_LOGS, {"analysis_id": analysis_id})
        .mappings()
        .all()
    )

    reconciliation_report: dict[str, Any] | None = None
    if ident_row is not None:
        if v4 and ident_row.get("reconciliation_report"):
            reconciliation_report = dict(ident_row["reconciliation_report"])
        elif isinstance(ident_row.get("raw_response"), dict):
            embedded_rec = ident_row["raw_response"].get("_phase7_reconciliation")
            if isinstance(embedded_rec, dict) and embedded_rec:
                reconciliation_report = dict(embedded_rec)

    health_dict: dict[str, Any] | None = None
    scientific_references: list[dict[str, Any]] = []
    if health_row is not None:
        health_dict = dict(health_row)
        if v4:
            scientific_references = list(health_dict.pop("scientific_references", []) or [])
        else:
            water_ind = dict(health_dict.get("water_stress_indicators") or {})
            embedded_p7 = water_ind.pop("_phase7", None)
            health_dict["water_stress_indicators"] = water_ind
            if isinstance(embedded_p7, dict):
                health_dict["morphological_profile"] = embedded_p7.get("morphological_profile")
                health_dict["nutritional_hypotheses"] = embedded_p7.get(
                    "nutritional_hypotheses", []
                )
                health_dict["alternative_hypotheses"] = embedded_p7.get(
                    "alternative_hypotheses", []
                )
                scientific_references = list(embedded_p7.get("scientific_references", []) or [])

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

    summary = _row_to_summary(base_row)
    if (
        not summary.taxonomic_divergence_detected
        and reconciliation_report
        and reconciliation_report.get("divergence_detected")
    ):
        summary = AnalysisSummaryRecord(
            **{**summary.__dict__, "taxonomic_divergence_detected": True}
        )

    return AnalysisDetailRecord(
        summary=summary,
        gbif_taxon_key=base_row["gbif_taxon_key"],
        taxonomic_rank=base_row["taxonomic_rank"],
        images=[dict(row) for row in image_rows],
        alternatives=list(ident_row["alternatives"]) if ident_row else [],
        identification_provider=ident_row["provider"] if ident_row else None,
        health_diagnostic=health_dict,
        environmental_assessment=dict(env_row) if env_row else None,
        diagnosis_provider=diagnosis_provider,
        diagnosis_model=diagnosis_model,
        diagnosis_used_fallback=diagnosis_used_fallback,
        diagnosis_error_category=diagnosis_error_category,
        reconciliation_report=reconciliation_report,
        scientific_references=scientific_references,
        provider_logs=[dict(row) for row in provider_log_rows],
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
