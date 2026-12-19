"""Strict Pydantic v2 input/output contracts for FolhaLab multimodal AI analysis."""

from dataclasses import dataclass, field
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

DEFAULT_SCIENTIFIC_LIMITATION = (
    "Esta analise visual e baseada exclusivamente na fotografia enviada. "
    "Fotografias nao permitem medir diretamente pH, umidade real, nutrientes ou "
    "composicao quimica do solo, nem substituem exames laboratoriais ou avaliacao presencial."
)

DEFAULT_UNVERIFIABLE_FACTORS = [
    "pH do solo ou substrato",
    "umidade real nas camadas internas do substrato",
    "composicao quimica e niveis exatos de nutrientes",
    "confirmacao laboratorial de patogenos ou pragas microscopicas",
]


class AIAnalysisRequest(BaseModel):
    """Validated input passed from the botanical pipeline to the AI layer."""

    model_config = ConfigDict(arbitrary_types_allowed=True)

    image_bytes: bytes = Field(min_length=12)
    mime_type: Literal["image/jpeg", "image/png", "image/webp"] = "image/jpeg"
    image_type: str = Field(default="leaf", min_length=1, max_length=32)
    scientific_name: str | None = None
    common_name: str | None = None
    family: str | None = None
    identification_confidence: float | None = Field(default=None, ge=0.0, le=1.0)


class AIHypothesisItem(BaseModel):
    """An explicitly unconfirmed visual hypothesis (never a confirmed diagnosis)."""

    category: str = Field(min_length=2, max_length=80)
    label: str = Field(min_length=3, max_length=280)
    certainty: Literal["hipotese_visual_nao_confirmada"] = "hipotese_visual_nao_confirmada"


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
    """Strict 4-part scientific output contract validated for every AI response.

    Enforces separation between:
    1. visual_observations (Observacao visual)
    2. hypotheses + water_stress_indicators (Hipotese)
    3. recommendations + environment.cultivation_recommendations (Recomendacao)
    4. limitations + unverifiable_factors (Limitacoes e incertezas)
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
    visual_observations: list[str] = Field(min_length=1, max_length=10)
    hypotheses: list[AIHypothesisItem] = Field(default_factory=list, max_length=8)
    water_stress_indicators: AIWaterStressSignal
    recommendations: list[str] = Field(min_length=1, max_length=10)
    environment: AIEnvironmentAssessment
    limitations: str = Field(min_length=20, max_length=1200)
    unverifiable_factors: list[str] = Field(
        default_factory=lambda: list(DEFAULT_UNVERIFIABLE_FACTORS),
        max_length=10,
    )

    @field_validator("visual_observations", "recommendations")
    @classmethod
    def strip_empty_strings(cls, items: list[str]) -> list[str]:
        cleaned = [item.strip() for item in items if isinstance(item, str) and item.strip()]
        if not cleaned:
            raise ValueError("Lista obrigatoria nao pode estar vazia.")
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


@dataclass(frozen=True)
class AIOrchestrationResult:
    """Result returned by AIOrchestrator to the botanical upload pipeline."""

    response: AIResponseSchema | None
    usage: AIUsageMetadata | None
    logs: list[AIExecutionLog] = field(default_factory=list)
    used_fallback: bool = False
    degraded_reason: str | None = None
