"""Unit tests for Pl@ntNet client, GBIF client, and structured visual health screening."""

from io import BytesIO

import httpx
from PIL import Image

from app.core.config import Settings
from app.integrations.gbif.client import GBIFClient
from app.integrations.plantnet.client import PlantNetClient
from app.services.diagnosis.visual_health_service import analyze_visual_health


def _solid_jpeg(rgb: tuple[int, int, int]) -> bytes:
    buf = BytesIO()
    Image.new("RGB", (180, 180), color=rgb).save(buf, format="JPEG")
    return buf.getvalue()


def test_plantnet_client_handles_missing_api_key_without_inventing_species() -> None:
    settings = Settings(_env_file=None, plantnet_api_key="")
    client = PlantNetClient(settings)
    result = client.identify(
        image_bytes=_solid_jpeg((34, 139, 34)),
        mime_type="image/jpeg",
        image_type="leaf",
    )
    assert result.status == "error"
    assert result.error_category == "provider_unconfigured"
    assert result.candidates == []


def test_plantnet_client_parses_ranked_candidates_and_handles_errors() -> None:
    settings = Settings(_env_file=None, plantnet_api_key="dummy-test-key")

    def success_handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "version": "2026-01",
                "language": "pt",
                "bestMatch": "Monstera deliciosa Liebm.",
                "results": [
                    {
                        "score": 0.8723,
                        "species": {
                            "scientificNameWithoutAuthor": "Monstera deliciosa",
                            "commonNames": ["Costela-de-adao"],
                            "family": {"scientificNameWithoutAuthor": "Araceae"},
                            "genus": {"scientificNameWithoutAuthor": "Monstera"},
                        },
                        "gbif": {"id": "2868241"},
                    },
                    {
                        "score": 0.0811,
                        "species": {
                            "scientificNameWithoutAuthor": "Monstera adansonii",
                            "commonNames": ["Costela-de-eva"],
                            "family": {"scientificNameWithoutAuthor": "Araceae"},
                            "genus": {"scientificNameWithoutAuthor": "Monstera"},
                        },
                    },
                ],
            },
        )

    with httpx.Client(transport=httpx.MockTransport(success_handler)) as mock_http:
        client = PlantNetClient(settings, http_client=mock_http)
        res = client.identify(
            image_bytes=_solid_jpeg((34, 139, 34)),
            mime_type="image/jpeg",
            image_type="leaf",
        )
    assert res.status == "success"
    assert len(res.candidates) == 2
    assert res.candidates[0].scientific_name == "Monstera deliciosa"
    assert res.candidates[0].confidence_score == 0.8723
    assert res.candidates[0].common_name == "Costela-de-adao"

    def rate_limit_handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(429, json={"message": "Too Many Requests"})

    with httpx.Client(transport=httpx.MockTransport(rate_limit_handler)) as mock_http:
        res_429 = PlantNetClient(settings, http_client=mock_http).identify(
            image_bytes=_solid_jpeg((34, 139, 34)),
            mime_type="image/jpeg",
            image_type="leaf",
        )
    assert res_429.status == "rate_limited"
    assert res_429.candidates == []

    def timeout_handler(_: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timeout")

    with httpx.Client(transport=httpx.MockTransport(timeout_handler)) as mock_http:
        res_timeout = PlantNetClient(settings, http_client=mock_http).identify(
            image_bytes=_solid_jpeg((34, 139, 34)),
            mime_type="image/jpeg",
            image_type="leaf",
        )
    assert res_timeout.status == "timeout"


def test_gbif_client_matches_taxonomy_and_handles_no_match() -> None:
    settings = Settings(_env_file=None)

    def match_handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "matchType": "EXACT",
                "usageKey": 2868241,
                "canonicalName": "Monstera deliciosa",
                "family": "Araceae",
                "genus": "Monstera",
                "rank": "SPECIES",
            },
        )

    with httpx.Client(transport=httpx.MockTransport(match_handler)) as mock_http:
        res = GBIFClient(settings, http_client=mock_http).match_species("Monstera deliciosa")
    assert res.status == "success"
    assert res.matched is True
    assert res.gbif_taxon_key == 2868241
    assert res.family == "Araceae"
    assert res.taxonomic_rank == "species"

    def none_handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"matchType": "NONE"})

    with httpx.Client(transport=httpx.MockTransport(none_handler)) as mock_http:
        res_none = GBIFClient(settings, http_client=mock_http).match_species("Planta ficticia")
    assert res_none.status == "success"
    assert res_none.matched is False


def test_visual_health_screening_separates_observations_hypotheses_and_limitations() -> None:
    healthy_health, healthy_env = analyze_visual_health(
        image_bytes=_solid_jpeg((40, 145, 75)),
        image_type="leaf",
    )
    assert healthy_health.general_health == "healthy"
    assert len(healthy_health.visible_symptoms) >= 1
    assert "pH" in healthy_env.limitations
    assert "umidade" in healthy_env.limitations.lower()

    yellow_health, _ = analyze_visual_health(
        image_bytes=_solid_jpeg((220, 200, 40)),
        image_type="leaf",
    )
    assert yellow_health.general_health in ("mild_stress", "moderate_stress")
    assert len(yellow_health.possible_diseases) >= 1

    soil_health, _ = analyze_visual_health(
        image_bytes=_solid_jpeg((95, 70, 50)),
        image_type="soil",
    )
    assert soil_health.general_health == "inconclusive"
