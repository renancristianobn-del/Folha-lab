"""Optional EPPO Global Database REST client for host-pest/pathogen lookup.

Activates only when `EPPO_API_TOKEN` is configured; degrades gracefully otherwise
without blocking or inventing phytosanitary records.
"""

from __future__ import annotations

import time
from datetime import UTC, datetime

import httpx

from app.core.config import Settings
from app.services.knowledge.schemas import ScientificReference


class EPPOClient:
    """Optional EPPO REST API client for host taxon codes and associated pests."""

    def __init__(
        self,
        settings: Settings,
        *,
        http_client: httpx.Client | None = None,
    ) -> None:
        self._base_url = settings.eppo_base_url.rstrip("/")
        self._token = (settings.eppo_api_token or "").strip() or None
        self._timeout = settings.rag_http_timeout_seconds
        self._http_client = http_client

    @property
    def is_configured(self) -> bool:
        return bool(self._token)

    def fetch_species_reference(
        self,
        scientific_name: str,
    ) -> tuple[list[ScientificReference], dict[str, object] | None]:
        if not self._token or not scientific_name.strip():
            return [], None

        started = time.perf_counter()
        client = self._http_client or httpx.Client(timeout=self._timeout)
        should_close = self._http_client is None
        try:
            try:
                resp = client.get(
                    f"{self._base_url}/tools/search",
                    params={
                        "authtoken": self._token,
                        "kw": scientific_name.strip(),
                        "searchfor": 1,
                        "searchmode": 3,
                    },
                )
            except httpx.TimeoutException:
                return [], self._log("timeout", started, "timeout")
            except httpx.HTTPError:
                return [], self._log("error", started, "network_error")

            if resp.status_code == 429:
                return [], self._log("rate_limited", started, "rate_limited")
            if resp.status_code >= 400:
                return [], self._log("error", started, f"http_{resp.status_code}")

            try:
                rows = resp.json()
            except ValueError:
                return [], self._log("error", started, "invalid_json")

            if not isinstance(rows, list) or not rows:
                return [], self._log("success", started, None)

            first = rows[0] if isinstance(rows[0], dict) else None
            eppo_code = str(first.get("eppocode") or "").strip().upper() if first else ""
            fullname = (
                str(first.get("fullname") or scientific_name).strip() if first else scientific_name
            )
            if not eppo_code:
                return [], self._log("success", started, None)

            today_iso = datetime.now(UTC).strftime("%Y-%m-%d")
            ref = ScientificReference(
                ref_id=f"EPPO-{eppo_code}",
                source_name="EPPO Global Database",
                source_tier="taxonomic_authority",
                topic="diseases",
                title=f"{fullname} ({eppo_code}) — Registro Fitossanitário EPPO",
                url=f"https://gd.eppo.int/taxon/{eppo_code}",
                retrieved_at=today_iso,
                summary=(
                    "Código oficial EPPO e catálogo de organismos associados "
                    "à espécie hospedeira."
                ),
            )
            return [ref], self._log("success", started, None)
        finally:
            if should_close:
                client.close()

    @staticmethod
    def _log(status: str, started: float, error_category: str | None) -> dict[str, object]:
        return {
            "provider": "eppo",
            "model": "eppo-rest-v1",
            "operation": "knowledge_retrieval",
            "status": status,
            "latency_ms": int((time.perf_counter() - started) * 1000),
            "error_category": error_category,
        }
