"""Protected plant analyses endpoints: stats, secure upload, botanical ID, history, and media."""

import contextlib
import logging
import time
import uuid
from typing import Literal

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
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
)
from app.services.ai.orchestrator import AIOrchestrator
from app.services.ai.schemas import AIAnalysisRequest
from app.services.botanical.identification_service import BotanicalIdentificationService
from app.services.diagnosis.visual_health_service import analyze_visual_health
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

logger = logging.getLogger("folhalab.analyses")

router = APIRouter(prefix="/analyses", tags=["Plant Analyses"])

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
            detail="Servico de armazenamento de imagens temporariamente indisponivel.",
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


def _image_url(api_prefix: str, analysis_id: uuid.UUID, image_id: uuid.UUID) -> str:
    return f"{api_prefix}/analyses/{analysis_id}/images/{image_id}"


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
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def _build_diagnosis_notice(detail: analysis_repository.AnalysisDetailRecord) -> str | None:
    if detail.diagnosis_used_fallback and detail.diagnosis_provider == "grok":
        return (
            "Diagnostico multimodal concluido via provedor alternativo (Grok/xAI) apos "
            "indisponibilidade temporaria do provedor principal."
        )
    if detail.diagnosis_provider == "preliminary_visual":
        if detail.diagnosis_error_category == "provider_unconfigured":
            return (
                "IA multimodal nao configurada neste ambiente; exibindo triagem visual "
                "preliminar deterministica."
            )
        return (
            "Provedores de IA multimodal temporariamente indisponiveis; exibindo triagem "
            "visual preliminar."
        )
    if (
        detail.health_diagnostic is not None
        and detail.health_diagnostic.get("general_health") == "inconclusive"
    ):
        return (
            "A analise visual multimodal considerou a imagem inconclusiva para avaliar a saude "
            "foliar com seguranca."
        )
    return None


def _to_detail_response(
    detail: analysis_repository.AnalysisDetailRecord,
    *,
    api_prefix: str,
    notice: str | None = None,
) -> PlantAnalysisDetailResponse:
    summary = _to_analysis_response(detail.summary, api_prefix=api_prefix)
    images = [
        PlantImageSummary(
            id=img["id"],
            image_type=img["image_type"],
            mime_type=img["mime_type"],
            file_size=img["file_size"],
            image_url=_image_url(api_prefix, detail.summary.id, img["id"]),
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

    computed_notice = notice
    if computed_notice is None:
        if detail.summary.status == "inconclusive":
            computed_notice = (
                "Identificacao nao conclusiva com base nesta fotografia. "
                "Considere enviar uma foto mais nitida das folhas ou flores."
            )
        elif detail.summary.status == "completed" and detail.summary.scientific_name:
            computed_notice = (
                "Identificacao provavel baseada em correspondencia visual e taxonomia cientifica. "
                "A pontuacao de confianca nao representa certeza absoluta."
            )

    return PlantAnalysisDetailResponse(
        **summary.model_dump(),
        gbif_taxon_key=detail.gbif_taxon_key,
        taxonomic_rank=detail.taxonomic_rank,
        identification_provider=detail.identification_provider,
        identification_notice=computed_notice,
        diagnosis_provider=detail.diagnosis_provider,
        diagnosis_model=detail.diagnosis_model,
        diagnosis_used_fallback=detail.diagnosis_used_fallback,
        diagnosis_notice=_build_diagnosis_notice(detail),
        images=images,
        alternatives=alternatives,
        health_diagnostic=health,
        environmental_assessment=environment,
    )


@router.get(
    "/stats",
    response_model=DashboardStatsResponse,
    summary="Indicadores reais das analises do usuario autenticado",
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
    summary="Criar registro inicial de analise para o usuario autenticado",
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


def _execute_upload_pipeline(
    *,
    request_id: str,
    raw_bytes: bytes,
    image_type: AllowedImageType,
    current_user: UserRecord,
    db: Session,
    settings: Settings,
    storage: StorageBackend,
    botanical_service: BotanicalIdentificationService,
    ai_orchestrator: AIOrchestrator,
) -> PlantAnalysisDetailResponse:
    """Run CPU/blocking Pillow, storage, botanical ID, AI, and DB persistence in worker thread."""
    pipeline_start = time.perf_counter()
    max_bytes = settings.max_upload_size_bytes

    try:
        processed = validate_and_normalize_image(
            raw_bytes,
            max_size_bytes=max_bytes,
            max_dimension_px=settings.max_image_dimension_px,
            max_pixels=settings.max_image_pixels,
        )
    except ImageValidationError as exc:
        logger.info(
            "Upload validation rejected request_id=%s user_id=%s bytes=%d",
            request_id,
            current_user.id,
            len(raw_bytes),
        )
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc

    analysis = analysis_repository.create_analysis(
        db,
        user_id=current_user.id,
        status="processing",
    )
    storage_key = build_storage_path(
        user_id=current_user.id,
        analysis_id=analysis.id,
        image_id=processed.image_id,
    )

    storage_start = time.perf_counter()
    try:
        stored = storage.save(
            processed.content,
            storage_path=storage_key,
            mime_type=processed.mime_type,
        )
    except StorageError as exc:
        db.rollback()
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
                "Nao foi possivel armazenar a imagem no servico externo de armazenamento. "
                "Tente novamente em instantes."
            ),
        ) from exc

    storage_ms = int((time.perf_counter() - storage_start) * 1000)
    logger.info(
        "Image stored request_id=%s analysis_id=%s user_id=%s backend=%s bytes=%d latency_ms=%d",
        request_id,
        analysis.id,
        current_user.id,
        settings.storage_backend,
        stored.file_size,
        storage_ms,
    )

    try:
        botanical_repository.insert_plant_image(
            db,
            image_id=processed.image_id,
            analysis_id=analysis.id,
            image_type=image_type,
            storage_path=stored.storage_path,
            mime_type=stored.mime_type,
            file_size=stored.file_size,
        )

        botanical_start = time.perf_counter()
        identification = botanical_service.run_identification(
            db,
            analysis_id=analysis.id,
            image_bytes=processed.content,
            mime_type=processed.mime_type,
            image_type=image_type,
        )
        botanical_ms = int((time.perf_counter() - botanical_start) * 1000)

        ai_start = time.perf_counter()
        ai_request = AIAnalysisRequest(
            image_bytes=processed.content,
            mime_type=processed.mime_type,  # type: ignore[arg-type]
            image_type=image_type,
            scientific_name=identification.scientific_name,
            common_name=identification.common_name,
            family=identification.family,
            identification_confidence=(
                float(identification.confidence_score)
                if identification.confidence_score is not None
                else None
            ),
        )
        ai_result = ai_orchestrator.analyze(ai_request)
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
            soil_payload = dict(ai_resp.environment.apparent_soil_characteristics)
            if ai_resp.environment.growth_space_note:
                soil_payload["growth_space_note"] = ai_resp.environment.growth_space_note
            soil_payload["unverifiable_factors"] = ai_resp.unverifiable_factors

            botanical_repository.upsert_health_diagnostic(
                db,
                analysis_id=analysis.id,
                general_health=ai_resp.general_health,
                visible_symptoms=ai_resp.visual_observations,
                possible_diseases=[item.model_dump() for item in ai_resp.hypotheses],
                water_stress_indicators=ai_resp.water_stress_indicators.model_dump(),
                recommendations=ai_resp.recommendations,
                confidence_level=ai_resp.confidence_level,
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
                image_bytes=processed.content,
                image_type=image_type,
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

        analysis_repository.update_analysis_result(
            db,
            analysis_id=analysis.id,
            user_id=current_user.id,
            status=identification.status,
            botanical_species_id=identification.botanical_species_id,
            confidence_score=identification.confidence_score,
        )
        db.commit()
    except HTTPException:
        db.rollback()
        with contextlib.suppress(StorageError):
            storage.delete(stored.storage_path)
        raise
    except Exception as exc:
        db.rollback()
        with contextlib.suppress(StorageError):
            storage.delete(stored.storage_path)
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
                "Erro interno ao processar ou persistir a analise botanica. "
                f"Codigo de rastreamento: {request_id}."
            ),
        ) from exc

    total_ms = int((time.perf_counter() - pipeline_start) * 1000)
    logger.info(
        "Analysis completed request_id=%s analysis_id=%s user_id=%s status=%s "
        "ai_fallback=%s botanical_ms=%d ai_ms=%d total_ms=%d",
        request_id,
        analysis.id,
        current_user.id,
        identification.status,
        ai_result.used_fallback,
        botanical_ms,
        ai_ms,
        total_ms,
    )

    detail = analysis_repository.get_analysis_detail_for_user(
        db,
        analysis_id=analysis.id,
        user_id=current_user.id,
    )
    assert detail is not None
    return _to_detail_response(
        detail,
        api_prefix=settings.api_v1_prefix,
        notice=identification.notice,
    )


@router.post(
    "/upload",
    response_model=PlantAnalysisDetailResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Enviar fotografia segura para identificacao botanica e triagem visual",
)
def upload_and_analyze_plant(
    request: Request,
    file: UploadFile = File(...),
    image_type: AllowedImageType = Form(default="leaf"),
    current_user: UserRecord = Depends(get_current_user),
    db: Session = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
    storage: StorageBackend = Depends(get_storage),
    botanical_service: BotanicalIdentificationService = Depends(get_botanical_service),
    ai_orchestrator: AIOrchestrator = Depends(get_ai_orchestrator),
) -> PlantAnalysisDetailResponse:
    """Validate & normalize uploaded photo, store outside DB, identify species, and persist.

    Declared as a synchronous endpoint so FastAPI runs the entire upload, Pillow, storage,
    botanical, AI, and SQLAlchemy Session lifecycle inside a single worker thread—keeping
    the asyncio event loop responsive without sharing a SQLAlchemy Session across threads.
    """
    request_id = getattr(request.state, "request_id", uuid.uuid4().hex)
    max_bytes = settings.max_upload_size_bytes
    file.file.seek(0)
    raw_bytes = file.file.read(max_bytes + 1)
    if len(raw_bytes) > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"A imagem excede o limite maximo de {settings.max_upload_size_mb} MB.",
        )

    return _execute_upload_pipeline(
        request_id=request_id,
        raw_bytes=raw_bytes,
        image_type=image_type,
        current_user=current_user,
        db=db,
        settings=settings,
        storage=storage,
        botanical_service=botanical_service,
        ai_orchestrator=ai_orchestrator,
    )


@router.get(
    "",
    response_model=PlantAnalysisListResponse,
    summary="Listar analises pertencentes exclusivamente ao usuario autenticado",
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
    summary="Consultar uma analise especifica do usuario autenticado",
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
            detail="Analise nao encontrada.",
        )
    return _to_detail_response(detail, api_prefix=settings.api_v1_prefix)


@router.get(
    "/{analysis_id}/images/{image_id}",
    summary="Baixar imagem autenticada pertencente a uma analise do usuario",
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
            detail="Imagem nao encontrada.",
        )

    try:
        binary = storage.read(image_row.storage_path)
    except StorageNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Arquivo de imagem indisponivel no storage atual.",
        ) from exc
    except StorageError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Nao foi possivel recuperar a imagem no servico de armazenamento.",
        ) from exc

    return Response(
        content=binary,
        media_type=image_row.mime_type,
        headers={"Cache-Control": "private, max-age=300"},
    )
