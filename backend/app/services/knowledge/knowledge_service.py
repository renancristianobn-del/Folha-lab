"""Species-conditioned scientific knowledge retrieval orchestrator (RAG + cache).

Policy:
- Retrieves species-specific knowledge ONLY when a species candidate is supported (or to compare
  morphological traits during divergence without claiming confirmation).
- Prioritizes verified institutional/scientific sources (Embrapa, EPPO, Kew POWO, GBIF, PubMed).
- Caches results in memory (and in `botanical_knowledge_cache` when migration 0004 is active)
  to avoid redundant external API calls.
- Never invents citations, URLs, or disease/deficiency facts when no sources exist.
"""

from __future__ import annotations

import time
from datetime import UTC, datetime

from app.core.config import Settings
from app.services.knowledge.curated_catalog import (
    build_curated_references,
    lookup_curated_species,
)
from app.services.knowledge.eppo_client import EPPOClient
from app.services.knowledge.pubmed_client import PubMedClient
from app.services.knowledge.schemas import ScientificReference, SpeciesKnowledgeContext

_MEMORY_RAG_CACHE: dict[str, tuple[float, SpeciesKnowledgeContext]] = {}


class BotanicalKnowledgeService:
    """Retrieves and caches verified species-specific botanical and phytosanitary references."""

    def __init__(
        self,
        settings: Settings,
        *,
        pubmed_client: PubMedClient | None = None,
        eppo_client: EPPOClient | None = None,
        enable_live_external: bool = True,
    ) -> None:
        self._settings = settings
        self._pubmed = pubmed_client or PubMedClient(settings)
        self._eppo = eppo_client or EPPOClient(settings)
        self._enable_live_external = enable_live_external and settings.rag_enabled
        self._cache_ttl_seconds = float(settings.rag_cache_ttl_days * 86400)

    def retrieve_for_species(
        self,
        *,
        scientific_name: str | None,
        family: str | None = None,
        gbif_taxon_key: int | None = None,
    ) -> SpeciesKnowledgeContext | None:
        """Retrieve species-conditioned scientific context, returning None if species is unknown."""
        if not scientific_name or not scientific_name.strip():
            return None

        cleaned = " ".join(scientific_name.strip().split())
        cache_key = f"{cleaned.lower()}|{gbif_taxon_key or ''}"
        cached = _MEMORY_RAG_CACHE.get(cache_key)
        if cached is not None and (time.monotonic() - cached[0]) < self._cache_ttl_seconds:
            ctx = cached[1]
            return SpeciesKnowledgeContext(
                scientific_name=ctx.scientific_name,
                family=ctx.family,
                gbif_taxon_key=ctx.gbif_taxon_key,
                morphology_notes=list(ctx.morphology_notes),
                common_diseases=list(ctx.common_diseases),
                common_pests=list(ctx.common_pests),
                nutritional_profiles=dict(ctx.nutritional_profiles),
                cultivation_notes=list(ctx.cultivation_notes),
                references=list(ctx.references),
                cache_hit=True,
                warnings=list(ctx.warnings),
                provider_logs=[],
            )

        references: list[ScientificReference] = []
        warnings: list[str] = []
        provider_logs: list[dict[str, object]] = []
        seen_urls: set[str] = set()

        def _add_ref(ref: ScientificReference) -> None:
            if ref.url not in seen_urls:
                seen_urls.add(ref.url)
                references.append(ref)

        # 1. GBIF Backbone Taxonomic Authority URL (whenever gbif_taxon_key is verified)
        today_iso = datetime.now(UTC).strftime("%Y-%m-%d")
        if gbif_taxon_key is not None and gbif_taxon_key > 0:
            _add_ref(
                ScientificReference(
                    ref_id=f"GBIF-{gbif_taxon_key}",
                    source_name="GBIF Backbone Taxonomy",
                    source_tier="taxonomic_authority",
                    topic="taxonomy",
                    title=f"{cleaned} — Registro Taxonômico GBIF (#{gbif_taxon_key})",
                    url=f"https://www.gbif.org/species/{gbif_taxon_key}",
                    retrieved_at=today_iso,
                    summary="Classificação taxonômica, nome aceito e sinônimos validados via GBIF.",
                )
            )

        # 2. Curated institutional knowledge (Embrapa, EPPO, Kew POWO)
        curated = lookup_curated_species(cleaned)
        morphology_notes: list[str] = []
        common_diseases: list[str] = []
        common_pests: list[str] = []
        nutritional_profiles: dict[str, str] = {}
        cultivation_notes: list[str] = []
        resolved_family = family

        if curated is not None:
            resolved_family = resolved_family or curated.family
            morphology_notes = list(curated.morphology_notes)
            common_diseases = list(curated.common_diseases)
            common_pests = list(curated.common_pests)
            nutritional_profiles = dict(curated.nutritional_profiles)
            cultivation_notes = list(curated.cultivation_notes)
            for ref in build_curated_references(curated):
                _add_ref(ref)

        # 3. Live peer-reviewed literature via NCBI PubMed E-utilities & optional EPPO
        if self._enable_live_external:
            pm_refs, pm_log = self._pubmed.search_species_literature(cleaned, max_results=3)
            provider_logs.append(pm_log)
            for ref in pm_refs:
                _add_ref(ref)
            if pm_log.get("status") != "success":
                warnings.append(
                    "Consulta externa ao PubMed temporariamente indisponível nesta análise."
                )

            eppo_refs, eppo_log = self._eppo.fetch_species_reference(cleaned)
            if eppo_log is not None:
                provider_logs.append(eppo_log)
            for ref in eppo_refs:
                _add_ref(ref)

        if not references:
            warnings.append(
                f"Nenhuma referência científica verificada foi recuperada para {cleaned} nesta "
                "consulta. A ausência de referências não significa ausência de doenças ou pragas."
            )

        context = SpeciesKnowledgeContext(
            scientific_name=cleaned,
            family=resolved_family,
            gbif_taxon_key=gbif_taxon_key,
            morphology_notes=morphology_notes,
            common_diseases=common_diseases,
            common_pests=common_pests,
            nutritional_profiles=nutritional_profiles,
            cultivation_notes=cultivation_notes,
            references=references,
            cache_hit=False,
            warnings=warnings,
            provider_logs=provider_logs,
        )
        _MEMORY_RAG_CACHE[cache_key] = (time.monotonic(), context)
        return context
