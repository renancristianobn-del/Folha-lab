"""Botanical identification orchestration service (Pl@ntNet + GBIF consolidation).

Enforces scientific rigor:
- Never fabricates scientific names, taxonomic metadata, or confidence scores.
- Returns explicit inconclusive status whenever confidence is below threshold or
  the external identification provider is unconfigured/unavailable.
- Logs every external provider invocation in `ai_provider_logs` (without secrets).
"""

import uuid
from dataclasses import dataclass
from decimal import Decimal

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
    alternatives: list[dict]
    notice: str


def _serialize_candidates(candidates: list[BotanicalCandidate]) -> list[dict]:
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
    """Coordinates provider calls, confidence gating, GBIF enrichment, and persistence."""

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

    def run_identification(
        self,
        db: Session,
        *,
        analysis_id: uuid.UUID,
        image_bytes: bytes,
        mime_type: str,
        image_type: str,
    ) -> ConsolidatedIdentification:
        """Identify plant species from a normalized photo and persist results/telemetry."""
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

        if provider_result.status != "success" or not provider_result.candidates:
            notice = (
                "Identificacao botanica nao conclusiva: provedor Pl@ntNet nao configurado "
                "neste ambiente (defina PLANTNET_API_KEY)."
                if provider_result.error_category == "provider_unconfigured"
                else (
                    "Nao foi possivel identificar a especie com seguranca a partir "
                    "desta fotografia. Envie uma imagem nitida das folhas ou flores."
                )
            )
            botanical_repository.insert_plant_identification(
                db,
                analysis_id=analysis_id,
                botanical_species_id=None,
                provider="plantnet",
                confidence_score=Decimal("0.0000"),
                alternatives=[],
                raw_response=provider_result.sanitized_response,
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
            )

        top = provider_result.candidates[0]
        alternatives_payload = _serialize_candidates(provider_result.candidates[1:5])
        top_score_dec = Decimal(f"{top.confidence_score:.4f}")

        if top.confidence_score < self._settings.botanical_min_confidence:
            all_candidates_payload = _serialize_candidates(provider_result.candidates[:5])
            botanical_repository.insert_plant_identification(
                db,
                analysis_id=analysis_id,
                botanical_species_id=None,
                provider="plantnet",
                confidence_score=top_score_dec,
                alternatives=all_candidates_payload,
                raw_response=provider_result.sanitized_response,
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
                notice=(
                    "Confianca insuficiente para confirmar a especie com seguranca. "
                    "As candidatas abaixo sao apenas sugestoes preliminares."
                ),
            )

        # Enrich taxonomy via GBIF Backbone API
        gbif_result: TaxonomicEnrichmentResult = self._taxonomic_provider.match_species(
            top.scientific_name
        )
        botanical_repository.insert_ai_provider_log(
            db,
            analysis_id=analysis_id,
            provider="gbif",
            model="gbif-species-match-v1",
            operation="taxonomic_enrichment",
            status=gbif_result.status,
            latency_ms=gbif_result.latency_ms,
            error_category=gbif_result.error_category,
        )

        scientific_name = (
            gbif_result.scientific_name
            if gbif_result.matched and gbif_result.scientific_name
            else top.scientific_name
        )
        family = (gbif_result.family if gbif_result.matched else None) or top.family
        genus = (gbif_result.genus if gbif_result.matched else None) or top.genus
        taxonomic_rank = gbif_result.taxonomic_rank if gbif_result.matched else "species"
        gbif_taxon_key = gbif_result.gbif_taxon_key if gbif_result.matched else None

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

        provider_label = "consolidated" if gbif_result.matched else "plantnet"
        botanical_repository.insert_plant_identification(
            db,
            analysis_id=analysis_id,
            botanical_species_id=species_row.id,
            provider=provider_label,
            confidence_score=top_score_dec,
            alternatives=alternatives_payload,
            raw_response=provider_result.sanitized_response,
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
            notice=(
                "Identificacao provavel consolidada via Pl@ntNet e GBIF. "
                "A pontuacao representa probabilidade visual, nao certeza botanica absoluta."
            ),
        )
