"""Botanical identification orchestration service (Pl@ntNet multi-image + GBIF + reconciliation).

Enforces scientific rigor:
- Never fabricates scientific names, taxonomic metadata, or confidence scores.
- Runs independent visual identification before comparing against optional user-declared species.
- Uses GBIF (accepted name, synonyms, vernacular names) for taxonomic validation.
- Reconciles visual scores, top-1/top-2 margin, image quality, and user hypothesis.
- Returns explicit inconclusive status whenever confidence or photographic evidence is insufficient
  or when a taxonomic divergence prevents safe confirmation.
- Logs every external provider invocation in `ai_provider_logs` (without secrets).
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.integrations.gbif.client import (
    GBIFClient,
    TaxonomicEnrichmentProvider,
    TaxonomicEnrichmentResult,
)
from app.integrations.plantnet.client import (
    BotanicalCandidate,
    BotanicalIdentificationProvider,
    PlantNetClient,
)
from app.repositories import botanical_repository
from app.services.botanical.reconciliation_service import (
    TaxonomicReconciliationReport,
    UserPlantHypothesis,
    reconcile_identifications,
    resolve_common_name_hint,
)
from app.services.image_processing.quality import ImageQualityReport


@dataclass(frozen=True)
class ConsolidatedIdentification:
    """Consolidated outcome persisted to `plant_analyses` and `plant_identifications`."""

    is_conclusive: bool
    status: str  # completed | inconclusive
    botanical_species_id: uuid.UUID | None
    scientific_name: str | None
    common_name: str | None
    family: str | None
    genus: str | None
    taxonomic_rank: str | None
    gbif_taxon_key: int | None
    confidence_score: Decimal | None
    alternatives: list[dict[str, Any]]
    notice: str
    divergence_detected: bool = False
    reconciliation: TaxonomicReconciliationReport | None = None
    synonyms: list[str] = field(default_factory=list)
    vernacular_names: list[str] = field(default_factory=list)
    identification_id: uuid.UUID | None = None
    raw_candidates: list[BotanicalCandidate] = field(default_factory=list)
    top_gbif: TaxonomicEnrichmentResult | None = None
    user_gbif: TaxonomicEnrichmentResult | None = None


def _serialize_candidates(candidates: list[BotanicalCandidate]) -> list[dict[str, Any]]:
    return [
        {
            "scientific_name": c.scientific_name,
            "common_name": c.common_name,
            "family": c.family,
            "genus": c.genus,
            "confidence_score": round(c.confidence_score, 4),
        }
        for c in candidates
    ]


class BotanicalIdentificationService:
    """Coordinates provider calls, GBIF taxonomy, reconciliation, and persistence."""

    def __init__(
        self,
        settings: Settings,
        *,
        identification_provider: BotanicalIdentificationProvider | None = None,
        taxonomic_provider: TaxonomicEnrichmentProvider | None = None,
    ) -> None:
        self._settings = settings
        self._identification_provider = identification_provider or PlantNetClient(settings)
        self._taxonomic_provider = taxonomic_provider or GBIFClient(settings)

    def _query_gbif_safe(
        self,
        scientific_name: str,
        *,
        include_details: bool = True,
    ) -> TaxonomicEnrichmentResult:
        try:
            return self._taxonomic_provider.match_species(
                scientific_name,
                include_details=include_details,
            )
        except TypeError:
            # Backward compatibility for simple test doubles without `include_details` kwarg
            return self._taxonomic_provider.match_species(scientific_name)

    def run_identification(
        self,
        db: Session,
        *,
        analysis_id: uuid.UUID,
        image_bytes: bytes,
        mime_type: str,
        image_type: str,
        overview_image_bytes: bytes | None = None,
        overview_mime_type: str | None = None,
        detail_quality: ImageQualityReport | None = None,
        overview_quality: ImageQualityReport | None = None,
        user_hypothesis: UserPlantHypothesis | None = None,
    ) -> ConsolidatedIdentification:
        """Identify species independently from 1 or 2 photos, enrich via GBIF, and reconcile."""
        dual_photo = overview_image_bytes is not None and overview_mime_type is not None

        if dual_photo and hasattr(self._identification_provider, "identify_many"):
            provider_result = self._identification_provider.identify_many(
                [
                    (image_bytes, mime_type, image_type),
                    (overview_image_bytes, overview_mime_type, "whole_plant"),
                ]
            )
        else:
            provider_result = self._identification_provider.identify(
                image_bytes=image_bytes,
                mime_type=mime_type,
                image_type=image_type,
            )

        # Always persist operational telemetry (without secrets/PII)
        botanical_repository.insert_ai_provider_log(
            db,
            analysis_id=analysis_id,
            provider="plantnet",
            model=f"plantnet-v2:{self._settings.plantnet_project}",
            operation="botanical_identification",
            status=provider_result.status,
            latency_ms=provider_result.latency_ms,
            error_category=provider_result.error_category,
        )

        # Independently resolve user's optional hypothesis via GBIF (for fair taxonomic comparison)
        user_gbif: TaxonomicEnrichmentResult | None = None
        if user_hypothesis and user_hypothesis.is_provided:
            query_name = (
                user_hypothesis.scientific_name.strip()
                if user_hypothesis.scientific_name and user_hypothesis.scientific_name.strip()
                else resolve_common_name_hint(user_hypothesis.common_name)
            )
            if query_name:
                user_gbif = self._query_gbif_safe(query_name, include_details=False)

        if provider_result.status != "success" or not provider_result.candidates:
            reconciliation = reconcile_identifications(
                candidates=[],
                top_gbif=None,
                user_hypothesis=user_hypothesis,
                user_gbif=user_gbif,
                detail_quality=detail_quality,
                overview_quality=overview_quality,
                min_confidence=self._settings.botanical_min_confidence,
                high_confidence_threshold=self._settings.botanical_high_confidence_threshold,
                min_margin=self._settings.botanical_min_margin,
                dual_photo_provided=dual_photo,
            )
            notice = (
                "Identificação botânica não conclusiva: provedor Pl@ntNet não configurado "
                "neste ambiente (defina PLANTNET_API_KEY)."
                if provider_result.error_category == "provider_unconfigured"
                else reconciliation.summary_notice
            )
            botanical_repository.insert_plant_identification(
                db,
                analysis_id=analysis_id,
                botanical_species_id=None,
                provider="plantnet",
                confidence_score=Decimal("0.0000"),
                alternatives=[],
                raw_response=provider_result.sanitized_response,
                reconciliation_report=reconciliation.to_dict(),
            )
            return ConsolidatedIdentification(
                is_conclusive=False,
                status="inconclusive",
                botanical_species_id=None,
                scientific_name=None,
                common_name=None,
                family=None,
                genus=None,
                taxonomic_rank=None,
                gbif_taxon_key=None,
                confidence_score=None,
                alternatives=[],
                notice=notice,
                divergence_detected=False,
                reconciliation=reconciliation,
            )

        top = provider_result.candidates[0]
        top_score_dec = Decimal(f"{top.confidence_score:.4f}")

        # Query GBIF for the top candidate whenever above minimal threshold or user declared a name
        top_gbif: TaxonomicEnrichmentResult | None = None
        if top.confidence_score >= self._settings.botanical_min_confidence or (
            user_hypothesis and user_hypothesis.is_provided
        ):
            top_gbif = self._query_gbif_safe(top.scientific_name, include_details=True)
            botanical_repository.insert_ai_provider_log(
                db,
                analysis_id=analysis_id,
                provider="gbif",
                model="gbif-species-match-v1",
                operation="taxonomic_enrichment",
                status=top_gbif.status,
                latency_ms=top_gbif.latency_ms,
                error_category=top_gbif.error_category,
            )

        reconciliation = reconcile_identifications(
            candidates=provider_result.candidates,
            top_gbif=top_gbif,
            user_hypothesis=user_hypothesis,
            user_gbif=user_gbif,
            detail_quality=detail_quality,
            overview_quality=overview_quality,
            min_confidence=self._settings.botanical_min_confidence,
            high_confidence_threshold=self._settings.botanical_high_confidence_threshold,
            min_margin=self._settings.botanical_min_margin,
            dual_photo_provided=dual_photo,
        )

        if reconciliation.status == "inconclusive":
            all_candidates_payload = _serialize_candidates(provider_result.candidates[:5])
            ident_id = botanical_repository.insert_plant_identification(
                db,
                analysis_id=analysis_id,
                botanical_species_id=None,
                provider="consolidated" if (top_gbif and top_gbif.matched) else "plantnet",
                confidence_score=top_score_dec,
                alternatives=all_candidates_payload,
                raw_response=provider_result.sanitized_response,
                reconciliation_report=reconciliation.to_dict(),
            )
            return ConsolidatedIdentification(
                is_conclusive=False,
                status="inconclusive",
                botanical_species_id=None,
                scientific_name=None,
                common_name=None,
                family=None,
                genus=None,
                taxonomic_rank=None,
                gbif_taxon_key=None,
                confidence_score=top_score_dec,
                alternatives=all_candidates_payload,
                notice=reconciliation.summary_notice,
                divergence_detected=reconciliation.divergence_detected,
                reconciliation=reconciliation,
                synonyms=list(top_gbif.synonyms) if top_gbif else [],
                vernacular_names=list(top_gbif.vernacular_names) if top_gbif else [],
                identification_id=ident_id,
                raw_candidates=list(provider_result.candidates),
                top_gbif=top_gbif,
                user_gbif=user_gbif,
            )

        alternatives_payload = _serialize_candidates(provider_result.candidates[1:5])
        gbif_matched = bool(top_gbif and top_gbif.matched)
        scientific_name = (
            top_gbif.scientific_name
            if gbif_matched and top_gbif and top_gbif.scientific_name
            else top.scientific_name
        )
        family = (top_gbif.family if gbif_matched and top_gbif else None) or top.family
        genus = (top_gbif.genus if gbif_matched and top_gbif else None) or top.genus
        taxonomic_rank = (
            top_gbif.taxonomic_rank if gbif_matched and top_gbif else "species"
        )
        gbif_taxon_key = top_gbif.gbif_taxon_key if gbif_matched and top_gbif else None

        species_row = botanical_repository.upsert_botanical_species(
            db,
            scientific_name=scientific_name,
            common_name=top.common_name,
            family=family,
            genus=genus,
            taxonomic_rank=taxonomic_rank,
            gbif_taxon_key=gbif_taxon_key,
            plantnet_reference=top.plantnet_reference,
        )

        provider_label = "consolidated" if gbif_matched else "plantnet"
        ident_id = botanical_repository.insert_plant_identification(
            db,
            analysis_id=analysis_id,
            botanical_species_id=species_row.id,
            provider=provider_label,
            confidence_score=top_score_dec,
            alternatives=alternatives_payload,
            raw_response=provider_result.sanitized_response,
            reconciliation_report=reconciliation.to_dict(),
        )

        return ConsolidatedIdentification(
            is_conclusive=True,
            status="completed",
            botanical_species_id=species_row.id,
            scientific_name=species_row.scientific_name,
            common_name=species_row.common_name,
            family=species_row.family,
            genus=species_row.genus,
            taxonomic_rank=species_row.taxonomic_rank,
            gbif_taxon_key=species_row.gbif_taxon_key,
            confidence_score=top_score_dec,
            alternatives=alternatives_payload,
            notice=reconciliation.summary_notice,
            divergence_detected=reconciliation.divergence_detected,
            reconciliation=reconciliation,
            synonyms=list(top_gbif.synonyms) if top_gbif else [],
            vernacular_names=list(top_gbif.vernacular_names) if top_gbif else [],
            identification_id=ident_id,
            raw_candidates=list(provider_result.candidates),
            top_gbif=top_gbif,
            user_gbif=user_gbif,
        )
