"""Taxonomic reconciliation engine comparing visual candidates, GBIF taxonomy, image quality,
and optional user-declared plant hypotheses without artificially biasing identification.
"""

from __future__ import annotations

import unicodedata
from dataclasses import dataclass, field
from typing import Literal

from app.integrations.gbif.client import TaxonomicEnrichmentResult
from app.integrations.plantnet.client import BotanicalCandidate
from app.services.image_processing.quality import ImageQualityReport

# Reference common-name index (Portuguese / English) strictly for comparing user hypotheses
# against taxonomic authorities (GBIF). Never used to fabricate visual classifications.
COMMON_NAME_TO_SCIENTIFIC: dict[str, str] = {
    "alface": "Lactuca sativa",
    "alface americana": "Lactuca sativa",
    "alface-americana": "Lactuca sativa",
    "alface crespa": "Lactuca sativa",
    "alface lisa": "Lactuca sativa",
    "alface romana": "Lactuca sativa",
    "lettuce": "Lactuca sativa",
    "iceberg lettuce": "Lactuca sativa",
    "mastruco": "Lepidium sativum",
    "agriao de jardim": "Lepidium sativum",
    "garden cress": "Lepidium sativum",
    "rucula": "Eruca vesicaria",
    "arugula": "Eruca vesicaria",
    "tomate": "Solanum lycopersicum",
    "tomateiro": "Solanum lycopersicum",
    "tomato": "Solanum lycopersicum",
    "manjericao": "Ocimum basilicum",
    "basil": "Ocimum basilicum",
    "costela de adao": "Monstera deliciosa",
    "costela-de-adao": "Monstera deliciosa",
    "pimentao": "Capsicum annuum",
    "pimenta": "Capsicum annuum",
    "feijao": "Phaseolus vulgaris",
    "feijoeiro": "Phaseolus vulgaris",
    "morango": "Fragaria x ananassa",
    "morangueiro": "Fragaria x ananassa",
    "couve": "Brassica oleracea",
    "brocolis": "Brassica oleracea",
    "repolho": "Brassica oleracea",
    "hortela": "Mentha spicata",
    "alecrim": "Salvia rosmarinus",
    "salsa": "Petroselinum crispum",
    "salsinha": "Petroselinum crispum",
    "coentro": "Coriandrum sativum",
    "espinafre": "Spinacia oleracea",
    "cebolinha": "Allium fistulosum",
}


def normalize_taxon_text(value: str | None) -> str:
    """Lowercase, strip accents, punctuation, and collapse whitespace for fair comparisons."""
    if not value:
        return ""
    decomposed = unicodedata.normalize("NFD", value)
    ascii_only = "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")
    cleaned = ascii_only.lower().replace("-", " ").replace("_", " ")
    return " ".join(cleaned.split())


def resolve_common_name_hint(common_name: str | None) -> str | None:
    """Resolve a known vernacular name to its canonical scientific name for GBIF validation."""
    norm = normalize_taxon_text(common_name)
    if not norm:
        return None
    if norm in COMMON_NAME_TO_SCIENTIFIC:
        return COMMON_NAME_TO_SCIENTIFIC[norm]
    for key, sci in COMMON_NAME_TO_SCIENTIFIC.items():
        if key in norm or norm in key:
            return sci
    return None


@dataclass(frozen=True)
class UserPlantHypothesis:
    """Optional contextual identification provided by the user (treated strictly as hypothesis)."""

    common_name: str | None = None
    scientific_name: str | None = None
    cultivar: str | None = None

    @property
    def is_provided(self) -> bool:
        return bool(
            (self.common_name and self.common_name.strip())
            or (self.scientific_name and self.scientific_name.strip())
            or (self.cultivar and self.cultivar.strip())
        )

    @property
    def display_label(self) -> str:
        parts = [
            p.strip()
            for p in (self.common_name, self.scientific_name, self.cultivar)
            if p and p.strip()
        ]
        return " · ".join(parts)


@dataclass(frozen=True)
class MultimodalMorphologyEvidence:
    """Single independent multimodal AI morphological verification signal (Gemini OR Grok).

    Never aggregates two correlated LLM outputs; absence (`unavailable`) explicitly
    reduces support and is never treated as agreement.
    """

    provider_used: Literal["gemini", "grok", "none"] = "none"
    species_compatibility: Literal["compatible", "uncertain", "contradictory", "unavailable"] = (
        "unavailable"
    )
    cross_photo_compatible: bool | None = None
    rationale: str | None = None


DEFAULT_CALIBRATION_NOTE = (
    "Probabilidade calibrada indisponível até validação empírica sobre corpus fotográfico "
    "rotulado por especialistas. O score Pl@ntNet e o índice de sustentação não equivalem "
    "a probabilidade estatística calibrada de acerto."
)


@dataclass(frozen=True)
class TaxonomicReconciliationReport:
    """Auditable botanical reconciliation separating raw score, evidence support, & calibration."""

    status: Literal["completed", "inconclusive"]
    confidence_tier: Literal["high", "moderate", "low", "inconclusive"]
    raw_provider_score: float | None
    top_margin: float | None
    divergence_detected: bool
    user_alignment: Literal[
        "not_provided",
        "concordant",
        "partial_match",
        "divergent",
        "unverified_user_name",
    ]
    user_declared_resolved_scientific_name: str | None
    user_declared_resolved_family: str | None
    favorable_evidence: list[str] = field(default_factory=list)
    contrary_evidence: list[str] = field(default_factory=list)
    limitations: list[str] = field(default_factory=list)
    requires_new_photos: bool = False
    summary_notice: str = ""
    evidence_support_index: float = 0.0
    calibrated_probability: float | None = None
    calibration_status: Literal[
        "not_empirically_validated",
        "experimental",
        "empirically_validated",
    ] = "not_empirically_validated"
    calibration_note: str = DEFAULT_CALIBRATION_NOTE
    missing_evidences: list[str] = field(default_factory=list)
    evidence_breakdown: dict[str, object] = field(default_factory=dict)

    def to_dict(self) -> dict[str, object]:
        return {
            "status": self.status,
            "confidence_tier": self.confidence_tier,
            "raw_provider_score": self.raw_provider_score,
            "top_margin": self.top_margin,
            "evidence_support_index": self.evidence_support_index,
            "calibrated_probability": self.calibrated_probability,
            "calibration_status": self.calibration_status,
            "calibration_note": self.calibration_note,
            "missing_evidences": list(self.missing_evidences),
            "evidence_breakdown": dict(self.evidence_breakdown),
            "divergence_detected": self.divergence_detected,
            "user_alignment": self.user_alignment,
            "user_declared_resolved_scientific_name": self.user_declared_resolved_scientific_name,
            "user_declared_resolved_family": self.user_declared_resolved_family,
            "favorable_evidence": list(self.favorable_evidence),
            "contrary_evidence": list(self.contrary_evidence),
            "limitations": list(self.limitations),
            "requires_new_photos": self.requires_new_photos,
            "summary_notice": self.summary_notice,
        }


def _taxonomic_distance(
    top: BotanicalCandidate,
    second: BotanicalCandidate | None,
    canonical_family: str | None,
    canonical_genus: str | None,
) -> Literal["single_candidate", "same_genus", "same_family", "different_family"]:
    if second is None:
        return "single_candidate"
    top_genus = normalize_taxon_text(canonical_genus or top.genus)
    if not top_genus and top.scientific_name:
        top_genus = normalize_taxon_text(top.scientific_name.split()[0])
    sec_genus = normalize_taxon_text(second.genus)
    if not sec_genus and second.scientific_name:
        sec_genus = normalize_taxon_text(second.scientific_name.split()[0])
    if top_genus and sec_genus and top_genus == sec_genus:
        return "same_genus"
    top_fam = normalize_taxon_text(canonical_family or top.family)
    sec_fam = normalize_taxon_text(second.family)
    if top_fam and sec_fam and top_fam == sec_fam:
        return "same_family"
    return "different_family"


def _match_user_against_candidate(
    *,
    user_hypothesis: UserPlantHypothesis,
    user_resolved_sci: str | None,
    user_resolved_family: str | None,
    top_scientific: str,
    top_common: str | None,
    top_family: str | None,
    top_genus: str | None,
    gbif_result: TaxonomicEnrichmentResult | None,
) -> Literal["concordant", "partial_match", "divergent", "unverified_user_name"]:
    norm_top_sci = normalize_taxon_text(top_scientific)
    norm_top_genus = normalize_taxon_text(top_genus) or (
        norm_top_sci.split(" ")[0] if norm_top_sci else ""
    )
    norm_top_family = normalize_taxon_text(top_family)

    candidate_names: set[str] = {norm_top_sci}
    if top_common:
        candidate_names.add(normalize_taxon_text(top_common))
    if gbif_result and gbif_result.matched:
        if gbif_result.accepted_scientific_name:
            candidate_names.add(normalize_taxon_text(gbif_result.accepted_scientific_name))
        for syn in gbif_result.synonyms:
            candidate_names.add(normalize_taxon_text(syn))
        for vern in gbif_result.vernacular_names:
            candidate_names.add(normalize_taxon_text(vern))
    candidate_names.discard("")

    user_terms = {
        normalize_taxon_text(user_hypothesis.scientific_name),
        normalize_taxon_text(user_hypothesis.common_name),
        normalize_taxon_text(user_resolved_sci),
    }
    user_terms.discard("")

    if not user_terms:
        return "unverified_user_name"

    # 1. Exact species / synonym / verified vernacular concordance
    for term in user_terms:
        if term in candidate_names:
            return "concordant"
        if norm_top_sci and (
            term.startswith(norm_top_sci + " ") or norm_top_sci.startswith(term + " ")
        ):
            return "concordant"

    # 2. Same genus or same family (partial taxonomic overlap, e.g., related cultivar/family)
    norm_user_sci = normalize_taxon_text(user_resolved_sci or user_hypothesis.scientific_name)
    norm_user_genus = norm_user_sci.split(" ")[0] if norm_user_sci else ""
    norm_user_family = normalize_taxon_text(user_resolved_family)

    if norm_user_genus and norm_top_genus and norm_user_genus == norm_top_genus:
        return "partial_match"
    if norm_user_family and norm_top_family and norm_user_family == norm_top_family:
        return "partial_match"

    # 3. Resolved user species belongs to a different species/family than visual top candidate
    if norm_user_sci or user_hypothesis.common_name:
        return "divergent"
    return "unverified_user_name"


def reconcile_identifications(
    *,
    candidates: list[BotanicalCandidate],
    top_gbif: TaxonomicEnrichmentResult | None,
    user_hypothesis: UserPlantHypothesis | None,
    user_gbif: TaxonomicEnrichmentResult | None,
    detail_quality: ImageQualityReport | None,
    overview_quality: ImageQualityReport | None,
    min_confidence: float = 0.35,
    high_confidence_threshold: float = 0.70,
    min_margin: float = 0.12,
    dual_photo_provided: bool = False,
    multimodal_evidence: MultimodalMorphologyEvidence | None = None,
) -> TaxonomicReconciliationReport:
    """Reconcile visual candidates, GBIF taxonomy, image quality, and user hypothesis."""
    favorable: list[str] = []
    contrary: list[str] = []
    limitations: list[str] = [
        "A pontuação bruta do classificador visual (Pl@ntNet) representa similaridade estatística "
        "no conjunto de referência e não equivale a certeza taxonômica absoluta.",
        "Estágios vegetativos iniciais (plântulas e mudas jovens) apresentam alta sobreposição "
        "morfológica entre famílias botânicas distintas.",
    ]

    user_resolved_sci = (
        user_gbif.scientific_name
        if user_gbif and user_gbif.matched and user_gbif.scientific_name
        else (
            user_hypothesis.scientific_name.strip()
            if user_hypothesis and user_hypothesis.scientific_name
            else resolve_common_name_hint(user_hypothesis.common_name if user_hypothesis else None)
        )
    )
    user_resolved_family = (
        user_gbif.family if user_gbif and user_gbif.matched else None
    )

    if dual_photo_provided:
        favorable.append(
            "Análise executada com par fotográfico complementar "
            "(detalhamento foliar + visão geral)."
        )
    else:
        limitations.append(
            "Apenas uma fotografia disponível; a ausência de visão complementar "
            "reduz a confiabilidade."
        )

    # Evaluate photographic quality constraints
    quality_degraded = False
    quality_unusable = False
    for q in (detail_quality, overview_quality):
        if q is None:
            continue
        if not q.is_usable:
            quality_unusable = True
            quality_degraded = True
            contrary.extend(q.warnings)
        elif not q.can_identify_reliably:
            quality_degraded = True
            contrary.extend(q.warnings)
        elif q.warnings:
            limitations.extend(q.warnings)

    if detail_quality is not None and detail_quality.foliage_coverage < 0.12:
        quality_degraded = True
        foliage_pct = round(detail_quality.foliage_coverage * 100)
        contrary.append(
            f"Baixa cobertura foliar na foto de detalhamento ({foliage_pct}%); "
            "características diagnósticas de nervuras e margens podem estar insuficientes."
        )

    if not candidates:
        return TaxonomicReconciliationReport(
            status="inconclusive",
            confidence_tier="inconclusive",
            raw_provider_score=None,
            top_margin=None,
            divergence_detected=False,
            user_alignment=(
                "unverified_user_name"
                if user_hypothesis and user_hypothesis.is_provided
                else "not_provided"
            ),
            user_declared_resolved_scientific_name=user_resolved_sci,
            user_declared_resolved_family=user_resolved_family,
            favorable_evidence=favorable,
            contrary_evidence=contrary
            + ["O classificador visual não retornou espécies candidatas com evidência mínima."],
            limitations=limitations,
            requires_new_photos=True,
            summary_notice=(
                "Identificação não conclusiva: não houve correspondência visual suficiente "
                "para confirmar a espécie. Envie fotografias mais nítidas e aproximadas das folhas."
            ),
        )

    top = candidates[0]
    second_score = candidates[1].confidence_score if len(candidates) > 1 else 0.0
    raw_score = round(top.confidence_score, 4)
    margin = round(max(0.0, top.confidence_score - second_score), 4)

    canonical_sci = (
        top_gbif.scientific_name
        if top_gbif and top_gbif.matched and top_gbif.scientific_name
        else top.scientific_name
    )
    canonical_family = (
        (top_gbif.family if top_gbif and top_gbif.matched else None) or top.family
    )
    canonical_genus = (
        (top_gbif.genus if top_gbif and top_gbif.matched else None) or top.genus
    )

    if raw_score >= high_confidence_threshold:
        favorable.append(
            f"Correspondência visual elevada no Pl@ntNet para {canonical_sci} "
            f"(score bruto: {round(raw_score * 100)}%)."
        )
    elif raw_score >= min_confidence:
        favorable.append(
            f"Correspondência visual moderada no Pl@ntNet para {canonical_sci} "
            f"(score bruto: {round(raw_score * 100)}%)."
        )
    else:
        contrary.append(
            f"Score bruto do Pl@ntNet ({round(raw_score * 100)}%) abaixo do limiar mínimo "
            f"de sustentação ({round(min_confidence * 100)}%)."
        )

    if len(candidates) > 1:
        if margin >= min_margin:
            favorable.append(
                f"Margem clara em relação à segunda candidata ({candidates[1].scientific_name}: "
                f"{round(second_score * 100)}%)."
            )
        else:
            contrary.append(
                f"Baixa separação entre candidatas visuais ({canonical_sci} vs. "
                f"{candidates[1].scientific_name}; margem de {round(margin * 100)} p.p.)."
            )

    if top_gbif and top_gbif.matched:
        status_note = f" (status {top_gbif.taxonomic_status})" if top_gbif.taxonomic_status else ""
        favorable.append(
            f"Nomenclatura validada na base taxonômica GBIF{status_note}"
            + (f" — família {canonical_family}." if canonical_family else ".")
        )
    else:
        limitations.append(
            "Não foi possível confirmar a nomenclatura aceita no GBIF nesta consulta."
        )

    # Compare against optional user-declared plant hypothesis
    divergence_detected = False
    user_alignment: Literal[
        "not_provided",
        "concordant",
        "partial_match",
        "divergent",
        "unverified_user_name",
    ] = "not_provided"

    if user_hypothesis and user_hypothesis.is_provided:
        user_alignment = _match_user_against_candidate(
            user_hypothesis=user_hypothesis,
            user_resolved_sci=user_resolved_sci,
            user_resolved_family=user_resolved_family,
            top_scientific=canonical_sci,
            top_common=top.common_name,
            top_family=canonical_family,
            top_genus=canonical_genus,
            gbif_result=top_gbif,
        )
        if user_alignment == "concordant":
            favorable.append(
                f"Hipótese informada pelo usuário ({user_hypothesis.display_label}) é "
                f"compatível com a espécie visualmente identificada ({canonical_sci})."
            )
        elif user_alignment == "partial_match":
            limitations.append(
                f"A espécie informada ({user_hypothesis.display_label}) pertence ao mesmo grupo "
                f"taxonômico de {canonical_sci}, exigindo verificação de variedade/cultivar."
            )
        elif user_alignment == "divergent":
            divergence_detected = True
            expected_desc = user_hypothesis.display_label
            if user_resolved_sci and (
                normalize_taxon_text(user_resolved_sci)
                not in normalize_taxon_text(expected_desc)
            ):
                expected_desc += f" → {user_resolved_sci}"
            if user_resolved_family:
                expected_desc += f" (família {user_resolved_family})"
            contrary.append(
                f"Divergência taxonômica detectada: usuário informou '{expected_desc}', "
                f"enquanto a correspondência visual independente sugeriu {canonical_sci}"
                + (f" (família {canonical_family})" if canonical_family else "")
                + ". Nenhuma das hipóteses foi promovida como confirmação definitiva sem "
                "evidência morfológica suficiente."
            )

    # Evaluate multimodal morphological verification (independent single-LLM evidence, if run)
    missing_evidences: list[str] = []
    if not dual_photo_provided:
        missing_evidences.append("Fotografia complementar (visão geral/detalhamento ausente)")
    if not (top_gbif and top_gbif.matched):
        missing_evidences.append("Validação nomenclatural GBIF indisponível")

    mm_compat = (
        multimodal_evidence.species_compatibility if multimodal_evidence is not None else None
    )
    mm_provider = multimodal_evidence.provider_used if multimodal_evidence is not None else "none"
    mm_cross_ok = (
        multimodal_evidence.cross_photo_compatible if multimodal_evidence is not None else None
    )
    multimodal_contradiction = False
    multimodal_missing = False

    if multimodal_evidence is not None:
        if mm_compat == "compatible":
            label = "Gemini" if mm_provider == "gemini" else "Grok (fallback)"
            favorable.append(
                f"Compatibilidade morfológica confirmada pela análise multimodal ({label})."
            )
            if mm_cross_ok is False:
                contrary.append(
                    "Incompatibilidade aparente entre a Fotografia A e a Fotografia B."
                )
        elif mm_compat == "uncertain":
            limitations.append(
                "A análise multimodal considerou os traços morfológicos inconclusivos para "
                "confirmação definitiva da espécie."
            )
        elif mm_compat == "contradictory":
            multimodal_contradiction = True
            contrary.append(
                "A análise morfológica multimodal apontou contradição entre os traços visíveis "
                f"e a espécie candidata ({canonical_sci})."
            )
        else:
            multimodal_missing = True
            missing_evidences.append(
                "Verificação morfológica multimodal (Gemini/Grok indisponíveis nesta execução)"
            )
            limitations.append(
                "Análise morfológica multimodal indisponível nesta execução; ausência de "
                "verificação visual independente reduz a sustentação final."
            )

    # Compute transparent, non-double-counting Evidence Support Index (0.0 .. 1.0)
    second_cand = candidates[1] if len(candidates) > 1 else None
    third_score = round(candidates[2].confidence_score, 4) if len(candidates) > 2 else None
    taxonomic_dist = _taxonomic_distance(top, second_cand, canonical_family, canonical_genus)

    visual_component = min(0.50, max(0.0, raw_score * 0.50))
    margin_component = min(0.15, max(0.0, (margin / 0.40) * 0.15))
    if taxonomic_dist == "same_genus" and margin < 0.25:
        margin_component *= 0.80
    photo_component = (0.08 if dual_photo_provided else 0.02) + (
        0.0 if quality_degraded else 0.07
    )
    gbif_component = (
        0.05
        if (top_gbif and top_gbif.matched and top_gbif.taxonomic_status == "ACCEPTED")
        else (0.03 if (top_gbif and top_gbif.matched) else 0.0)
    )
    if multimodal_evidence is None:
        # Pre-AI initial pass: reserve 0.15 weight until multimodal confirmation executes
        multimodal_component = 0.0
    elif mm_compat == "compatible":
        multimodal_component = 0.10 if mm_cross_ok is False else 0.15
    elif mm_compat == "uncertain":
        multimodal_component = 0.03
    elif mm_compat == "contradictory":
        multimodal_component = -0.30
    else:
        multimodal_component = 0.0

    penalties = 0.0
    if quality_degraded:
        penalties += 0.20
    if divergence_detected:
        penalties += 0.35
    if mm_cross_ok is False:
        penalties += 0.15

    raw_support = (
        visual_component
        + margin_component
        + photo_component
        + gbif_component
        + multimodal_component
        - penalties
    )
    evidence_support_index = round(min(1.0, max(0.0, raw_support)), 4)

    evidence_breakdown: dict[str, object] = {
        "visual_signal": {
            "provider": "plantnet",
            "top1_score": raw_score,
            "top2_score": round(second_score, 4) if len(candidates) > 1 else None,
            "top3_score": third_score,
            "top1_top2_margin": margin,
            "taxonomic_distance_top1_top2": taxonomic_dist,
            "weight_contribution": round(visual_component + margin_component, 4),
        },
        "photographic_evidence": {
            "dual_photo_provided": dual_photo_provided,
            "detail_quality_tier": detail_quality.quality_tier if detail_quality else None,
            "overview_quality_tier": overview_quality.quality_tier if overview_quality else None,
            "quality_degraded": quality_degraded,
            "weight_contribution": round(photo_component, 4),
        },
        "taxonomic_validation": {
            "provider": "gbif",
            "matched": bool(top_gbif and top_gbif.matched),
            "taxonomic_status": top_gbif.taxonomic_status if top_gbif else None,
            "is_visual_confirmation": False,
            "weight_contribution": round(gbif_component, 4),
        },
        "multimodal_morphology": {
            "provider_used": mm_provider,
            "species_compatibility": mm_compat or "not_evaluated",
            "cross_photo_compatible": mm_cross_ok,
            "weight_contribution": round(multimodal_component, 4),
        },
        "user_hypothesis_check": {
            "alignment": user_alignment,
            "divergence_detected": divergence_detected,
        },
        "penalties_applied": round(penalties, 4),
        "formula_note": (
            "Índice de sustentação não-aditivo entre provedores (máx. 0,50 visual + "
            "0,15 margem + 0,15 qualidade/par fotográfico + 0,05 nomenclatura GBIF + "
            "0,15 morfologia multimodal única - penalidades). Não equivale a probabilidade "
            "estatística calibrada."
        ),
    }

    # Determine qualitative confidence tier & status (3 primary outcomes + low)
    if quality_unusable or raw_score < min_confidence or multimodal_contradiction:
        status: Literal["completed", "inconclusive"] = "inconclusive"
        tier: Literal["high", "moderate", "low", "inconclusive"] = "inconclusive"
        requires_new_photos = True
    elif divergence_detected:
        # Strict scientific safeguard: taxonomic divergence against user hypothesis prevents
        # high-confidence definitive promotion; if image quality is degraded or score is not
        # overwhelmingly strong, downgrade to inconclusive and ask for closer photos.
        status = "inconclusive"
        tier = "inconclusive" if (quality_degraded or raw_score < 0.85) else "low"
        requires_new_photos = True
    elif quality_degraded:
        # Distant, blurry, or low-foliage photos CANNOT produce high confidence
        status = "inconclusive" if raw_score < 0.80 else "completed"
        tier = "inconclusive" if status == "inconclusive" else "low"
        requires_new_photos = True
    elif raw_score >= high_confidence_threshold and margin >= min_margin and dual_photo_provided:
        status = "completed"
        # Missing multimodal morphology (Gemini + Grok unavailable) caps support at moderate
        if multimodal_missing or mm_compat == "uncertain" or mm_cross_ok is False:
            tier = "moderate"
        else:
            tier = "high" if (top_gbif and top_gbif.matched) else "moderate"
        requires_new_photos = mm_cross_ok is False
    elif raw_score >= min_confidence and margin >= min_margin:
        status = "completed"
        tier = "moderate"
        requires_new_photos = False
    else:
        status = "completed"
        tier = "low"
        requires_new_photos = True

    if divergence_detected:
        summary_notice = (
            f"Divergência taxonômica detectada entre a planta informada "
            f"({user_hypothesis.display_label if user_hypothesis else ''}) e o candidato visual "
            f"({canonical_sci}). Reavalie as evidências morfológicas ou envie novas fotos "
            f"aproximadas das folhas maduras para confirmação."
        )
    elif multimodal_contradiction:
        summary_notice = (
            f"A análise morfológica multimodal encontrou sinais incompatíveis com {canonical_sci}. "
            "A identificação foi mantida como não conclusiva até nova verificação."
        )
    elif status == "inconclusive":
        summary_notice = (
            "Identificação não conclusiva com base nas fotografias atuais. "
            "A qualidade, o distanciamento ou a ambiguidade entre espécies candidatas impedem "
            "confirmar a espécie com segurança."
        )
    elif tier == "low":
        summary_notice = (
            f"Identificação preliminar de baixa sustentação para {canonical_sci}. "
            "Considere enviar fotografias mais próximas das folhas, nervuras e margens."
        )
    elif tier == "moderate":
        if multimodal_missing:
            summary_notice = (
                f"Identificação provável com sustentação moderada para {canonical_sci} "
                "(Pl@ntNet + GBIF; verificação morfológica multimodal indisponível). "
                "O score visual bruto não representa probabilidade calibrada."
            )
        else:
            summary_notice = (
                f"Identificação provável com sustentação moderada para {canonical_sci}. "
                "Recomenda-se confirmação visual em campo; o score bruto não equivale a "
                "probabilidade calibrada."
            )
    else:
        summary_notice = (
            f"Identificação provável com alta sustentação de evidências para {canonical_sci} "
            "(Pl@ntNet multi-imagem, nomenclatura GBIF e análise morfológica convergentes). "
            "Probabilidade estatística calibrada permanece indisponível até validação empírica."
        )

    return TaxonomicReconciliationReport(
        status=status,
        confidence_tier=tier,
        raw_provider_score=raw_score,
        top_margin=margin,
        divergence_detected=divergence_detected,
        user_alignment=user_alignment,
        user_declared_resolved_scientific_name=user_resolved_sci,
        user_declared_resolved_family=user_resolved_family,
        favorable_evidence=favorable,
        contrary_evidence=contrary,
        limitations=limitations,
        requires_new_photos=requires_new_photos,
        summary_notice=summary_notice,
        evidence_support_index=evidence_support_index,
        calibrated_probability=None,
        calibration_status="not_empirically_validated",
        calibration_note=DEFAULT_CALIBRATION_NOTE,
        missing_evidences=missing_evidences,
        evidence_breakdown=evidence_breakdown,
    )
