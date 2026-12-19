"""GBIF Backbone Taxonomy HTTP client for scientific name validation, synonyms, and vernaculars.

GBIF is a taxonomic authority (not a visual classifier). Used to:
- Validate accepted scientific nomenclature and higher taxonomy (family, genus, rank).
- Fetch taxonomic synonyms (`/v1/species/{usageKey}/synonyms`) to avoid false divergence.
- Fetch vernacular/common names (`/v1/species/{usageKey}/vernacularNames`) to cross-check
  user-declared plant hypotheses responsibly.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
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

_CACHE_TTL_SECONDS = 3600.0
_GBIF_CACHE: dict[tuple[str, bool], tuple[float, TaxonomicEnrichmentResult]] = {}


@dataclass(frozen=True)
class TaxonomicEnrichmentResult:
    """Normalized taxonomic metadata returned by GBIF."""

    provider: str
    status: str  # success | error | timeout | rate_limited
    latency_ms: int
    matched: bool = False
    scientific_name: str | None = None
    accepted_scientific_name: str | None = None
    taxonomic_status: str | None = None
    is_synonym: bool = False
    family: str | None = None
    genus: str | None = None
    taxonomic_rank: str = "species"
    gbif_taxon_key: int | None = None
    synonyms: list[str] = field(default_factory=list)
    vernacular_names: list[str] = field(default_factory=list)
    error_category: str | None = None


class TaxonomicEnrichmentProvider(Protocol):
    """Contract allowing taxonomic enrichment providers to be swapped or mocked."""

    def match_species(
        self,
        scientific_name: str,
        *,
        include_details: bool = False,
    ) -> TaxonomicEnrichmentResult:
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

    def _fetch_synonyms(self, client: httpx.Client, usage_key: int) -> list[str]:
        try:
            resp = client.get(
                f"{self._base_url}/species/{usage_key}/synonyms",
                params={"limit": 15},
            )
            if resp.status_code != 200:
                return []
            payload = resp.json()
        except (httpx.HTTPError, ValueError):
            return []

        results = payload.get("results") or []
        names: list[str] = []
        seen: set[str] = set()
        for item in results:
            name = str(item.get("canonicalName") or item.get("scientificName") or "").strip()
            low = name.lower()
            if name and low not in seen:
                seen.add(low)
                names.append(name)
        return names[:15]

    def _fetch_vernacular_names(self, client: httpx.Client, usage_key: int) -> list[str]:
        try:
            resp = client.get(
                f"{self._base_url}/species/{usage_key}/vernacularNames",
                params={"limit": 30},
            )
            if resp.status_code != 200:
                return []
            payload = resp.json()
        except (httpx.HTTPError, ValueError):
            return []

        results = payload.get("results") or []
        prioritized: list[str] = []
        fallback: list[str] = []
        seen: set[str] = set()
        for item in results:
            vname = str(item.get("vernacularName") or "").strip()
            if not vname:
                continue
            low = vname.lower()
            if low in seen:
                continue
            seen.add(low)
            lang = str(item.get("language") or "").strip().lower()
            if lang in ("por", "pt", "pt-br", "eng", "en", "spa", "es"):
                prioritized.append(vname)
            else:
                fallback.append(vname)
        return (prioritized + fallback)[:20]

    def match_species(
        self,
        scientific_name: str,
        *,
        include_details: bool = False,
    ) -> TaxonomicEnrichmentResult:
        cleaned = scientific_name.strip()
        if not cleaned:
            return TaxonomicEnrichmentResult(
                provider="gbif",
                status="error",
                latency_ms=0,
                matched=False,
                error_category="empty_query",
            )

        cache_key = (cleaned.lower(), include_details)
        if self._http_client is None:
            cached = _GBIF_CACHE.get(cache_key)
            if cached is not None and (time.monotonic() - cached[0]) < _CACHE_TTL_SECONDS:
                return cached[1]

        endpoint = f"{self._base_url}/species/match"
        started = time.perf_counter()

        client = self._http_client or httpx.Client(timeout=self._timeout)
        should_close = self._http_client is None
        try:
            try:
                response = client.get(
                    endpoint,
                    params={"name": cleaned, "kingdom": "Plantae"},
                )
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
                result = TaxonomicEnrichmentResult(
                    provider="gbif",
                    status="success",
                    latency_ms=elapsed,
                    matched=False,
                )
                if self._http_client is None:
                    _GBIF_CACHE[cache_key] = (time.monotonic(), result)
                return result

            raw_rank = str(payload.get("rank") or "species").strip().lower()
            rank = raw_rank if raw_rank in VALID_TAXONOMIC_RANKS else "unknown"
            usage_key = payload.get("usageKey")
            accepted_key = payload.get("acceptedUsageKey") or payload.get("speciesKey")
            taxon_key = int(usage_key) if isinstance(usage_key, int) and usage_key > 0 else None
            detail_key = (
                int(accepted_key)
                if isinstance(accepted_key, int) and accepted_key > 0
                else taxon_key
            )
            canonical = (
                payload.get("canonicalName")
                or payload.get("species")
                or payload.get("scientificName")
                or cleaned
            )
            accepted_name = str(payload.get("species") or canonical).strip()
            taxonomic_status = (
                str(payload.get("status")).strip().upper() if payload.get("status") else None
            )
            is_synonym = bool(payload.get("synonym", False))

            synonyms: list[str] = []
            vernacular_names: list[str] = []
            if include_details and detail_key is not None:
                synonyms = self._fetch_synonyms(client, detail_key)
                vernacular_names = self._fetch_vernacular_names(client, detail_key)

            elapsed = int((time.perf_counter() - started) * 1000)
            result = TaxonomicEnrichmentResult(
                provider="gbif",
                status="success",
                latency_ms=elapsed,
                matched=True,
                scientific_name=str(canonical).strip(),
                accepted_scientific_name=accepted_name,
                taxonomic_status=taxonomic_status,
                is_synonym=is_synonym,
                family=(str(payload["family"]).strip() if payload.get("family") else None),
                genus=(str(payload["genus"]).strip() if payload.get("genus") else None),
                taxonomic_rank=rank,
                gbif_taxon_key=taxon_key,
                synonyms=synonyms,
                vernacular_names=vernacular_names,
            )
            if self._http_client is None:
                _GBIF_CACHE[cache_key] = (time.monotonic(), result)
            return result
        finally:
            if should_close:
                client.close()
