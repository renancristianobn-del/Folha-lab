"""Protected plant analyses endpoints: dual-photo upload, reconciliation, RAG, and media."""

from __future__ import annotations

import contextlib
import logging
import re
import time
import uuid
from typing import Literal

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    Header,
    HTTPException,
    Query,
    Request,
    Response,
    UploadFile,
    status,
)
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.core.config import Settings, get_settings
from app.core.database import get_db_session
from app.repositories import analysis_repository, botanical_repository
from app.repositories.user_repository import UserRecord
from app.schemas.analysis import (
    BotanicalAlternativeItem,
    DashboardStatsResponse,
    EnvironmentalAssessmentPayload,
    HealthDiagnosticPayload,
    PlantAnalysisDetailResponse,
    PlantAnalysisListResponse,
    PlantAnalysisResponse,
    PlantImageSummary,
    ProviderExecutionSummary,
    ScientificReferencePayload,
    TaxonomicReconciliationPayload,
    UserDeclaredPlantPayload,
)
from app.services.ai.orchestrator import AIOrchestrator
from app.services.ai.schemas import AIAnalysisRequest
from app.services.botanical.identification_service import BotanicalIdentificationService
from app.services.botanical.reconciliation_service import (
    MultimodalMorphologyEvidence,
    UserPlantHypothesis,
    reconcile_identifications,
)
from app.services.diagnosis.visual_health_service import analyze_visual_health
from app.services.image_processing.quality import assess_image_quality
from app.services.image_processing.storage import (
    StorageBackend,
    StorageError,
    StorageNotFoundError,
    get_storage_backend,
)
from app.services.image_processing.validator import (
    ImageValidationError,
    build_storage_path,
    validate_and_normalize_image,
)
from app.services.knowledge.knowledge_service import BotanicalKnowledgeService

logger = logging.getLogger("folhalab.analyses")

router = APIRouter(prefix="/analyses", tags=["Plant Analyses"])

_SAFE_IDEMPOTENCY_KEY_RE = re.compile(r"\A[A-Za-z0-9._:-]{8,128}\Z")

AllowedImageType = Literal[
    "leaf",
    "whole_plant",
    "flower",
    "fruit",
    "stem",
    "soil",
    "environment",
    "other",
]


def get_storage(settings: Settings = Depends(get_settings)) -> StorageBackend:
    """Dependency returning the configured decoupled storage backend."""
    try:
        return get_storage_backend(settings)
    except StorageError as exc:
        logger.error("Storage backend initialization failed (%s)", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Serviço de armazenamento de imagens temporariamente indisponível.",
        ) from exc


def get_botanical_service(
    settings: Settings = Depends(get_settings),
) -> BotanicalIdentificationService:
    """Dependency returning the decoupled botanical identification orchestrator."""
    return BotanicalIdentificationService(settings)


def get_ai_orchestrator(
    settings: Settings = Depends(get_settings),
) -> AIOrchestrator:
    """Dependency returning the multimodal AI orchestrator (Gemini primary + Grok fallback)."""
    return AIOrchestrator(settings)


def get_knowledge_service(
    settings: Settings = Depends(get_settings),
) -> BotanicalKnowledgeService:
    """Dependency returning the species-conditioned scientific RAG service."""
    return BotanicalKnowledgeService(settings)


def _image_url(api_prefix: str, analysis_id: uuid.UUID, image_id: uuid.UUID) -> str:
    return f"{api_prefix}/analyses/{analysis_id}/images/{image_id}"


def _clean_optional_text(value: str | None, max_len: int) -> str | None:
    if not value:
        return None
    cleaned = " ".join(value.strip().split())
    return cleaned[:max_len] if cleaned else None


def _to_analysis_response(
    row: analysis_repository.AnalysisSummaryRecord,
    *,
    api_prefix: str,
) -> PlantAnalysisResponse:
    thumb = (
        _image_url(api_prefix, row.id, row.primary_image_id)
        if row.primary_image_id is not None
        else None
    )
    user_declared = (
        UserDeclaredPlantPayload(
            common_name=row.user_declared_common_name,
            scientific_name=row.user_declared_scientific_name,
            cultivar=row.user_declared_cultivar,
        )
        if (
            row.user_declared_common_name
            or row.user_declared_scientific_name
            or row.user_declared_cultivar
        )
        else None
    )
    return PlantAnalysisResponse(
        id=row.id,
        user_id=row.user_id,
        status=row.status,
        botanical_species_id=row.botanical_species_id,
        scientific_name=row.scientific_name,
        common_name=row.common_name,
        family=row.family,
        genus=row.genus,
        confidence_score=row.confidence_score,
        thumbnail_url=thumb,
        image_count=row.image_count,
        taxonomic_divergence_detected=row.taxonomic_divergence_detected,
        user_declared_plant=user_declared,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def _build_diagnosis_notice(detail: analysis_repository.AnalysisDetailRecord) -> str | None:
    if detail.diagnosis_used_fallback and detail.diagnosis_provider == "grok":
        return (
            "Diagnóstico multimodal concluído via provedor alternativo (Grok/xAI) após "
            "falha técnica do provedor principal (Gemini)."
        )
    if detail.diagnosis_provider == "preliminary_visual":
        cat = detail.diagnosis_error_category
        if cat == "provider_unconfigured":
            return (
                "Triagem visual preliminar limitada: chaves dos provedores de IA multimodal "
                "não estão configuradas neste ambiente."
            )
        if cat == "auth_error":
            return (
                "Triagem visual preliminar limitada: falha de autenticação ou permissão "
                "no provedor de IA multimodal configurado."
            )
        if cat == "model_unavailable":
            return (
                "Triagem visual preliminar limitada: modelo multimodal configurado não está "
                "disponível na API do provedor."
            )
        if cat == "rate_limited":
            return (
                "Triagem visual preliminar limitada: limite de requisições (HTTP 429) atingido "
                "nos provedores de IA multimodal."
            )
        if cat == "timeout":
            return (
                "Triagem visual preliminar limitada: os provedores de IA multimodal excederam "
                "o tempo limite de resposta; a identificação botânica permanece válida."
            )
        if cat in ("invalid_input", "unsupported_parameter", "image_unsupported"):
            return (
                "Triagem visual preliminar limitada: o payload ou formato da imagem foi rejeitado "
                f"pelo provedor multimodal ({cat})."
            )
        return (
            "Triagem visual preliminar limitada: provedores de IA multimodal não concluíram "
            "a análise completa nesta execução."
        )
    if (
        detail.health_diagnostic is not None
        and detail.health_diagnostic.get("general_health") == "inconclusive"
    ):
        return (
            "A análise visual multimodal considerou as fotografias inconclusivas para avaliar "
            "a saúde foliar com segurança."
        )
    return None


def _to_detail_response(
    detail: analysis_repository.AnalysisDetailRecord,
    *,
    api_prefix: str,
    notice: str | None = None,
    knowledge_warnings: list[str] | None = None,
) -> PlantAnalysisDetailResponse:
    summary = _to_analysis_response(detail.summary, api_prefix=api_prefix)
    images = [
        PlantImageSummary(
            id=img["id"],
            image_type=img["image_type"],
            capture_role=str(img.get("capture_role") or "legacy"),
            mime_type=img["mime_type"],
            file_size=img["file_size"],
            image_url=_image_url(api_prefix, detail.summary.id, img["id"]),
            quality_metrics=img.get("quality_metrics"),
            created_at=img["created_at"],
        )
        for img in detail.images
    ]
    alternatives = [
        BotanicalAlternativeItem(
            scientific_name=str(alt.get("scientific_name", "")),
            common_name=alt.get("common_name"),
            family=alt.get("family"),
            genus=alt.get("genus"),
            confidence_score=float(alt.get("confidence_score", 0.0)),
        )
        for alt in detail.alternatives
        if alt.get("scientific_name")
    ]
    health = (
        HealthDiagnosticPayload(**detail.health_diagnostic)
        if detail.health_diagnostic is not None
        else None
    )
    environment = (
        EnvironmentalAssessmentPayload(**detail.environmental_assessment)
        if detail.environmental_assessment is not None
        else None
    )
    reconciliation = (
        TaxonomicReconciliationPayload(**detail.reconciliation_report)
        if detail.reconciliation_report
        else None
    )
    references = [
        ScientificReferencePayload(**ref)
        for ref in detail.scientific_references
        if isinstance(ref, dict) and ref.get("ref_id") and ref.get("url")
    ]

    computed_notice = notice
    if computed_notice is None:
        if reconciliation and reconciliation.summary_notice:
            computed_notice = reconciliation.summary_notice
        elif detail.summary.status == "inconclusive":
            computed_notice = (
                "Identificação não conclusiva com base nestas fotografias. "
                "Considere enviar fotos mais nítidas e aproximadas das folhas."
            )
        elif detail.summary.status == "completed" and detail.summary.scientific_name:
            computed_notice = (
                "Identificação provável baseada em correspondência visual e taxonomia científica. "
                "A pontuação de confiança não representa certeza absoluta."
            )

    providers_participated = [
        ProviderExecutionSummary(
            provider=str(row["provider"]),
            model=row.get("model"),
            operation=str(row["operation"]),
            status=str(row["status"]),
            latency_ms=int(row.get("latency_ms") or 0),
            error_category=row.get("error_category"),
        )
        for row in detail.provider_logs
    ]

    return PlantAnalysisDetailResponse(
        **summary.model_dump(),
        gbif_taxon_key=detail.gbif_taxon_key,
        taxonomic_rank=detail.taxonomic_rank,
        identification_provider=detail.identification_provider,
        identification_notice=computed_notice,
        diagnosis_provider=detail.diagnosis_provider,
        diagnosis_model=detail.diagnosis_model,
        diagnosis_used_fallback=detail.diagnosis_used_fallback,
        diagnosis_error_category=detail.diagnosis_error_category,
        diagnosis_notice=_build_diagnosis_notice(detail),
        providers_participated=providers_participated,
        reconciliation=reconciliation,
        images=images,
        alternatives=alternatives,
        health_diagnostic=health,
        environmental_assessment=environment,
        scientific_references=references,
        knowledge_warnings=list(knowledge_warnings or []),
    )


@router.get(
    "/stats",
    response_model=DashboardStatsResponse,
    summary="Indicadores reais das análises do usuário autenticado",
)
def get_my_dashboard_stats(
    current_user: UserRecord = Depends(get_current_user),
    db: Session = Depends(get_db_session),
) -> DashboardStatsResponse:
    """Return real aggregate counters for the authenticated user's workspace."""
    stats = analysis_repository.get_dashboard_stats_for_user(db, user_id=current_user.id)
    return DashboardStatsResponse(
        total_analyses=stats.total_analyses,
        identified_species_count=stats.identified_species_count,
        recent_analyses_7d=stats.recent_analyses_7d,
        conclusive_analyses_count=stats.conclusive_analyses_count,
    )


@router.post(
    "",
    response_model=PlantAnalysisResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Criar registro inicial de análise para o usuário autenticado",
)
def create_analysis(
    current_user: UserRecord = Depends(get_current_user),
    db: Session = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> PlantAnalysisResponse:
    """Create a pending plant analysis owned exclusively by `current_user`."""
    created = analysis_repository.create_analysis(db, user_id=current_user.id)
    db.commit()
    return _to_analysis_response(created, api_prefix=settings.api_v1_prefix)


def _read_upload_bounded(upload: UploadFile, max_bytes: int, max_mb: int, label: str) -> bytes:
    upload.file.seek(0)
    raw_bytes = upload.file.read(max_bytes + 1)
    if len(raw_bytes) > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"{label} excede o limite máximo de {max_mb} MB.",
        )
    return raw_bytes


def _execute_dual_upload_pipeline(
    *,
    request_id: str,
    detail_raw_bytes: bytes,
    overview_raw_bytes: bytes | None,
    user_hypothesis: UserPlantHypothesis,
    idempotency_key: str | None,
    current_user: UserRecord,
    db: Session,
    settings: Settings,
    storage: StorageBackend,
    botanical_service: BotanicalIdentificationService,
    knowledge_service: BotanicalKnowledgeService,
    ai_orchestrator: AIOrchestrator,
    primary_image_type: AllowedImageType = "leaf",
) -> PlantAnalysisDetailResponse:
    """Run dual-photo (or deprecated single-photo transition) validation, storage, RAG & AI."""
    pipeline_start = time.perf_counter()
    max_bytes = settings.max_upload_size_bytes
    is_legacy_single = overview_raw_bytes is None

    logger.info(
        "Upload stage=received request_id=%s user_id=%s mode=%s detail_raw_bytes=%d "
        "overview_raw_bytes=%d",
        request_id,
        current_user.id,
        "legacy_single" if is_legacy_single else "dual_v2",
        len(detail_raw_bytes),
        len(overview_raw_bytes) if overview_raw_bytes is not None else 0,
    )

    try:
        processed_detail = validate_and_normalize_image(
            detail_raw_bytes,
            max_size_bytes=max_bytes,
            max_dimension_px=settings.max_image_dimension_px,
            max_pixels=settings.max_image_pixels,
        )
    except ImageValidationError as exc:
        logger.info(
            "Detail image validation rejected request_id=%s user_id=%s bytes=%d",
            request_id,
            current_user.id,
            len(detail_raw_bytes),
        )
        prefix = "Fotografia enviada" if is_legacy_single else "Fotografia A (detalhamento)"
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"{prefix}: {exc}",
        ) from exc

    processed_overview = None
    if overview_raw_bytes is not None:
        try:
            processed_overview = validate_and_normalize_image(
                overview_raw_bytes,
                max_size_bytes=max_bytes,
                max_dimension_px=settings.max_image_dimension_px,
                max_pixels=settings.max_image_pixels,
            )
        except ImageValidationError as exc:
            logger.info(
                "Overview image validation rejected request_id=%s user_id=%s bytes=%d",
                request_id,
                current_user.id,
                len(overview_raw_bytes),
            )
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Fotografia B (visão geral): {exc}",
            ) from exc

    detail_quality = assess_image_quality(
        processed_detail.content,
        capture_role="legacy" if is_legacy_single else "detail",
    )
    overview_quality = (
        assess_image_quality(processed_overview.content, capture_role="overview")
        if processed_overview is not None
        else None
    )

    if not detail_quality.is_usable or (
        overview_quality is not None and not overview_quality.is_usable
    ):
        unusable_reasons = []
        if not detail_quality.is_usable:
            label = "Fotografia enviada" if is_legacy_single else "Fotografia A (detalhamento)"
            unusable_reasons.append(f"{label} não utilizável: " + " ".join(detail_quality.warnings))
        if overview_quality is not None and not overview_quality.is_usable:
            unusable_reasons.append(
                "Fotografia B (visão geral) não utilizável: " + " ".join(overview_quality.warnings)
            )
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=(
                "Qualidade fotográfica insuficiente para análise confiável. "
                + " ".join(unusable_reasons)
                + " Reenvie fotografias nítidas e bem iluminadas da mesma planta."
            ),
        )

    analysis = analysis_repository.create_analysis(
        db,
        user_id=current_user.id,
        status="processing",
        user_declared_common_name=user_hypothesis.common_name,
        user_declared_scientific_name=user_hypothesis.scientific_name,
        user_declared_cultivar=user_hypothesis.cultivar,
        idempotency_key=idempotency_key,
    )

    detail_key = build_storage_path(
        user_id=current_user.id,
        analysis_id=analysis.id,
        image_id=processed_detail.image_id,
    )
    overview_key = (
        build_storage_path(
            user_id=current_user.id,
            analysis_id=analysis.id,
            image_id=processed_overview.image_id,
        )
        if processed_overview is not None
        else None
    )

    uploaded_paths: list[str] = []
    storage_start = time.perf_counter()
    try:
        stored_detail = storage.save(
            processed_detail.content,
            storage_path=detail_key,
            mime_type=processed_detail.mime_type,
        )
        uploaded_paths.append(stored_detail.storage_path)

        stored_overview = None
        if processed_overview is not None and overview_key is not None:
            stored_overview = storage.save(
                processed_overview.content,
                storage_path=overview_key,
                mime_type=processed_overview.mime_type,
            )
            uploaded_paths.append(stored_overview.storage_path)
    except StorageError as exc:
        db.rollback()
        for path in uploaded_paths:
            with contextlib.suppress(StorageError):
                storage.delete(path)
        logger.error(
            "Image storage failed request_id=%s analysis_id=%s user_id=%s backend=%s error=%s",
            request_id,
            analysis.id,
            current_user.id,
            settings.storage_backend,
            type(exc).__name__,
        )
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=(
                "Não foi possível armazenar as fotografias no serviço externo de armazenamento. "
                "Tente novamente em instantes."
            ),
        ) from exc

    storage_ms = int((time.perf_counter() - storage_start) * 1000)
    logger.info(
        "Images stored request_id=%s analysis_id=%s user_id=%s backend=%s mode=%s "
        "detail_bytes=%d overview_bytes=%d latency_ms=%d",
        request_id,
        analysis.id,
        current_user.id,
        settings.storage_backend,
        "legacy_single" if is_legacy_single else "dual_v2",
        stored_detail.file_size,
        stored_overview.file_size if stored_overview is not None else 0,
        storage_ms,
    )

    knowledge_warnings: list[str] = []
    try:
        botanical_repository.insert_plant_image(
            db,
            image_id=processed_detail.image_id,
            analysis_id=analysis.id,
            image_type=primary_image_type if is_legacy_single else "leaf",
            capture_role="legacy" if is_legacy_single else "detail",
            storage_path=stored_detail.storage_path,
            mime_type=stored_detail.mime_type,
            file_size=stored_detail.file_size,
            quality_metrics=detail_quality.to_dict(),
        )
        if processed_overview is not None and stored_overview is not None and overview_quality:
            botanical_repository.insert_plant_image(
                db,
                image_id=processed_overview.image_id,
                analysis_id=analysis.id,
                image_type="whole_plant",
                capture_role="overview",
                storage_path=stored_overview.storage_path,
                mime_type=stored_overview.mime_type,
                file_size=stored_overview.file_size,
                quality_metrics=overview_quality.to_dict(),
            )

        botanical_start = time.perf_counter()
        identification = botanical_service.run_identification(
            db,
            analysis_id=analysis.id,
            image_bytes=processed_detail.content,
            mime_type=processed_detail.mime_type,
            image_type=primary_image_type if is_legacy_single else "leaf",
            overview_image_bytes=(
                processed_overview.content if processed_overview is not None else None
            ),
            overview_mime_type=(
                processed_overview.mime_type if processed_overview is not None else None
            ),
            detail_quality=detail_quality,
            overview_quality=overview_quality,
            user_hypothesis=user_hypothesis if user_hypothesis.is_provided else None,
        )
        botanical_ms = int((time.perf_counter() - botanical_start) * 1000)

        # Stage 7.4: Species-conditioned scientific RAG (only when species is sustained,
        # or for comparative morphology when a taxonomic divergence is detected).
        rag_start = time.perf_counter()
        rag_prompt_blocks: list[str] = []
        serialized_refs: list[dict[str, object]] = []
        seen_ref_ids: set[str] = set()

        def _collect_knowledge(sci_name: str | None, fam: str | None, gbif_key: int | None) -> None:
            ctx = knowledge_service.retrieve_for_species(
                scientific_name=sci_name,
                family=fam,
                gbif_taxon_key=gbif_key,
            )
            if ctx is None:
                return
            for rag_log in ctx.provider_logs:
                botanical_repository.insert_ai_provider_log(
                    db,
                    analysis_id=analysis.id,
                    provider=str(rag_log["provider"]),
                    model=str(rag_log["model"]) if rag_log.get("model") else None,
                    operation=str(rag_log["operation"]),
                    status=str(rag_log["status"]),
                    latency_ms=int(rag_log.get("latency_ms", 0)),
                    error_category=(
                        str(rag_log["error_category"]) if rag_log.get("error_category") else None
                    ),
                )
            prompt_block = ctx.to_prompt_context()
            if prompt_block:
                rag_prompt_blocks.append(prompt_block)
            for ref in ctx.references:
                if ref.ref_id not in seen_ref_ids:
                    seen_ref_ids.add(ref.ref_id)
                    serialized_refs.append(ref.to_dict())
            knowledge_warnings.extend(ctx.warnings)

        if identification.is_conclusive and identification.scientific_name:
            _collect_knowledge(
                identification.scientific_name,
                identification.family,
                identification.gbif_taxon_key,
            )
        elif identification.divergence_detected and identification.reconciliation:
            # Fetch comparative morphology references for visual top candidate and user hypothesis
            top_alt = identification.alternatives[0] if identification.alternatives else None
            if top_alt and top_alt.get("scientific_name"):
                _collect_knowledge(str(top_alt["scientific_name"]), top_alt.get("family"), None)
            if identification.reconciliation.user_declared_resolved_scientific_name:
                _collect_knowledge(
                    identification.reconciliation.user_declared_resolved_scientific_name,
                    identification.reconciliation.user_declared_resolved_family,
                    None,
                )
        rag_ms = int((time.perf_counter() - rag_start) * 1000)

        quality_notes = [
            *(
                f"{'Foto única' if is_legacy_single else 'Foto A'}: {w}"
                for w in detail_quality.warnings
            ),
            *(
                f"Foto B: {w}"
                for w in (overview_quality.warnings if overview_quality is not None else [])
            ),
        ]

        ai_start = time.perf_counter()
        ai_request = AIAnalysisRequest(
            image_bytes=processed_detail.content,
            mime_type=processed_detail.mime_type,  # type: ignore[arg-type]
            image_type=primary_image_type if is_legacy_single else "leaf",
            overview_image_bytes=(
                processed_overview.content if processed_overview is not None else None
            ),
            overview_mime_type=(
                processed_overview.mime_type  # type: ignore[arg-type]
                if processed_overview is not None
                else None
            ),
            scientific_name=identification.scientific_name,
            common_name=identification.common_name,
            family=identification.family,
            identification_confidence=(
                float(identification.confidence_score)
                if identification.confidence_score is not None
                else None
            ),
            confidence_tier=(
                identification.reconciliation.confidence_tier
                if identification.reconciliation
                else None
            ),
            user_declared_species=(
                user_hypothesis.display_label if user_hypothesis.is_provided else None
            ),
            divergence_detected=identification.divergence_detected,
            quality_notes=quality_notes,
            scientific_knowledge_context="\n\n".join(rag_prompt_blocks) or None,
        )
        ai_result = ai_orchestrator.analyze(ai_request, request_id=request_id)
        ai_ms = int((time.perf_counter() - ai_start) * 1000)

        for exec_log in ai_result.logs:
            botanical_repository.insert_ai_provider_log(
                db,
                analysis_id=analysis.id,
                provider=exec_log.provider,
                model=exec_log.model,
                operation=exec_log.operation,
                status=exec_log.status,
                latency_ms=exec_log.latency_ms,
                error_category=exec_log.error_category,
            )

        if ai_result.response is not None:
            ai_resp = ai_result.response
            # Keep only citations whose ref_id was genuinely retrieved by RAG (anti-hallucination)
            valid_ref_ids = set(seen_ref_ids)
            clean_hypotheses = []
            for item in ai_resp.hypotheses:
                d = item.model_dump()
                d["reference_ids"] = [
                    rid for rid in d.get("reference_ids", []) if rid in valid_ref_ids
                ]
                clean_hypotheses.append(d)

            clean_nutritional = []
            if identification.is_conclusive:
                for item in ai_resp.nutritional_hypotheses:
                    d = item.model_dump()
                    d["reference_ids"] = [
                        rid for rid in d.get("reference_ids", []) if rid in valid_ref_ids
                    ]
                    clean_nutritional.append(d)

            soil_payload = dict(ai_resp.environment.apparent_soil_characteristics)
            if ai_resp.environment.growth_space_note:
                soil_payload["growth_space_note"] = ai_resp.environment.growth_space_note
            soil_payload["unverifiable_factors"] = ai_resp.unverifiable_factors

            botanical_repository.upsert_health_diagnostic(
                db,
                analysis_id=analysis.id,
                general_health=ai_resp.general_health,
                visible_symptoms=ai_resp.visual_observations,
                possible_diseases=clean_hypotheses,
                water_stress_indicators=ai_resp.water_stress_indicators.model_dump(),
                recommendations=ai_resp.recommendations,
                confidence_level=ai_resp.confidence_level,
                morphological_profile=ai_resp.morphological_profile.model_dump(),
                nutritional_hypotheses=clean_nutritional,
                alternative_hypotheses=[alt.model_dump() for alt in ai_resp.alternative_hypotheses],
                scientific_references=serialized_refs,
            )
            botanical_repository.upsert_environmental_assessment(
                db,
                analysis_id=analysis.id,
                apparent_soil_characteristics=soil_payload,
                lighting_assessment=ai_resp.environment.lighting_assessment,
                drainage_assessment=ai_resp.environment.drainage_assessment,
                cultivation_recommendations=ai_resp.environment.cultivation_recommendations,
                limitations=ai_resp.limitations,
            )
        else:
            health_screening, env_screening = analyze_visual_health(
                image_bytes=processed_detail.content,
                image_type="leaf",
            )
            botanical_repository.upsert_health_diagnostic(
                db,
                analysis_id=analysis.id,
                general_health=health_screening.general_health,
                visible_symptoms=health_screening.visible_symptoms,
                possible_diseases=health_screening.possible_diseases,
                water_stress_indicators=health_screening.water_stress_indicators,
                recommendations=health_screening.recommendations,
                confidence_level=health_screening.confidence_level,
                morphological_profile=health_screening.morphological_profile,
                nutritional_hypotheses=health_screening.nutritional_hypotheses,
                alternative_hypotheses=health_screening.alternative_hypotheses,
                scientific_references=serialized_refs,
            )
            botanical_repository.upsert_environmental_assessment(
                db,
                analysis_id=analysis.id,
                apparent_soil_characteristics=env_screening.apparent_soil_characteristics,
                lighting_assessment=env_screening.lighting_assessment,
                drainage_assessment=env_screening.drainage_assessment,
                cultivation_recommendations=env_screening.cultivation_recommendations,
                limitations=env_screening.limitations,
            )

        # Post-AI Final Reconciliation Pass: incorporate single independent multimodal AI
        # morphological evidence (or explicit unavailability, which reduces support).
        final_status = identification.status
        final_species_id = identification.botanical_species_id
        final_notice = identification.notice
        if identification.raw_candidates and identification.identification_id is not None:
            if ai_result.response is not None and ai_result.usage is not None:
                mp = ai_result.response.morphological_profile
                compat_raw = mp.morphological_species_compatibility
                compat_mapped = (
                    compat_raw
                    if compat_raw in ("compatible", "uncertain", "contradictory")
                    else "uncertain"
                )
                cross_text = (mp.cross_photo_compatibility or "").lower()
                cross_ok: bool | None = None
                if not is_legacy_single:
                    if any(w in cross_text for w in ("incompat", "diverg", "plantas diferentes")):
                        cross_ok = False
                    elif any(w in cross_text for w in ("compat", "mesma planta", "consistente")):
                        cross_ok = True
                mm_evidence = MultimodalMorphologyEvidence(
                    provider_used=ai_result.usage.provider,
                    species_compatibility=compat_mapped,  # type: ignore[arg-type]
                    cross_photo_compatible=cross_ok,
                    rationale=mp.morphological_compatibility_rationale,
                )
            else:
                mm_evidence = MultimodalMorphologyEvidence(
                    provider_used="none",
                    species_compatibility="unavailable",
                    cross_photo_compatible=None,
                    rationale="Provedores multimodais não concluíram a análise nesta execução.",
                )

            final_reconciliation = reconcile_identifications(
                candidates=identification.raw_candidates,
                top_gbif=identification.top_gbif,
                user_hypothesis=user_hypothesis if user_hypothesis.is_provided else None,
                user_gbif=identification.user_gbif,
                detail_quality=detail_quality,
                overview_quality=overview_quality,
                min_confidence=settings.botanical_min_confidence,
                high_confidence_threshold=settings.botanical_high_confidence_threshold,
                min_margin=settings.botanical_min_margin,
                dual_photo_provided=not is_legacy_single,
                multimodal_evidence=mm_evidence,
            )
            botanical_repository.update_plant_identification_reconciliation(
                db,
                identification_id=identification.identification_id,
                reconciliation_report=final_reconciliation.to_dict(),
            )
            final_status = final_reconciliation.status
            if final_status == "inconclusive":
                final_species_id = None
            final_notice = final_reconciliation.summary_notice

        analysis_repository.update_analysis_result(
            db,
            analysis_id=analysis.id,
            user_id=current_user.id,
            status=final_status,
            botanical_species_id=final_species_id,
            confidence_score=identification.confidence_score,
            taxonomic_divergence_detected=identification.divergence_detected,
        )
        db.commit()
    except HTTPException:
        db.rollback()
        for path in uploaded_paths:
            with contextlib.suppress(StorageError):
                storage.delete(path)
        raise
    except Exception as exc:
        db.rollback()
        for path in uploaded_paths:
            with contextlib.suppress(StorageError):
                storage.delete(path)
        logger.error(
            "Analysis pipeline failure request_id=%s analysis_id=%s user_id=%s error=%s",
            request_id,
            analysis.id,
            current_user.id,
            type(exc).__name__,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=(
                "Erro interno ao processar ou persistir a análise botânica. "
                f"Código de rastreamento: {request_id}."
            ),
        ) from exc

    total_ms = int((time.perf_counter() - pipeline_start) * 1000)
    logger.info(
        "Dual-photo analysis completed request_id=%s analysis_id=%s user_id=%s status=%s "
        "divergence=%s ai_fallback=%s refs=%d botanical_ms=%d rag_ms=%d ai_ms=%d total_ms=%d",
        request_id,
        analysis.id,
        current_user.id,
        identification.status,
        identification.divergence_detected,
        ai_result.used_fallback,
        len(serialized_refs),
        botanical_ms,
        rag_ms,
        ai_ms,
        total_ms,
    )

    detail = analysis_repository.get_analysis_detail_for_user(
        db,
        analysis_id=analysis.id,
        user_id=current_user.id,
    )
    assert detail is not None
    if is_legacy_single:
        transition_prefix = (
            "Análise processada em modo transitório de fotografia única (cliente anterior). "
            "Recarregue a página para utilizar o fluxo completo de duas fotografias. "
        )
        final_notice = (
            f"{transition_prefix}{final_notice}" if final_notice else transition_prefix.strip()
        )
    return _to_detail_response(
        detail,
        api_prefix=settings.api_v1_prefix,
        notice=final_notice,
        knowledge_warnings=knowledge_warnings,
    )


@router.post(
    "/upload",
    response_model=PlantAnalysisDetailResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Enviar par de fotografias (detalhamento + visão geral) para análise botânica completa",
)
def upload_and_analyze_plant(
    request: Request,
    response: Response,
    detail_image: UploadFile | None = File(default=None),
    overview_image: UploadFile | None = File(default=None),
    file: UploadFile | None = File(default=None),
    image_type: AllowedImageType = Form(default="leaf"),
    user_declared_common_name: str | None = Form(default=None),
    user_declared_scientific_name: str | None = Form(default=None),
    user_declared_cultivar: str | None = Form(default=None),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    current_user: UserRecord = Depends(get_current_user),
    db: Session = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
    storage: StorageBackend = Depends(get_storage),
    botanical_service: BotanicalIdentificationService = Depends(get_botanical_service),
    knowledge_service: BotanicalKnowledgeService = Depends(get_knowledge_service),
    ai_orchestrator: AIOrchestrator = Depends(get_ai_orchestrator),
) -> PlantAnalysisDetailResponse:
    """Validate & normalize 2 photos (or deprecated legacy `file` during rollout), run RAG & AI."""
    request_id = getattr(request.state, "request_id", uuid.uuid4().hex)

    # Canonical Phase 7 contract: requires BOTH detail_image and overview_image.
    # Deprecated Phase 6 rollout compatibility: ONLY when neither detail_image nor overview_image
    # is sent and legacy `file` is provided, execute single-photo pipeline with strict safeguards
    # (never high confidence, full quality gate, Deprecation header).
    using_legacy_single = detail_image is None and overview_image is None and file is not None
    if not using_legacy_single and (detail_image is None or overview_image is None):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=(
                "O novo fluxo exige duas fotografias da mesma planta: "
                "Fotografia A (detail_image — detalhamento foliar) e "
                "Fotografia B (overview_image — visão geral da planta)."
            ),
        )

    cleaned_idem: str | None = None
    if idempotency_key:
        candidate_key = idempotency_key.strip()
        if _SAFE_IDEMPOTENCY_KEY_RE.fullmatch(candidate_key):
            cleaned_idem = candidate_key
            existing_id = analysis_repository.get_analysis_id_by_idempotency_key(
                db,
                user_id=current_user.id,
                idempotency_key=cleaned_idem,
            )
            if existing_id is not None:
                existing_detail = analysis_repository.get_analysis_detail_for_user(
                    db,
                    analysis_id=existing_id,
                    user_id=current_user.id,
                )
                if existing_detail is not None:
                    response.headers["X-FolhaLab-Upload-Contract"] = (
                        "legacy-single-photo-deprecated" if using_legacy_single else "dual_photo_v2"
                    )
                    return _to_detail_response(
                        existing_detail,
                        api_prefix=settings.api_v1_prefix,
                    )

    max_bytes = settings.max_upload_size_bytes
    if using_legacy_single:
        assert file is not None
        detail_raw = _read_upload_bounded(
            file,
            max_bytes,
            settings.max_upload_size_mb,
            "Fotografia enviada",
        )
        overview_raw = None
        response.headers["Deprecation"] = "true"
        response.headers["X-FolhaLab-Upload-Contract"] = "legacy-single-photo-deprecated"
        logger.info(
            "Deprecated single-photo transition upload accepted request_id=%s user_id=%s",
            request_id,
            current_user.id,
        )
    else:
        assert detail_image is not None and overview_image is not None
        detail_raw = _read_upload_bounded(
            detail_image,
            max_bytes,
            settings.max_upload_size_mb,
            "Fotografia A (detalhamento)",
        )
        overview_raw = _read_upload_bounded(
            overview_image,
            max_bytes,
            settings.max_upload_size_mb,
            "Fotografia B (visão geral)",
        )
        response.headers["X-FolhaLab-Upload-Contract"] = "dual_photo_v2"

    user_hypothesis = UserPlantHypothesis(
        common_name=_clean_optional_text(user_declared_common_name, 160),
        scientific_name=_clean_optional_text(user_declared_scientific_name, 200),
        cultivar=_clean_optional_text(user_declared_cultivar, 120),
    )

    return _execute_dual_upload_pipeline(
        request_id=request_id,
        detail_raw_bytes=detail_raw,
        overview_raw_bytes=overview_raw,
        user_hypothesis=user_hypothesis,
        idempotency_key=cleaned_idem,
        current_user=current_user,
        db=db,
        settings=settings,
        storage=storage,
        botanical_service=botanical_service,
        knowledge_service=knowledge_service,
        ai_orchestrator=ai_orchestrator,
        primary_image_type=image_type,
    )


@router.get(
    "",
    response_model=PlantAnalysisListResponse,
    summary="Listar análises pertencentes exclusivamente ao usuário autenticado",
)
def list_my_analyses(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: UserRecord = Depends(get_current_user),
    db: Session = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> PlantAnalysisListResponse:
    """Return paginated analyses scoped strictly to `current_user.id`."""
    total = analysis_repository.count_analyses_for_user(db, user_id=current_user.id)
    rows = analysis_repository.list_analyses_for_user(
        db,
        user_id=current_user.id,
        limit=limit,
        offset=offset,
    )
    items = [_to_analysis_response(row, api_prefix=settings.api_v1_prefix) for row in rows]
    return PlantAnalysisListResponse(items=items, count=len(items), total=total)


@router.get(
    "/{analysis_id}",
    response_model=PlantAnalysisDetailResponse,
    summary="Consultar uma análise específica do usuário autenticado",
)
def get_my_analysis(
    analysis_id: uuid.UUID,
    current_user: UserRecord = Depends(get_current_user),
    db: Session = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> PlantAnalysisDetailResponse:
    """Fetch complete analysis detail only if owned by `current_user` (404 otherwise)."""
    detail = analysis_repository.get_analysis_detail_for_user(
        db,
        analysis_id=analysis_id,
        user_id=current_user.id,
    )
    if detail is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Análise não encontrada.",
        )
    return _to_detail_response(detail, api_prefix=settings.api_v1_prefix)


@router.get(
    "/{analysis_id}/images/{image_id}",
    summary="Baixar imagem autenticada pertencente a uma análise do usuário",
)
def get_my_analysis_image(
    analysis_id: uuid.UUID,
    image_id: uuid.UUID,
    current_user: UserRecord = Depends(get_current_user),
    db: Session = Depends(get_db_session),
    storage: StorageBackend = Depends(get_storage),
) -> Response:
    """Stream an image binary strictly if the analysis belongs to `current_user`."""
    image_row = botanical_repository.get_image_for_user(
        db,
        analysis_id=analysis_id,
        image_id=image_id,
        user_id=current_user.id,
    )
    if image_row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Imagem não encontrada.",
        )

    try:
        binary = storage.read(image_row.storage_path)
    except StorageNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Arquivo de imagem indisponível no storage atual.",
        ) from exc
    except StorageError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Não foi possível recuperar a imagem no serviço de armazenamento.",
        ) from exc

    return Response(
        content=binary,
        media_type=image_row.mime_type,
        headers={"Cache-Control": "private, max-age=300"},
    )
