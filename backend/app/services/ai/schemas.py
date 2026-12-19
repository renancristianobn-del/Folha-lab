"""Strict Pydantic v2 input/output contracts for FolhaLab Phase 7 multimodal AI analysis."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

DEFAULT_SCIENTIFIC_LIMITATION = (
    "Esta análise visual é baseada exclusivamente nas fotografias enviadas. "
    "Fotografias não permitem medir diretamente pH, umidade real, nutrientes ou "
    "composição química do solo, nem substituem exames laboratoriais ou avaliação presencial."
)

DEFAULT_UNVERIFIABLE_FACTORS = [
    "pH do solo ou substrato",
    "umidade real nas camadas internas do substrato",
    "composição química e níveis exatos de nutrientes",
    "confirmação laboratorial de patógenos ou pragas microscópicas",
]


class AIAnalysisRequest(BaseModel):
    """Validated input passed from the botanical pipeline to the multimodal AI layer."""

    model_config = ConfigDict(arbitrary_types_allowed=True)

    image_bytes: bytes = Field(min_length=12)
    mime_type: Literal["image/jpeg", "image/png", "image/webp"] = "image/jpeg"
    image_type: str = Field(default="leaf", min_length=1, max_length=32)
    overview_image_bytes: bytes | None = None
    overview_mime_type: Literal["image/jpeg", "image/png", "image/webp"] | None = None
    scientific_name: str | None = None
    common_name: str | None = None
    family: str | None = None
    identification_confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    confidence_tier: str | None = None
    user_declared_species: str | None = None
    divergence_detected: bool = False
    quality_notes: list[str] = Field(default_factory=list)
    scientific_knowledge_context: str | None = None


class AIMorphologicalProfile(BaseModel):
    """Stage A — Objective observable morphological traits across both photographs."""

    model_config = ConfigDict(extra="ignore")

    leaf_shape: str = Field(default="Não claramente discernível nas fotografias", max_length=240)
    coloration: str = Field(default="Não claramente discernível", max_length=240)
    visual_texture: str = Field(default="Não claramente discernível", max_length=240)
    venation: str = Field(default="Nervuras pouco visíveis ou fora de foco", max_length=240)
    margins: str = Field(default="Margens não claramente discerníveis", max_length=240)
    leaf_arrangement: str = Field(
        default="Disposição foliar não claramente visível",
        max_length=240,
    )
    plant_structure: str = Field(default="Estrutura geral pouco visível", max_length=240)
    apparent_growth_stage: str = Field(
        default="Não determinável com segurança",
        max_length=160,
    )
    cross_photo_compatibility: str = Field(
        default="Compatibilidade entre as fotografias não avaliada",
        max_length=260,
    )
    morphological_species_compatibility: Literal[
        "compatible",
        "uncertain",
        "contradictory",
        "not_evaluated",
    ] = "not_evaluated"
    morphological_compatibility_rationale: str = Field(
        default="Compatibilidade morfológica com a espécie candidata não avaliada.",
        max_length=320,
    )


class AIHypothesisItem(BaseModel):
    """Stage C — Structured phytosanitary hypothesis with supporting/contrary evidence."""

    model_config = ConfigDict(extra="ignore")

    category: str = Field(min_length=2, max_length=80)
    label: str = Field(min_length=3, max_length=280)
    certainty: Literal["hipotese_visual_nao_confirmada"] = "hipotese_visual_nao_confirmada"
    qualitative_confidence: Literal["low", "medium", "high"] = "low"
    supporting_symptoms: list[str] = Field(default_factory=list, max_length=6)
    non_matching_symptoms: list[str] = Field(default_factory=list, max_length=6)
    other_possible_causes: list[str] = Field(default_factory=list, max_length=6)
    confirmation_method: str | None = Field(default=None, max_length=320)
    reference_ids: list[str] = Field(default_factory=list, max_length=6)


class AINutritionalHypothesis(BaseModel):
    """Stage D — Species-specific nutritional hypothesis (never recommending dosages)."""

    model_config = ConfigDict(extra="ignore")

    nutrient: str = Field(min_length=1, max_length=80)
    leaf_age_affected: str = Field(default="Não determinável", max_length=120)
    symptom_pattern: str = Field(min_length=3, max_length=300)
    status: Literal[
        "compatible_symptom",
        "hypothesis",
        "requires_lab_confirmation",
    ] = "hypothesis"
    qualitative_confidence: Literal["low", "medium", "high"] = "low"
    supporting_symptoms: list[str] = Field(default_factory=list, max_length=5)
    non_matching_symptoms: list[str] = Field(default_factory=list, max_length=5)
    confirmation_method: str = Field(
        default=(
            "Confirmar com análise foliar ou de solo em laboratório antes de corrigir adubação."
        ),
        max_length=320,
    )
    reference_ids: list[str] = Field(default_factory=list, max_length=5)


class AIAlternativeHypothesis(BaseModel):
    """Alternative abiotic/management/taxonomic explanation for observed signs."""

    model_config = ConfigDict(extra="ignore")

    cause: str = Field(min_length=2, max_length=140)
    rationale: str = Field(min_length=5, max_length=320)
    qualitative_confidence: Literal["low", "medium", "high"] = "low"


class AIWaterStressSignal(BaseModel):
    """Visual water-stress screening note (never prescribing exact irrigation from a photo)."""

    assessment: str = Field(min_length=2, max_length=80)
    visual_note: str = Field(min_length=5, max_length=500)


class AIEnvironmentAssessment(BaseModel):
    """Structured visual evaluation of lighting, substrate appearance, drainage, and space."""

    lighting_assessment: str = Field(min_length=3, max_length=64)
    drainage_assessment: str = Field(min_length=3, max_length=64)
    apparent_soil_characteristics: dict[str, Any] = Field(default_factory=dict)
    growth_space_note: str | None = Field(default=None, max_length=300)
    cultivation_recommendations: list[str] = Field(default_factory=list, max_length=8)

    @field_validator("lighting_assessment", "drainage_assessment", mode="before")
    @classmethod
    def clamp_varchar_64(cls, value: Any) -> str:
        """Keep database VARCHAR(64) compatibility without losing clarity."""
        cleaned = " ".join(str(value or "").strip().split())
        if len(cleaned) <= 64:
            return cleaned
        return cleaned[:61].rstrip() + "..."


class AIResponseSchema(BaseModel):
    """Strict scientific output contract validated for every multimodal AI response.

    Enforces separation between:
    - Stage A: morphological_profile
    - Stage B: visual_observations (strictly observed in the images)
    - Stage C: hypotheses (diseases, pests, abiotic stresses) + water_stress_indicators
    - Stage D: nutritional_hypotheses (species-conditioned, zero dosage prescriptions)
    - Plus: alternative_hypotheses, recommendations, limitations, unverifiable_factors
    """

    model_config = ConfigDict(extra="ignore")

    is_inconclusive: bool = False
    general_health: Literal[
        "healthy",
        "mild_stress",
        "moderate_stress",
        "severe_stress",
        "inconclusive",
    ]
    confidence_level: Literal["low", "medium", "high"]
    morphological_profile: AIMorphologicalProfile = Field(default_factory=AIMorphologicalProfile)
    visual_observations: list[str] = Field(min_length=1, max_length=12)
    hypotheses: list[AIHypothesisItem] = Field(default_factory=list, max_length=8)
    nutritional_hypotheses: list[AINutritionalHypothesis] = Field(
        default_factory=list,
        max_length=6,
    )
    alternative_hypotheses: list[AIAlternativeHypothesis] = Field(
        default_factory=list,
        max_length=6,
    )
    water_stress_indicators: AIWaterStressSignal
    recommendations: list[str] = Field(min_length=1, max_length=10)
    environment: AIEnvironmentAssessment
    limitations: str = Field(min_length=20, max_length=1400)
    unverifiable_factors: list[str] = Field(
        default_factory=lambda: list(DEFAULT_UNVERIFIABLE_FACTORS),
        max_length=10,
    )

    @field_validator("visual_observations", "recommendations")
    @classmethod
    def strip_empty_strings(cls, items: list[str]) -> list[str]:
        cleaned = [item.strip() for item in items if isinstance(item, str) and item.strip()]
        if not cleaned:
            raise ValueError("Lista obrigatória não pode estar vazia.")
        return cleaned

    @field_validator("unverifiable_factors")
    @classmethod
    def ensure_unverifiable_factors(cls, items: list[str]) -> list[str]:
        cleaned = [item.strip() for item in items if isinstance(item, str) and item.strip()]
        return cleaned or list(DEFAULT_UNVERIFIABLE_FACTORS)


class AIUsageMetadata(BaseModel):
    """Safe operational metadata returned alongside a validated AI response."""

    provider: Literal["gemini", "grok"]
    model: str
    latency_ms: int = Field(ge=0)
    attempts: int = Field(default=1, ge=1)
    used_fallback: bool = False
    input_tokens: int | None = Field(default=None, ge=0)
    output_tokens: int | None = Field(default=None, ge=0)


@dataclass(frozen=True)
class AIExecutionLog:
    """Telemetry record mapped directly to `ai_provider_logs` (zero secrets/PII)."""

    provider: Literal["gemini", "grok"]
    model: str
    operation: str
    status: Literal["success", "fallback_success", "error", "timeout", "rate_limited"]
    latency_ms: int
    error_category: str | None = None
    attempt: int = 1
    is_fallback: bool = False
    http_status: int | None = None
    schema_valid: bool = False
    diagnostic_detail: str | None = None


@dataclass(frozen=True)
class AIOrchestrationResult:
    """Result returned by AIOrchestrator to the botanical upload pipeline."""

    response: AIResponseSchema | None
    usage: AIUsageMetadata | None
    logs: list[AIExecutionLog] = field(default_factory=list)
    used_fallback: bool = False
    degraded_reason: str | None = None
    total_latency_ms: int = 0
    request_id: str | None = None
