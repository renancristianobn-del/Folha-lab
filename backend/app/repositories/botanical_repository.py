"""Explicit parameterized SQL repository for botanical species, images, IDs, diagnostics & logs.

Supports seamless zero-downtime compatibility across schema revision `0003_auth_sessions`
and `0004_phase7_multimodal_rag` by checking `information_schema.columns` once per database URL.
"""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

_SCHEMA_CAPABILITY_CACHE: dict[str, bool] = {}

SQL_CHECK_PHASE7_SCHEMA = text(
    """
    SELECT EXISTS (
        SELECT 1
        FROM information_schema.columns
        WHERE table_schema = 'public'
          AND table_name = 'plant_images'
          AND column_name = 'capture_role'
    )
    """
)


def has_phase7_schema(session: Session) -> bool:
    """Return True when additive migration `0004_phase7_multimodal_rag` is present."""
    bind = getattr(session, "bind", None)
    if bind is None:
        return False
    cache_key = str(getattr(bind, "url", id(bind)))
    if cache_key in _SCHEMA_CAPABILITY_CACHE:
        return _SCHEMA_CAPABILITY_CACHE[cache_key]
    try:
        present = bool(session.execute(SQL_CHECK_PHASE7_SCHEMA).scalar())
    except Exception:
        present = False
    _SCHEMA_CAPABILITY_CACHE[cache_key] = present
    return present


@dataclass(frozen=True)
class BotanicalSpeciesRecord:
    """Projection of a row in `botanical_species`."""

    id: uuid.UUID
    scientific_name: str
    common_name: str | None
    family: str | None
    genus: str | None
    taxonomic_rank: str
    gbif_taxon_key: int | None
    plantnet_reference: str | None
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True)
class PlantImageRecord:
    """Projection of a row in `plant_images`."""

    id: uuid.UUID
    analysis_id: uuid.UUID
    image_type: str
    storage_path: str
    mime_type: str
    file_size: int
    created_at: datetime
    capture_role: str = "legacy"
    quality_metrics: dict[str, Any] | None = None


SQL_UPSERT_BOTANICAL_SPECIES = text(
    """
    INSERT INTO botanical_species (
        scientific_name,
        common_name,
        family,
        genus,
        taxonomic_rank,
        gbif_taxon_key,
        plantnet_reference
    )
    VALUES (
        :scientific_name,
        :common_name,
        :family,
        :genus,
        :taxonomic_rank,
        :gbif_taxon_key,
        :plantnet_reference
    )
    ON CONFLICT (scientific_name)
    DO UPDATE SET
        common_name = COALESCE(EXCLUDED.common_name, botanical_species.common_name),
        family = COALESCE(EXCLUDED.family, botanical_species.family),
        genus = COALESCE(EXCLUDED.genus, botanical_species.genus),
        taxonomic_rank = COALESCE(EXCLUDED.taxonomic_rank, botanical_species.taxonomic_rank),
        gbif_taxon_key = COALESCE(EXCLUDED.gbif_taxon_key, botanical_species.gbif_taxon_key),
        plantnet_reference = COALESCE(
            EXCLUDED.plantnet_reference,
            botanical_species.plantnet_reference
        )
    RETURNING
        id,
        scientific_name,
        common_name,
        family,
        genus,
        taxonomic_rank,
        gbif_taxon_key,
        plantnet_reference,
        created_at,
        updated_at
    """
)

SQL_SELECT_SPECIES_BY_GBIF_KEY = text(
    """
    SELECT
        id,
        scientific_name,
        common_name,
        family,
        genus,
        taxonomic_rank,
        gbif_taxon_key,
        plantnet_reference,
        created_at,
        updated_at
    FROM botanical_species
    WHERE gbif_taxon_key = :gbif_taxon_key
    """
)

SQL_INSERT_PLANT_IMAGE_V3 = text(
    """
    INSERT INTO plant_images (
        id,
        analysis_id,
        image_type,
        storage_path,
        mime_type,
        file_size
    )
    VALUES (
        :id,
        :analysis_id,
        :image_type,
        :storage_path,
        :mime_type,
        :file_size
    )
    RETURNING id, analysis_id, image_type, storage_path, mime_type, file_size, created_at
    """
)

SQL_INSERT_PLANT_IMAGE_V4 = text(
    """
    INSERT INTO plant_images (
        id,
        analysis_id,
        image_type,
        capture_role,
        storage_path,
        mime_type,
        file_size,
        quality_metrics
    )
    VALUES (
        :id,
        :analysis_id,
        :image_type,
        :capture_role,
        :storage_path,
        :mime_type,
        :file_size,
        CAST(:quality_metrics AS jsonb)
    )
    RETURNING
        id,
        analysis_id,
        image_type,
        capture_role,
        storage_path,
        mime_type,
        file_size,
        quality_metrics,
        created_at
    """
)

SQL_LIST_ANALYSIS_IMAGES_FOR_USER = text(
    """
    SELECT
        img.id,
        img.analysis_id,
        img.image_type,
        img.storage_path,
        img.mime_type,
        img.file_size,
        img.created_at
    FROM plant_images AS img
    INNER JOIN plant_analyses AS pa
        ON pa.id = img.analysis_id
    WHERE img.analysis_id = :analysis_id
      AND pa.user_id = :user_id
    ORDER BY img.created_at ASC
    """
)

SQL_GET_IMAGE_FOR_USER = text(
    """
    SELECT
        img.id,
        img.analysis_id,
        img.image_type,
        img.storage_path,
        img.mime_type,
        img.file_size,
        img.created_at
    FROM plant_images AS img
    INNER JOIN plant_analyses AS pa
        ON pa.id = img.analysis_id
    WHERE img.id = :image_id
      AND img.analysis_id = :analysis_id
      AND pa.user_id = :user_id
    """
)

SQL_INSERT_PLANT_IDENTIFICATION_V3 = text(
    """
    INSERT INTO plant_identifications (
        analysis_id,
        botanical_species_id,
        provider,
        confidence_score,
        alternatives,
        raw_response
    )
    VALUES (
        :analysis_id,
        :botanical_species_id,
        :provider,
        :confidence_score,
        CAST(:alternatives AS jsonb),
        CAST(:raw_response AS jsonb)
    )
    RETURNING id
    """
)

SQL_INSERT_PLANT_IDENTIFICATION_V4 = text(
    """
    INSERT INTO plant_identifications (
        analysis_id,
        botanical_species_id,
        provider,
        confidence_score,
        alternatives,
        raw_response,
        reconciliation_report
    )
    VALUES (
        :analysis_id,
        :botanical_species_id,
        :provider,
        :confidence_score,
        CAST(:alternatives AS jsonb),
        CAST(:raw_response AS jsonb),
        CAST(:reconciliation_report AS jsonb)
    )
    RETURNING id
    """
)

SQL_UPSERT_HEALTH_DIAGNOSTIC_V3 = text(
    """
    INSERT INTO health_diagnostics (
        analysis_id,
        general_health,
        visible_symptoms,
        possible_diseases,
        water_stress_indicators,
        recommendations,
        confidence_level
    )
    VALUES (
        :analysis_id,
        :general_health,
        CAST(:visible_symptoms AS jsonb),
        CAST(:possible_diseases AS jsonb),
        CAST(:water_stress_indicators AS jsonb),
        CAST(:recommendations AS jsonb),
        :confidence_level
    )
    ON CONFLICT (analysis_id)
    DO UPDATE SET
        general_health = EXCLUDED.general_health,
        visible_symptoms = EXCLUDED.visible_symptoms,
        possible_diseases = EXCLUDED.possible_diseases,
        water_stress_indicators = EXCLUDED.water_stress_indicators,
        recommendations = EXCLUDED.recommendations,
        confidence_level = EXCLUDED.confidence_level
    RETURNING id
    """
)

SQL_UPSERT_HEALTH_DIAGNOSTIC_V4 = text(
    """
    INSERT INTO health_diagnostics (
        analysis_id,
        general_health,
        visible_symptoms,
        possible_diseases,
        water_stress_indicators,
        recommendations,
        confidence_level,
        morphological_profile,
        nutritional_hypotheses,
        alternative_hypotheses,
        scientific_references
    )
    VALUES (
        :analysis_id,
        :general_health,
        CAST(:visible_symptoms AS jsonb),
        CAST(:possible_diseases AS jsonb),
        CAST(:water_stress_indicators AS jsonb),
        CAST(:recommendations AS jsonb),
        :confidence_level,
        CAST(:morphological_profile AS jsonb),
        CAST(:nutritional_hypotheses AS jsonb),
        CAST(:alternative_hypotheses AS jsonb),
        CAST(:scientific_references AS jsonb)
    )
    ON CONFLICT (analysis_id)
    DO UPDATE SET
        general_health = EXCLUDED.general_health,
        visible_symptoms = EXCLUDED.visible_symptoms,
        possible_diseases = EXCLUDED.possible_diseases,
        water_stress_indicators = EXCLUDED.water_stress_indicators,
        recommendations = EXCLUDED.recommendations,
        confidence_level = EXCLUDED.confidence_level,
        morphological_profile = EXCLUDED.morphological_profile,
        nutritional_hypotheses = EXCLUDED.nutritional_hypotheses,
        alternative_hypotheses = EXCLUDED.alternative_hypotheses,
        scientific_references = EXCLUDED.scientific_references
    RETURNING id
    """
)

SQL_UPSERT_ENVIRONMENTAL_ASSESSMENT = text(
    """
    INSERT INTO environmental_assessments (
        analysis_id,
        apparent_soil_characteristics,
        lighting_assessment,
        drainage_assessment,
        cultivation_recommendations,
        limitations
    )
    VALUES (
        :analysis_id,
        CAST(:apparent_soil_characteristics AS jsonb),
        :lighting_assessment,
        :drainage_assessment,
        CAST(:cultivation_recommendations AS jsonb),
        :limitations
    )
    ON CONFLICT (analysis_id)
    DO UPDATE SET
        apparent_soil_characteristics = EXCLUDED.apparent_soil_characteristics,
        lighting_assessment = EXCLUDED.lighting_assessment,
        drainage_assessment = EXCLUDED.drainage_assessment,
        cultivation_recommendations = EXCLUDED.cultivation_recommendations,
        limitations = EXCLUDED.limitations
    RETURNING id
    """
)

SQL_INSERT_AI_PROVIDER_LOG = text(
    """
    INSERT INTO ai_provider_logs (
        analysis_id,
        provider,
        model,
        operation,
        status,
        latency_ms,
        error_category
    )
    VALUES (
        :analysis_id,
        :provider,
        :model,
        :operation,
        :status,
        :latency_ms,
        :error_category
    )
    RETURNING id
    """
)

_V3_ALLOWED_LOG_PROVIDERS = frozenset({"gemini", "grok", "plantnet", "gbif"})


def _row_to_species(row) -> BotanicalSpeciesRecord:
    return BotanicalSpeciesRecord(
        id=row["id"],
        scientific_name=row["scientific_name"],
        common_name=row["common_name"],
        family=row["family"],
        genus=row["genus"],
        taxonomic_rank=row["taxonomic_rank"],
        gbif_taxon_key=row["gbif_taxon_key"],
        plantnet_reference=row["plantnet_reference"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


def _row_to_image(row) -> PlantImageRecord:
    return PlantImageRecord(
        id=row["id"],
        analysis_id=row["analysis_id"],
        image_type=row["image_type"],
        storage_path=row["storage_path"],
        mime_type=row["mime_type"],
        file_size=row["file_size"],
        created_at=row["created_at"],
        capture_role=str(row.get("capture_role") or "legacy"),
        quality_metrics=dict(row["quality_metrics"]) if row.get("quality_metrics") else None,
    )


def upsert_botanical_species(
    session: Session,
    *,
    scientific_name: str,
    common_name: str | None,
    family: str | None,
    genus: str | None,
    taxonomic_rank: str,
    gbif_taxon_key: int | None,
    plantnet_reference: str | None,
) -> BotanicalSpeciesRecord:
    """Insert or enrich a taxonomic species record cleanly without duplicating GBIF keys."""
    if gbif_taxon_key is not None:
        existing_by_gbif = (
            session.execute(
                SQL_SELECT_SPECIES_BY_GBIF_KEY,
                {"gbif_taxon_key": gbif_taxon_key},
            )
            .mappings()
            .first()
        )
        if existing_by_gbif is not None:
            return _row_to_species(existing_by_gbif)

    row = (
        session.execute(
            SQL_UPSERT_BOTANICAL_SPECIES,
            {
                "scientific_name": scientific_name.strip()[:200],
                "common_name": common_name.strip()[:200] if common_name else None,
                "family": family.strip()[:120] if family else None,
                "genus": genus.strip()[:120] if genus else None,
                "taxonomic_rank": taxonomic_rank,
                "gbif_taxon_key": gbif_taxon_key,
                "plantnet_reference": plantnet_reference[:120] if plantnet_reference else None,
            },
        )
        .mappings()
        .one()
    )
    return _row_to_species(row)


def insert_plant_image(
    session: Session,
    *,
    image_id: uuid.UUID,
    analysis_id: uuid.UUID,
    image_type: str,
    storage_path: str,
    mime_type: str,
    file_size: int,
    capture_role: str = "legacy",
    quality_metrics: dict[str, Any] | None = None,
) -> PlantImageRecord:
    """Persist metadata for a validated image stored outside PostgreSQL."""
    if has_phase7_schema(session):
        row = (
            session.execute(
                SQL_INSERT_PLANT_IMAGE_V4,
                {
                    "id": image_id,
                    "analysis_id": analysis_id,
                    "image_type": image_type,
                    "capture_role": capture_role,
                    "storage_path": storage_path,
                    "mime_type": mime_type,
                    "file_size": file_size,
                    "quality_metrics": json.dumps(quality_metrics or {}),
                },
            )
            .mappings()
            .one()
        )
        return _row_to_image(row)

    row = (
        session.execute(
            SQL_INSERT_PLANT_IMAGE_V3,
            {
                "id": image_id,
                "analysis_id": analysis_id,
                "image_type": image_type,
                "storage_path": storage_path,
                "mime_type": mime_type,
                "file_size": file_size,
            },
        )
        .mappings()
        .one()
    )
    rec = _row_to_image(row)
    return PlantImageRecord(
        id=rec.id,
        analysis_id=rec.analysis_id,
        image_type=rec.image_type,
        storage_path=rec.storage_path,
        mime_type=rec.mime_type,
        file_size=rec.file_size,
        created_at=rec.created_at,
        capture_role=capture_role,
        quality_metrics=quality_metrics,
    )


def list_images_for_analysis(
    session: Session,
    *,
    analysis_id: uuid.UUID,
    user_id: uuid.UUID,
) -> list[PlantImageRecord]:
    """List image metadata belonging strictly to `analysis_id` owned by `user_id`."""
    rows = (
        session.execute(
            SQL_LIST_ANALYSIS_IMAGES_FOR_USER,
            {"analysis_id": analysis_id, "user_id": user_id},
        )
        .mappings()
        .all()
    )
    return [_row_to_image(r) for r in rows]


def get_image_for_user(
    session: Session,
    *,
    analysis_id: uuid.UUID,
    image_id: uuid.UUID,
    user_id: uuid.UUID,
) -> PlantImageRecord | None:
    """Fetch image metadata only if owned by `user_id` (enforces strict data isolation)."""
    row = (
        session.execute(
            SQL_GET_IMAGE_FOR_USER,
            {"analysis_id": analysis_id, "image_id": image_id, "user_id": user_id},
        )
        .mappings()
        .first()
    )
    return _row_to_image(row) if row else None


def insert_plant_identification(
    session: Session,
    *,
    analysis_id: uuid.UUID,
    botanical_species_id: uuid.UUID | None,
    provider: str,
    confidence_score: Decimal,
    alternatives: list[dict[str, Any]],
    raw_response: dict[str, Any] | None,
    reconciliation_report: dict[str, Any] | None = None,
) -> uuid.UUID:
    """Persist a botanical identification attempt, ranked alternatives, and reconciliation."""
    if has_phase7_schema(session):
        return session.execute(
            SQL_INSERT_PLANT_IDENTIFICATION_V4,
            {
                "analysis_id": analysis_id,
                "botanical_species_id": botanical_species_id,
                "provider": provider,
                "confidence_score": confidence_score,
                "alternatives": json.dumps(alternatives),
                "raw_response": json.dumps(raw_response) if raw_response is not None else None,
                "reconciliation_report": json.dumps(reconciliation_report or {}),
            },
        ).scalar_one()

    merged_raw = dict(raw_response or {})
    if reconciliation_report:
        merged_raw["_phase7_reconciliation"] = reconciliation_report
    return session.execute(
        SQL_INSERT_PLANT_IDENTIFICATION_V3,
        {
            "analysis_id": analysis_id,
            "botanical_species_id": botanical_species_id,
            "provider": provider,
            "confidence_score": confidence_score,
            "alternatives": json.dumps(alternatives),
            "raw_response": json.dumps(merged_raw) if merged_raw else None,
        },
    ).scalar_one()


SQL_UPDATE_IDENTIFICATION_RECONCILIATION_V4 = text(
    """
    UPDATE plant_identifications
    SET reconciliation_report = CAST(:reconciliation_report AS jsonb)
    WHERE id = :identification_id
    """
)

SQL_UPDATE_IDENTIFICATION_RECONCILIATION_V3 = text(
    """
    UPDATE plant_identifications
    SET raw_response = COALESCE(raw_response, '{}'::jsonb)
        || jsonb_build_object('_phase7_reconciliation', CAST(:reconciliation_report AS jsonb))
    WHERE id = :identification_id
    """
)


def update_plant_identification_reconciliation(
    session: Session,
    *,
    identification_id: uuid.UUID,
    reconciliation_report: dict[str, Any],
) -> None:
    """Update persisted reconciliation report after post-AI morphological synthesis."""
    sql = (
        SQL_UPDATE_IDENTIFICATION_RECONCILIATION_V4
        if has_phase7_schema(session)
        else SQL_UPDATE_IDENTIFICATION_RECONCILIATION_V3
    )
    session.execute(
        sql,
        {
            "identification_id": identification_id,
            "reconciliation_report": json.dumps(reconciliation_report),
        },
    )


def upsert_health_diagnostic(
    session: Session,
    *,
    analysis_id: uuid.UUID,
    general_health: str,
    visible_symptoms: list[str],
    possible_diseases: list[dict[str, Any]],
    water_stress_indicators: dict[str, Any],
    recommendations: list[str],
    confidence_level: str,
    morphological_profile: dict[str, Any] | None = None,
    nutritional_hypotheses: list[dict[str, Any]] | None = None,
    alternative_hypotheses: list[dict[str, Any]] | None = None,
    scientific_references: list[dict[str, Any]] | None = None,
) -> uuid.UUID:
    """Persist structured 1:1 visual health diagnostic for an analysis."""
    if has_phase7_schema(session):
        return session.execute(
            SQL_UPSERT_HEALTH_DIAGNOSTIC_V4,
            {
                "analysis_id": analysis_id,
                "general_health": general_health,
                "visible_symptoms": json.dumps(visible_symptoms),
                "possible_diseases": json.dumps(possible_diseases),
                "water_stress_indicators": json.dumps(water_stress_indicators),
                "recommendations": json.dumps(recommendations),
                "confidence_level": confidence_level,
                "morphological_profile": json.dumps(morphological_profile or {}),
                "nutritional_hypotheses": json.dumps(nutritional_hypotheses or []),
                "alternative_hypotheses": json.dumps(alternative_hypotheses or []),
                "scientific_references": json.dumps(scientific_references or []),
            },
        ).scalar_one()

    # Zero-downtime fallback on schema 0003: preserve Phase 7 payloads cleanly inside JSONB
    water_payload = dict(water_stress_indicators)
    if (
        morphological_profile
        or nutritional_hypotheses
        or alternative_hypotheses
        or scientific_references
    ):
        water_payload["_phase7"] = {
            "morphological_profile": morphological_profile or {},
            "nutritional_hypotheses": nutritional_hypotheses or [],
            "alternative_hypotheses": alternative_hypotheses or [],
            "scientific_references": scientific_references or [],
        }

    return session.execute(
        SQL_UPSERT_HEALTH_DIAGNOSTIC_V3,
        {
            "analysis_id": analysis_id,
            "general_health": general_health,
            "visible_symptoms": json.dumps(visible_symptoms),
            "possible_diseases": json.dumps(possible_diseases),
            "water_stress_indicators": json.dumps(water_payload),
            "recommendations": json.dumps(recommendations),
            "confidence_level": confidence_level,
        },
    ).scalar_one()


def upsert_environmental_assessment(
    session: Session,
    *,
    analysis_id: uuid.UUID,
    apparent_soil_characteristics: dict[str, Any],
    lighting_assessment: str,
    drainage_assessment: str,
    cultivation_recommendations: list[str],
    limitations: str,
) -> uuid.UUID:
    """Persist structured 1:1 visual environmental assessment for an analysis."""
    return session.execute(
        SQL_UPSERT_ENVIRONMENTAL_ASSESSMENT,
        {
            "analysis_id": analysis_id,
            "apparent_soil_characteristics": json.dumps(apparent_soil_characteristics),
            "lighting_assessment": lighting_assessment[:64],
            "drainage_assessment": drainage_assessment[:64],
            "cultivation_recommendations": json.dumps(cultivation_recommendations),
            "limitations": limitations,
        },
    ).scalar_one()


def insert_ai_provider_log(
    session: Session,
    *,
    analysis_id: uuid.UUID | None,
    provider: str,
    model: str | None,
    operation: str,
    status: str,
    latency_ms: int,
    error_category: str | None = None,
) -> uuid.UUID | None:
    """Record operational provider telemetry (never storing API keys or PII)."""
    if provider not in _V3_ALLOWED_LOG_PROVIDERS and not has_phase7_schema(session):
        return None
    return session.execute(
        SQL_INSERT_AI_PROVIDER_LOG,
        {
            "analysis_id": analysis_id,
            "provider": provider,
            "model": model[:100] if model else None,
            "operation": operation[:64],
            "status": status,
            "latency_ms": max(0, latency_ms),
            "error_category": error_category[:64] if error_category else None,
        },
    ).scalar_one()
