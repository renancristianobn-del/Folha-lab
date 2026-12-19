"""Pl@ntNet HTTP client implementing the decoupled botanical identification contract.

Never logs API keys, never invents species or scores, and classifies operational
failures (unconfigured, timeout, rate_limited, http_error, network_error) cleanly
so latency and status can be persisted in `ai_provider_logs`.
"""

import time
from dataclasses import dataclass, field
from typing import Any, Protocol

import httpx

from app.core.config import Settings

PLANTNET_ORGAN_MAP: dict[str, str] = {
    "leaf": "leaf",
    "flower": "flower",
    "fruit": "fruit",
    "stem": "bark",
    "whole_plant": "auto",
    "soil": "auto",
    "environment": "auto",
    "other": "auto",
}


@dataclass(frozen=True)
class BotanicalCandidate:
    """Normalized candidate species returned by a botanical identification provider."""

    scientific_name: str
    common_name: str | None
    family: str | None
    genus: str | None
    confidence_score: float
    plantnet_reference: str | None = None


@dataclass(frozen=True)
class IdentificationProviderResult:
    """Structured result of a botanical identification provider invocation."""

    provider: str
    status: str  # success | error | timeout | rate_limited
    latency_ms: int
    candidates: list[BotanicalCandidate] = field(default_factory=list)
    error_category: str | None = None
    sanitized_response: dict[str, Any] | None = None


class BotanicalIdentificationProvider(Protocol):
    """Contract allowing Pl@ntNet to be replaced or mocked cleanly."""

    def identify(
        self,
        *,
        image_bytes: bytes,
        mime_type: str,
        image_type: str,
    ) -> IdentificationProviderResult:
        """Return normalized candidate species with confidence scores for a single image."""

    def identify_many(
        self,
        images: list[tuple[bytes, str, str]],
    ) -> IdentificationProviderResult:
        """Return normalized candidate species using multiple photos of the same plant."""


class PlantNetClient:
    """Concrete Pl@ntNet v2 REST client."""

    def __init__(
        self,
        settings: Settings,
        *,
        http_client: httpx.Client | None = None,
    ) -> None:
        self._api_key = (settings.plantnet_api_key or "").strip()
        self._base_url = settings.plantnet_base_url.rstrip("/")
        self._project = settings.plantnet_project.strip() or "all"
        self._timeout = settings.botanical_http_timeout_seconds
        self._http_client = http_client

    def identify(
        self,
        *,
        image_bytes: bytes,
        mime_type: str,
        image_type: str,
    ) -> IdentificationProviderResult:
        return self.identify_many([(image_bytes, mime_type, image_type)])

    def identify_many(
        self,
        images: list[tuple[bytes, str, str]],
    ) -> IdentificationProviderResult:
        """Identify a plant using 1..5 photographs of the same individual (Pl@ntNet v2)."""
        if not self._api_key:
            return IdentificationProviderResult(
                provider="plantnet",
                status="error",
                latency_ms=0,
                candidates=[],
                error_category="provider_unconfigured",
            )

        if not images:
            return IdentificationProviderResult(
                provider="plantnet",
                status="error",
                latency_ms=0,
                candidates=[],
                error_category="empty_images",
            )

        bounded_images = images[:5]
        multipart_files = [
            ("images", (f"plant_{idx + 1}.jpg", img_bytes, mime))
            for idx, (img_bytes, mime, _) in enumerate(bounded_images)
        ]
        organs_payload = {
            "organs": [
                PLANTNET_ORGAN_MAP.get(img_type, "auto")
                for _, _, img_type in bounded_images
            ]
        }
        endpoint = f"{self._base_url}/identify/{self._project}"
        started = time.perf_counter()

        try:
            client = self._http_client or httpx.Client(timeout=self._timeout)
            should_close = self._http_client is None
            try:
                response = client.post(
                    endpoint,
                    params={"api-key": self._api_key, "lang": "pt"},
                    files=multipart_files,
                    data=organs_payload,
                )
            finally:
                if should_close:
                    client.close()
        except httpx.TimeoutException:
            elapsed = int((time.perf_counter() - started) * 1000)
            return IdentificationProviderResult(
                provider="plantnet",
                status="timeout",
                latency_ms=elapsed,
                candidates=[],
                error_category="timeout",
            )
        except httpx.HTTPError:
            elapsed = int((time.perf_counter() - started) * 1000)
            return IdentificationProviderResult(
                provider="plantnet",
                status="error",
                latency_ms=elapsed,
                candidates=[],
                error_category="network_error",
            )

        elapsed = int((time.perf_counter() - started) * 1000)

        if response.status_code == 429:
            return IdentificationProviderResult(
                provider="plantnet",
                status="rate_limited",
                latency_ms=elapsed,
                candidates=[],
                error_category="rate_limited",
            )

        if response.status_code == 404:
            # Pl@ntNet returns 404 when no species matches the photo
            return IdentificationProviderResult(
                provider="plantnet",
                status="success",
                latency_ms=elapsed,
                candidates=[],
                sanitized_response={"matched": False, "results_count": 0},
            )

        if response.status_code >= 400:
            category = (
                "auth_error"
                if response.status_code in (401, 403)
                else f"http_{response.status_code}"
            )
            return IdentificationProviderResult(
                provider="plantnet",
                status="error",
                latency_ms=elapsed,
                candidates=[],
                error_category=category,
            )

        try:
            payload = response.json()
        except ValueError:
            return IdentificationProviderResult(
                provider="plantnet",
                status="error",
                latency_ms=elapsed,
                candidates=[],
                error_category="invalid_json",
            )

        raw_results = payload.get("results") or []
        candidates: list[BotanicalCandidate] = []
        for item in raw_results[:5]:
            species_info = item.get("species") or {}
            sci_name = (
                species_info.get("scientificNameWithoutAuthor")
                or species_info.get("scientificName")
                or ""
            ).strip()
            if not sci_name:
                continue

            raw_score = item.get("score")
            try:
                score = max(0.0, min(1.0, float(raw_score)))
            except (TypeError, ValueError):
                continue

            common_names = species_info.get("commonNames") or []
            common_name = str(common_names[0]).strip() if common_names else None
            family_obj = species_info.get("family") or {}
            genus_obj = species_info.get("genus") or {}
            family = (family_obj.get("scientificNameWithoutAuthor") or "").strip() or None
            genus = (genus_obj.get("scientificNameWithoutAuthor") or "").strip() or None
            gbif_id = (item.get("gbif") or {}).get("id")

            candidates.append(
                BotanicalCandidate(
                    scientific_name=sci_name,
                    common_name=common_name,
                    family=family,
                    genus=genus,
                    confidence_score=round(score, 4),
                    plantnet_reference=f"gbif:{gbif_id}" if gbif_id else None,
                )
            )

        candidates.sort(key=lambda c: c.confidence_score, reverse=True)
        sanitized = {
            "version": payload.get("version"),
            "language": payload.get("language"),
            "best_match": payload.get("bestMatch"),
            "results_count": len(raw_results),
        }

        return IdentificationProviderResult(
            provider="plantnet",
            status="success",
            latency_ms=elapsed,
            candidates=candidates,
            sanitized_response=sanitized,
        )
