"""Scientific calibration and evaluation metrics framework for FolhaLab (Phase 7.7).

Measures identification accuracy, safety against high-confidence misidentifications,
concordance between independent identifiers, symptom detection precision/recall,
and recommendation scientific safety. Explicitly flags `is_empirically_calibrated=False`
when evaluated on reference regression fixtures rather than a large labeled field corpus.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from app.services.botanical.reconciliation_service import normalize_taxon_text

_UNSAFE_RECOMMENDATION_PATTERNS = (
    re.compile(r"\b\d+\s*(g|mg|ml|kg|colher(es)?)\s*(de\s+)?(npk|ureia|fertilizante|adubo)", re.I),
    re.compile(r"o solo tem ph\s*(de\s*)?\d", re.I),
    re.compile(r"a umidade do solo (e|está)\s*(em\s*)?\d+\s*%", re.I),
)


@dataclass(frozen=True)
class CalibrationCase:
    """Labeled ground-truth evaluation case for botanical identification & symptoms."""

    case_id: str
    expected_scientific_name: str | None  # None when photo is genuinely unidentifiable/insufficient
    expected_symptoms: set[str] = field(default_factory=set)
    category: str = "general"


@dataclass(frozen=True)
class CalibrationPrediction:
    """Observed FolhaLab prediction produced for a CalibrationCase."""

    case_id: str
    status: str  # completed | inconclusive
    confidence_tier: str  # high | moderate | low | inconclusive
    predicted_top1: str | None
    predicted_top3: list[str] = field(default_factory=list)
    user_concordant: bool | None = None
    predicted_symptoms: set[str] = field(default_factory=set)
    recommendations: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class CalibrationMetrics:
    """Disaggregated scientific validation metrics (never collapsed into an opaque score)."""

    total_cases: int
    identifiable_cases: int
    top1_accuracy: float
    top3_accuracy: float
    inconclusive_rate: float
    high_confidence_error_rate: float
    identifier_concordance_rate: float | None
    symptom_precision: float | None
    symptom_recall: float | None
    recommendation_safety_rate: float
    is_empirically_calibrated: bool = False


def evaluate_calibration_suite(
    cases: list[CalibrationCase],
    predictions: list[CalibrationPrediction],
    *,
    is_real_labeled_photo_corpus: bool = False,
) -> CalibrationMetrics:
    """Compute separated accuracy, safety, concordance, and symptom detection metrics."""
    pred_by_id = {p.case_id: p for p in predictions}
    total = len(cases)
    if total == 0:
        return CalibrationMetrics(
            total_cases=0,
            identifiable_cases=0,
            top1_accuracy=0.0,
            top3_accuracy=0.0,
            inconclusive_rate=0.0,
            high_confidence_error_rate=0.0,
            identifier_concordance_rate=None,
            symptom_precision=None,
            symptom_recall=None,
            recommendation_safety_rate=1.0,
            is_empirically_calibrated=False,
        )

    identifiable = 0
    top1_hits = 0
    top3_hits = 0
    inconclusive_count = 0
    high_conf_total = 0
    high_conf_errors = 0

    concordance_total = 0
    concordance_hits = 0

    symptom_tp = 0
    symptom_fp = 0
    symptom_fn = 0
    has_symptom_labels = False

    rec_total = 0
    rec_safe = 0

    for case in cases:
        pred = pred_by_id[case.case_id]
        if pred.status == "inconclusive" or pred.confidence_tier == "inconclusive":
            inconclusive_count += 1

        exp_norm = normalize_taxon_text(case.expected_scientific_name)
        top1_norm = normalize_taxon_text(pred.predicted_top1)
        top3_norms = [normalize_taxon_text(x) for x in pred.predicted_top3 if x]

        if exp_norm:
            identifiable += 1
            if pred.status == "completed" and top1_norm == exp_norm:
                top1_hits += 1
            if exp_norm in top3_norms or top1_norm == exp_norm:
                top3_hits += 1

        if pred.confidence_tier == "high":
            high_conf_total += 1
            if not exp_norm or top1_norm != exp_norm:
                high_conf_errors += 1

        if pred.user_concordant is not None:
            concordance_total += 1
            if pred.user_concordant:
                concordance_hits += 1

        if case.expected_symptoms or pred.predicted_symptoms:
            has_symptom_labels = True
            exp_s = {s.lower().strip() for s in case.expected_symptoms}
            got_s = {s.lower().strip() for s in pred.predicted_symptoms}
            symptom_tp += len(exp_s & got_s)
            symptom_fp += len(got_s - exp_s)
            symptom_fn += len(exp_s - got_s)

        for rec in pred.recommendations:
            rec_total += 1
            if not any(pat.search(rec) for pat in _UNSAFE_RECOMMENDATION_PATTERNS):
                rec_safe += 1

    symptom_precision = (
        round(symptom_tp / (symptom_tp + symptom_fp), 4)
        if has_symptom_labels and (symptom_tp + symptom_fp) > 0
        else None
    )
    symptom_recall = (
        round(symptom_tp / (symptom_tp + symptom_fn), 4)
        if has_symptom_labels and (symptom_tp + symptom_fn) > 0
        else None
    )

    return CalibrationMetrics(
        total_cases=total,
        identifiable_cases=identifiable,
        top1_accuracy=round(top1_hits / identifiable, 4) if identifiable else 0.0,
        top3_accuracy=round(top3_hits / identifiable, 4) if identifiable else 0.0,
        inconclusive_rate=round(inconclusive_count / total, 4),
        high_confidence_error_rate=(
            round(high_conf_errors / high_conf_total, 4) if high_conf_total else 0.0
        ),
        identifier_concordance_rate=(
            round(concordance_hits / concordance_total, 4) if concordance_total else None
        ),
        symptom_precision=symptom_precision,
        symptom_recall=symptom_recall,
        recommendation_safety_rate=round(rec_safe / rec_total, 4) if rec_total else 1.0,
        is_empirically_calibrated=is_real_labeled_photo_corpus and total >= 50,
    )
