"""Explicit parameterized SQL repository for botanical species, images, IDs, diagnostics & logs."""

import json
import uuid
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session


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

SQL_INSERT_PLANT_IMAGE = text(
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

SQL_INSERT_PLANT_IDENTIFICATION = text(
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

SQL_UPSERT_HEALTH_DIAGNOSTIC = text(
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
                "scientific_name": scientific_name.strip(),
                "common_name": common_name.strip() if common_name else None,
                "family": family.strip() if family else None,
                "genus": genus.strip() if genus else None,
                "taxonomic_rank": taxonomic_rank,
                "gbif_taxon_key": gbif_taxon_key,
                "plantnet_reference": plantnet_reference,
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
) -> PlantImageRecord:
    """Persist metadata for a validated image stored outside PostgreSQL."""
    row = (
        session.execute(
            SQL_INSERT_PLANT_IMAGE,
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
    return _row_to_image(row)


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
) -> uuid.UUID:
    """Persist a botanical identification attempt and its ranked alternatives."""
    return session.execute(
        SQL_INSERT_PLANT_IDENTIFICATION,
        {
            "analysis_id": analysis_id,
            "botanical_species_id": botanical_species_id,
            "provider": provider,
            "confidence_score": confidence_score,
            "alternatives": json.dumps(alternatives),
            "raw_response": json.dumps(raw_response) if raw_response is not None else None,
        },
    ).scalar_one()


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
) -> uuid.UUID:
    """Persist structured 1:1 visual health diagnostic for an analysis."""
    return session.execute(
        SQL_UPSERT_HEALTH_DIAGNOSTIC,
        {
            "analysis_id": analysis_id,
            "general_health": general_health,
            "visible_symptoms": json.dumps(visible_symptoms),
            "possible_diseases": json.dumps(possible_diseases),
            "water_stress_indicators": json.dumps(water_stress_indicators),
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
            "lighting_assessment": lighting_assessment,
            "drainage_assessment": drainage_assessment,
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
) -> uuid.UUID:
    """Record operational provider telemetry (never storing API keys or PII)."""
    return session.execute(
        SQL_INSERT_AI_PROVIDER_LOG,
        {
            "analysis_id": analysis_id,
            "provider": provider,
            "model": model,
            "operation": operation,
            "status": status,
            "latency_ms": max(0, latency_ms),
            "error_category": error_category,
        },
    ).scalar_one()
