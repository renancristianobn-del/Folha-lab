"""Typed contracts for species-conditioned scientific botanical knowledge (RAG)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

SourceTier = Literal["institutional_curated", "peer_reviewed_api", "taxonomic_authority"]
KnowledgeTopic = Literal[
    "taxonomy",
    "morphology",
    "diseases",
    "pests",
    "nutritional_deficiencies",
    "cultivation",
]


@dataclass(frozen=True)
class ScientificReference:
    """A verifiable scientific/institutional reference with source, URL, and consultation date."""

    ref_id: str
    source_name: str
    source_tier: SourceTier
    topic: KnowledgeTopic
    title: str
    url: str
    retrieved_at: str  # ISO-8601 UTC date/timestamp
    summary: str | None = None

    def to_dict(self) -> dict[str, object]:
        return {
            "ref_id": self.ref_id,
            "source_name": self.source_name,
            "source_tier": self.source_tier,
            "topic": self.topic,
            "title": self.title,
            "url": self.url,
            "retrieved_at": self.retrieved_at,
            "summary": self.summary,
        }


@dataclass(frozen=True)
class SpeciesKnowledgeContext:
    """Species-specific botanical & phytosanitary knowledge grounded in identifiable sources."""

    scientific_name: str
    family: str | None = None
    gbif_taxon_key: int | None = None
    morphology_notes: list[str] = field(default_factory=list)
    common_diseases: list[str] = field(default_factory=list)
    common_pests: list[str] = field(default_factory=list)
    nutritional_profiles: dict[str, str] = field(default_factory=dict)
    cultivation_notes: list[str] = field(default_factory=list)
    references: list[ScientificReference] = field(default_factory=list)
    cache_hit: bool = False
    warnings: list[str] = field(default_factory=list)
    provider_logs: list[dict[str, object]] = field(default_factory=list)

    def to_prompt_context(self) -> str:
        """Render concise, citation-tagged scientific context for multimodal AI prompting."""
        if not self.references and not self.morphology_notes:
            return ""

        lines = [
            f"CONHECIMENTO CIENTÍFICO RECUPERADO PARA {self.scientific_name}"
            + (f" (família {self.family})" if self.family else "")
            + ":"
        ]
        if self.morphology_notes:
            lines.append("- Morfologia diagnóstica: " + "; ".join(self.morphology_notes[:4]))
        if self.common_diseases:
            lines.append(
                "- Doenças documentadas na espécie: " + "; ".join(self.common_diseases[:5])
            )
        if self.common_pests:
            lines.append("- Pragas documentadas na espécie: " + "; ".join(self.common_pests[:5]))
        if self.nutritional_profiles:
            nutr_items = [
                f"{nutrient}: {desc}"
                for nutrient, desc in list(self.nutritional_profiles.items())[:6]
            ]
            lines.append("- Perfis nutricionais conhecidos na cultura: " + "; ".join(nutr_items))
        if self.references:
            lines.append("- Referências disponíveis (cite APENAS usando estes ref_id exatos):")
            for ref in self.references[:6]:
                lines.append(f"  * [{ref.ref_id}] {ref.source_name}: {ref.title} ({ref.url})")
        return "\n".join(lines)
