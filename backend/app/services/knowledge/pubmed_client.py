"""NCBI PubMed E-utilities client for species-specific peer-reviewed botanical literature.

Uses official public E-utilities endpoints (`esearch.fcgi` + `esummary.fcgi`), never fabricates
PMIDs, titles, or URLs, and degrades gracefully on timeout or rate-limit errors.
"""

from __future__ import annotations

import time
from datetime import UTC, datetime

import httpx

from app.core.config import Settings
from app.services.knowledge.schemas import ScientificReference


class PubMedClient:
    """Read-only NCBI PubMed E-utilities retriever for plant pathology and nutrition."""

    def __init__(
        self,
        settings: Settings,
        *,
        http_client: httpx.Client | None = None,
    ) -> None:
        self._base_url = settings.pubmed_base_url.rstrip("/")
        self._api_key = (settings.ncbi_api_key or "").strip() or None
        self._timeout = settings.rag_http_timeout_seconds
        self._http_client = http_client

    def search_species_literature(
        self,
        scientific_name: str,
        *,
        max_results: int = 3,
    ) -> tuple[list[ScientificReference], dict[str, object]]:
        """Query PubMed for peer-reviewed articles specific to `scientific_name`."""
        cleaned = scientific_name.strip()
        if not cleaned:
            return [], {
                "provider": "pubmed",
                "model": "ncbi-eutils-v2",
                "operation": "knowledge_retrieval",
                "status": "error",
                "latency_ms": 0,
                "error_category": "empty_query",
            }

        term = (
            f'"{cleaned}"[Title/Abstract] AND '
            "(disease[Title/Abstract] OR chlorosis[Title/Abstract] OR "
            "deficiency[Title/Abstract] OR pathogen[Title/Abstract] OR pest[Title/Abstract])"
        )
        search_params: dict[str, str | int] = {
            "db": "pubmed",
            "term": term,
            "retmode": "json",
            "retmax": max(1, min(max_results, 5)),
            "sort": "relevance",
        }
        if self._api_key:
            search_params["api_key"] = self._api_key

        started = time.perf_counter()
        client = self._http_client or httpx.Client(timeout=self._timeout)
        should_close = self._http_client is None
        try:
            try:
                search_resp = client.get(f"{self._base_url}/esearch.fcgi", params=search_params)
            except httpx.TimeoutException:
                return [], self._log("timeout", started, "timeout")
            except httpx.HTTPError:
                return [], self._log("error", started, "network_error")

            if search_resp.status_code == 429:
                return [], self._log("rate_limited", started, "rate_limited")
            if search_resp.status_code >= 400:
                return [], self._log("error", started, f"http_{search_resp.status_code}")

            try:
                search_json = search_resp.json()
            except ValueError:
                return [], self._log("error", started, "invalid_json")

            id_list = (search_json.get("esearchresult") or {}).get("idlist") or []
            pmids = [
                str(pid).strip() for pid in id_list if str(pid).strip().isdigit()
            ][:max_results]
            if not pmids:
                return [], self._log("success", started, None)

            summary_params: dict[str, str] = {
                "db": "pubmed",
                "id": ",".join(pmids),
                "retmode": "json",
            }
            if self._api_key:
                summary_params["api_key"] = self._api_key

            try:
                summary_resp = client.get(f"{self._base_url}/esummary.fcgi", params=summary_params)
            except httpx.TimeoutException:
                return [], self._log("timeout", started, "timeout")
            except httpx.HTTPError:
                return [], self._log("error", started, "network_error")

            if summary_resp.status_code >= 400:
                return [], self._log("error", started, f"http_{summary_resp.status_code}")

            try:
                summary_json = summary_resp.json()
            except ValueError:
                return [], self._log("error", started, "invalid_json")

            result_map = summary_json.get("result") or {}
            today_iso = datetime.now(UTC).strftime("%Y-%m-%d")
            refs: list[ScientificReference] = []
            for pmid in pmids:
                item = result_map.get(pmid)
                if not isinstance(item, dict):
                    continue
                title = str(item.get("title") or "").strip().rstrip(".")
                if not title:
                    continue
                journal = str(item.get("fulljournalname") or item.get("source") or "PubMed").strip()
                pubdate = str(item.get("pubdate") or "").strip()
                summary = f"{journal} ({pubdate})" if pubdate else journal
                refs.append(
                    ScientificReference(
                        ref_id=f"PMID-{pmid}",
                        source_name="PubMed (NCBI)",
                        source_tier="peer_reviewed_api",
                        topic="diseases",
                        title=title[:390],
                        url=f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/",
                        retrieved_at=today_iso,
                        summary=summary[:240],
                    )
                )

            return refs, self._log("success", started, None)
        finally:
            if should_close:
                client.close()

    @staticmethod
    def _log(status: str, started: float, error_category: str | None) -> dict[str, object]:
        return {
            "provider": "pubmed",
            "model": "ncbi-eutils-v2",
            "operation": "knowledge_retrieval",
            "status": status,
            "latency_ms": int((time.perf_counter() - started) * 1000),
            "error_category": error_category,
        }
