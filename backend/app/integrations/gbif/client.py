"""GBIF Backbone Taxonomy HTTP client for scientific name normalization and enrichment."""

import time
from dataclasses import dataclass
from typing import Protocol

import httpx

from app.core.config import Settings

VALID_TAXONOMIC_RANKS = frozenset(
    {
        "kingdom",
        "phylum",
        "class",
        "order",
        "family",
        "genus",
        "species",
        "subspecies",
        "variety",
        "cultivar",
        "unknown",
    }
)


@dataclass(frozen=True)
class TaxonomicEnrichmentResult:
    """Normalized taxonomic metadata returned by GBIF."""

    provider: str
    status: str  # success | error | timeout | rate_limited
    latency_ms: int
    matched: bool = False
    scientific_name: str | None = None
    family: str | None = None
    genus: str | None = None
    taxonomic_rank: str = "species"
    gbif_taxon_key: int | None = None
    error_category: str | None = None


class TaxonomicEnrichmentProvider(Protocol):
    """Contract allowing taxonomic enrichment providers to be swapped or mocked."""

    def match_species(self, scientific_name: str) -> TaxonomicEnrichmentResult:
        """Query taxonomic backbone for a scientific name."""


class GBIFClient:
    """Concrete GBIF Species Match v1 REST client (public API, no key required)."""

    def __init__(
        self,
        settings: Settings,
        *,
        http_client: httpx.Client | None = None,
    ) -> None:
        self._base_url = settings.gbif_base_url.rstrip("/")
        self._timeout = settings.botanical_http_timeout_seconds
        self._http_client = http_client

    def match_species(self, scientific_name: str) -> TaxonomicEnrichmentResult:
        cleaned = scientific_name.strip()
        if not cleaned:
            return TaxonomicEnrichmentResult(
                provider="gbif",
                status="error",
                latency_ms=0,
                matched=False,
                error_category="empty_query",
            )

        endpoint = f"{self._base_url}/species/match"
        started = time.perf_counter()

        try:
            client = self._http_client or httpx.Client(timeout=self._timeout)
            should_close = self._http_client is None
            try:
                response = client.get(
                    endpoint,
                    params={"name": cleaned, "kingdom": "Plantae"},
                )
            finally:
                if should_close:
                    client.close()
        except httpx.TimeoutException:
            elapsed = int((time.perf_counter() - started) * 1000)
            return TaxonomicEnrichmentResult(
                provider="gbif",
                status="timeout",
                latency_ms=elapsed,
                matched=False,
                error_category="timeout",
            )
        except httpx.HTTPError:
            elapsed = int((time.perf_counter() - started) * 1000)
            return TaxonomicEnrichmentResult(
                provider="gbif",
                status="error",
                latency_ms=elapsed,
                matched=False,
                error_category="network_error",
            )

        elapsed = int((time.perf_counter() - started) * 1000)

        if response.status_code == 429:
            return TaxonomicEnrichmentResult(
                provider="gbif",
                status="rate_limited",
                latency_ms=elapsed,
                matched=False,
                error_category="rate_limited",
            )

        if response.status_code >= 400:
            return TaxonomicEnrichmentResult(
                provider="gbif",
                status="error",
                latency_ms=elapsed,
                matched=False,
                error_category=f"http_{response.status_code}",
            )

        try:
            payload = response.json()
        except ValueError:
            return TaxonomicEnrichmentResult(
                provider="gbif",
                status="error",
                latency_ms=elapsed,
                matched=False,
                error_category="invalid_json",
            )

        match_type = str(payload.get("matchType") or "NONE").upper()
        if match_type == "NONE":
            return TaxonomicEnrichmentResult(
                provider="gbif",
                status="success",
                latency_ms=elapsed,
                matched=False,
            )

        raw_rank = str(payload.get("rank") or "species").strip().lower()
        rank = raw_rank if raw_rank in VALID_TAXONOMIC_RANKS else "unknown"
        usage_key = payload.get("usageKey")
        taxon_key = int(usage_key) if isinstance(usage_key, int) and usage_key > 0 else None
        canonical = (
            payload.get("canonicalName")
            or payload.get("species")
            or payload.get("scientificName")
            or cleaned
        )

        return TaxonomicEnrichmentResult(
            provider="gbif",
            status="success",
            latency_ms=elapsed,
            matched=True,
            scientific_name=str(canonical).strip(),
            family=(str(payload["family"]).strip() if payload.get("family") else None),
            genus=(str(payload["genus"]).strip() if payload.get("genus") else None),
            taxonomic_rank=rank,
            gbif_taxon_key=taxon_key,
        )
