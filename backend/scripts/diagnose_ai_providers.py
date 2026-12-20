"""Controlled live diagnostic CLI for Gemini (primary), Grok (fallback), and AIOrchestrator.

Run from `backend/`:
    python scripts/diagnose_ai_providers.py

Safety guarantees:
- Never prints API keys, headers, tokens, or base64 image payloads.
- Uses a synthetic non-PII botanical test image pair (detail + overview).
- Reports provider, model, status, latency_ms, error_category, request_id, and schema validity.
"""

from __future__ import annotations

import json
import sys
import uuid
from io import BytesIO
from pathlib import Path

import httpx
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import get_settings
from app.services.ai.base import sanitize_provider_error
from app.services.ai.errors import AIProviderError
from app.services.ai.gemini_provider import GeminiProvider
from app.services.ai.grok_provider import GrokProvider
from app.services.ai.orchestrator import AIOrchestrator
from app.services.ai.schemas import AIAnalysisRequest


def _build_synthetic_leaf_pair() -> tuple[bytes, bytes]:
    images: list[bytes] = []
    for offset in (0, 24):
        img = Image.new("RGB", (800, 800), color=(58, 126, 68))
        draw = ImageDraw.Draw(img)
        draw.ellipse(
            [120 + offset, 100, 680 - offset, 700],
            fill=(38, 118, 54),
            outline=(20, 72, 30),
        )
        draw.line([(400, 100), (400, 700)], fill=(124, 186, 98), width=6)
        for y in range(180, 650, 70):
            draw.line([(400, y), (220, y - 40)], fill=(108, 170, 86), width=3)
            draw.line([(400, y), (580, y - 40)], fill=(108, 170, 86), width=3)
        buf = BytesIO()
        img.save(buf, format="JPEG", quality=88)
        images.append(buf.getvalue())
    return images[0], images[1]


def _run_provider_probe(name: str, provider, request: AIAnalysisRequest) -> dict[str, object]:
    probe_id = f"probe-{name}-{uuid.uuid4().hex[:8]}"
    if not provider.is_configured:
        return {
            "probe_id": probe_id,
            "provider": provider.provider_name,
            "model": provider.model_name,
            "status": "skipped_unconfigured",
            "latency_ms": 0,
            "error_category": "provider_unconfigured",
            "schema_valid": False,
        }
    try:
        response, usage = provider.analyze(request)
        return {
            "probe_id": probe_id,
            "provider": usage.provider,
            "model": usage.model,
            "status": "success",
            "latency_ms": usage.latency_ms,
            "error_category": None,
            "schema_valid": True,
            "general_health": response.general_health,
            "is_inconclusive": response.is_inconclusive,
            "morphological_species_compatibility": (
                response.morphological_profile.morphological_species_compatibility
            ),
            "input_tokens": usage.input_tokens,
            "output_tokens": usage.output_tokens,
        }
    except AIProviderError as exc:
        return {
            "probe_id": probe_id,
            "provider": exc.provider,
            "model": exc.model,
            "status": exc.status_for_log,
            "http_status": exc.http_status,
            "latency_ms": exc.latency_ms,
            "error_category": exc.error_category,
            "diagnostic_detail": exc.diagnostic_detail,
            "schema_valid": False,
        }


def _probe_model_catalogs(settings) -> dict[str, object]:
    """Read-only check of configured model availability & image modality (zero secrets logged)."""
    catalog: dict[str, object] = {}

    if settings.gemini_api_key:
        try:
            with httpx.Client(timeout=10.0) as client:
                r = client.get(
                    f"{settings.gemini_base_url.rstrip('/')}/models",
                    headers={"x-goog-api-key": settings.gemini_api_key.strip()},
                )
            if r.status_code == 200:
                models = [
                    m.get("name", "").removeprefix("models/")
                    for m in (r.json().get("models") or [])
                    if isinstance(m, dict)
                ]
                flash_models = [m for m in models if "flash" in m.lower()][:12]
                catalog["gemini"] = {
                    "http_status": 200,
                    "configured_model": settings.ai_model_gemini,
                    "configured_model_listed": settings.ai_model_gemini in models,
                    "available_flash_models": flash_models,
                }
            else:
                catalog["gemini"] = {
                    "http_status": r.status_code,
                    "detail": sanitize_provider_error(r.text),
                }
        except httpx.HTTPError as exc:
            catalog["gemini"] = {"error": type(exc).__name__}
    else:
        catalog["gemini"] = {"status": "skipped_unconfigured"}

    if settings.xai_api_key:
        try:
            with httpx.Client(timeout=10.0) as client:
                r = client.get(
                    f"{settings.xai_base_url.rstrip('/')}/language-models",
                    headers={"Authorization": f"Bearer {settings.xai_api_key.strip()}"},
                )
            if r.status_code == 200:
                items = r.json().get("models") or []
                vision_models = [
                    {
                        "id": m.get("id"),
                        "input_modalities": m.get("input_modalities"),
                    }
                    for m in items
                    if isinstance(m, dict) and "image" in (m.get("input_modalities") or [])
                ][:12]
                configured_entry = next(
                    (
                        m
                        for m in items
                        if isinstance(m, dict) and m.get("id") == settings.ai_model_grok
                    ),
                    None,
                )
                catalog["grok"] = {
                    "http_status": 200,
                    "configured_model": settings.ai_model_grok,
                    "configured_model_listed": configured_entry is not None,
                    "configured_input_modalities": (
                        configured_entry.get("input_modalities") if configured_entry else None
                    ),
                    "available_vision_models": vision_models,
                }
            else:
                catalog["grok"] = {
                    "http_status": r.status_code,
                    "detail": sanitize_provider_error(r.text),
                }
        except httpx.HTTPError as exc:
            catalog["grok"] = {"error": type(exc).__name__}
    else:
        catalog["grok"] = {"status": "skipped_unconfigured"}

    return catalog


def main() -> None:
    settings = get_settings()
    detail_bytes, overview_bytes = _build_synthetic_leaf_pair()
    req = AIAnalysisRequest(
        image_bytes=detail_bytes,
        mime_type="image/jpeg",
        overview_image_bytes=overview_bytes,
        overview_mime_type="image/jpeg",
        image_type="leaf",
        scientific_name="Philodendron burle-marxii",
        common_name="Filodendro",
        family="Araceae",
        identification_confidence=0.90,
        confidence_tier="moderate",
    )

    gemini = GeminiProvider(settings)
    grok = GrokProvider(settings)

    report: dict[str, object] = {
        "timeout_config": {
            "ai_gemini_timeout_seconds": settings.ai_gemini_timeout_seconds,
            "ai_grok_timeout_seconds": settings.ai_grok_timeout_seconds,
            "ai_orchestrator_timeout_seconds": settings.ai_orchestrator_timeout_seconds,
            "ai_max_retries": settings.ai_max_retries,
            "ai_max_output_tokens": settings.ai_max_output_tokens,
            "ai_gemini_thinking_level": settings.ai_gemini_thinking_level,
        },
        "model_catalogs": _probe_model_catalogs(settings),
        "gemini_independent": _run_provider_probe("gemini", gemini, req),
        "grok_independent": _run_provider_probe("grok", grok, req),
    }

    # Test forced fallback behavior when Grok is configured
    if grok.is_configured:
        class _ForcedTimeoutPrimary:
            provider_name = "gemini"
            model_name = settings.ai_model_gemini
            is_configured = True

            def analyze(self, request: AIAnalysisRequest):
                raise AIProviderError(
                    "Simulated primary timeout for fallback verification",
                    provider="gemini",
                    model=settings.ai_model_gemini,
                    error_category="timeout",
                    status_for_log="timeout",
                    retryable=False,
                    fallback_eligible=True,
                    latency_ms=1,
                )

        orch = AIOrchestrator(
            settings,
            primary_provider=_ForcedTimeoutPrimary(),  # type: ignore[arg-type]
            fallback_provider=grok,
            sleep_fn=lambda _: None,
        )
        outcome = orch.analyze(req, request_id=f"probe-fallback-{uuid.uuid4().hex[:8]}")
        report["fallback_probe"] = {
            "used_fallback": outcome.used_fallback,
            "schema_valid": outcome.response is not None,
            "total_latency_ms": outcome.total_latency_ms,
            "degraded_reason": outcome.degraded_reason,
            "logs": [
                {
                    "provider": lg.provider,
                    "model": lg.model,
                    "attempt": lg.attempt,
                    "is_fallback": lg.is_fallback,
                    "status": lg.status,
                    "http_status": lg.http_status,
                    "latency_ms": lg.latency_ms,
                    "error_category": lg.error_category,
                    "schema_valid": lg.schema_valid,
                    "diagnostic_detail": lg.diagnostic_detail,
                }
                for lg in outcome.logs
            ],
        }
    else:
        report["fallback_probe"] = {"status": "skipped_unconfigured"}

    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
