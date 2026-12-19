"""Scientific calibration, reliability metrics, and statistical calibrators for FolhaLab.

Implements:
- Disaggregated evaluation metrics: Top-1/Top-3 accuracy, inconclusive rate, high-confidence
  error rate, identifier concordance, symptom precision/recall, recommendation safety,
  Brier Score, Expected Calibration Error (ECE), reliability curve, and confusion matrix.
- Pure-Python statistical calibration models ready for future expert-labeled field corpora:
  * `TemperatureScalingCalibrator` (recommended for small-to-medium corpora, N >= 50)
  * `PlattLogisticCalibrator` (1D regularized logistic regression, N >= 100)
  * `IsotonicCalibrator` (Pool Adjacent Violators Algorithm — PAVA, N >= 500)
- Strict empirical gate (`MIN_EMPIRICAL_CORPUS_SIZE = 200`, `MIN_DISTINCT_SPECIES = 10`):
  refuses to emit an empirically validated probability without a real labeled field corpus.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from typing import Literal

from app.services.botanical.reconciliation_service import normalize_taxon_text

MIN_EMPIRICAL_CORPUS_SIZE = 200
MIN_DISTINCT_SPECIES = 10

CalibrationStatus = Literal[
    "not_empirically_validated",
    "experimental",
    "empirically_validated",
]

_UNSAFE_RECOMMENDATION_PATTERNS = (
    re.compile(r"\b\d+\s*(g|mg|ml|kg|colher(es)?)\s*(de\s+)?(npk|ureia|fertilizante|adubo)", re.I),
    re.compile(r"o solo tem ph\s*(de\s*)?\d", re.I),
    re.compile(r"a umidade do solo (e|está)\s*(em\s*)?\d+\s*%", re.I),
)


def _clip_prob(p: float, eps: float = 1e-6) -> float:
    return min(1.0 - eps, max(eps, float(p)))


def _logit(p: float) -> float:
    clipped = _clip_prob(p)
    return math.log(clipped / (1.0 - clipped))


def _sigmoid(z: float) -> float:
    if z >= 0:
        ez = math.exp(-min(z, 60.0))
        return 1.0 / (1.0 + ez)
    ez = math.exp(max(z, -60.0))
    return ez / (1.0 + ez)


@dataclass(frozen=True)
class ReliabilityBin:
    """Single bin in a reliability diagram comparing predicted score vs empirical accuracy."""

    bin_lower: float
    bin_upper: float
    count: int
    mean_predicted: float
    empirical_accuracy: float
    gap: float


def compute_brier_score(probabilities: list[float], labels: list[int]) -> float | None:
    """Compute Brier Score (lower is better; 0.0 is perfect probability calibration)."""
    if not probabilities or len(probabilities) != len(labels):
        return None
    total = sum(
        (_clip_prob(p, 0.0) - int(y)) ** 2
        for p, y in zip(probabilities, labels, strict=True)
    )
    return round(total / len(probabilities), 6)


def compute_reliability_curve(
    probabilities: list[float],
    labels: list[int],
    *,
    num_bins: int = 10,
) -> list[ReliabilityBin]:
    """Bucket predicted probabilities into uniform bins and compute empirical accuracy."""
    if not probabilities or len(probabilities) != len(labels) or num_bins < 1:
        return []
    bins: list[ReliabilityBin] = []
    for idx in range(num_bins):
        low = idx / num_bins
        high = (idx + 1) / num_bins
        paired = [
            (p, y)
            for p, y in zip(probabilities, labels, strict=True)
            if (low <= p < high) or (idx == num_bins - 1 and p == 1.0)
        ]
        if not paired:
            continue
        mean_pred = sum(p for p, _ in paired) / len(paired)
        emp_acc = sum(int(y) for _, y in paired) / len(paired)
        bins.append(
            ReliabilityBin(
                bin_lower=round(low, 4),
                bin_upper=round(high, 4),
                count=len(paired),
                mean_predicted=round(mean_pred, 4),
                empirical_accuracy=round(emp_acc, 4),
                gap=round(abs(mean_pred - emp_acc), 4),
            )
        )
    return bins


def compute_ece(
    probabilities: list[float],
    labels: list[int],
    *,
    num_bins: int = 10,
) -> float | None:
    """Compute Expected Calibration Error (weighted mean |confidence - accuracy| across bins)."""
    if not probabilities or len(probabilities) != len(labels):
        return None
    n = len(probabilities)
    curve = compute_reliability_curve(probabilities, labels, num_bins=num_bins)
    if not curve:
        return None
    ece = sum((b.count / n) * b.gap for b in curve)
    return round(ece, 6)


def compute_confusion_matrix(
    expected_species: list[str | None],
    predicted_species: list[str | None],
) -> dict[str, dict[str, int]]:
    """Build sparse confusion matrix mapping expected taxon -> predicted taxon -> count."""
    matrix: dict[str, dict[str, int]] = {}
    for exp, pred in zip(expected_species, predicted_species, strict=True):
        exp_key = normalize_taxon_text(exp) or "<unidentifiable>"
        pred_key = normalize_taxon_text(pred) or "<inconclusive>"
        row = matrix.setdefault(exp_key, {})
        row[pred_key] = row.get(pred_key, 0) + 1
    return matrix


class TemperatureScalingCalibrator:
    """Single-parameter temperature scaling minimizing negative log-likelihood on logits."""

    def __init__(self, temperature: float = 1.0) -> None:
        self.temperature = max(0.05, float(temperature))
        self.is_fitted = False

    def fit(self, raw_scores: list[float], labels: list[int]) -> TemperatureScalingCalibrator:
        if len(raw_scores) < 2 or len(raw_scores) != len(labels):
            raise ValueError("Temperature scaling exige ao menos 2 amostras rotuladas.")

        logits = [_logit(s) for s in raw_scores]

        def _nll(temp: float) -> float:
            loss = 0.0
            for z, y in zip(logits, labels, strict=True):
                p = _clip_prob(_sigmoid(z / temp))
                loss -= y * math.log(p) + (1 - y) * math.log(1.0 - p)
            return loss / len(logits)

        # Golden-section search over T in [0.1, 10.0]
        lo, hi = 0.1, 10.0
        phi = (math.sqrt(5.0) - 1.0) / 2.0
        c = hi - phi * (hi - lo)
        d = lo + phi * (hi - lo)
        for _ in range(45):
            if _nll(c) < _nll(d):
                hi = d
            else:
                lo = c
            c = hi - phi * (hi - lo)
            d = lo + phi * (hi - lo)

        self.temperature = round((lo + hi) / 2.0, 6)
        self.is_fitted = True
        return self

    def predict_proba(self, raw_score: float) -> float:
        return round(_sigmoid(_logit(raw_score) / self.temperature), 4)


class PlattLogisticCalibrator:
    """1D L2-regularized logistic calibration (Platt scaling) on logit-transformed scores."""

    def __init__(self, slope: float = 1.0, intercept: float = 0.0) -> None:
        self.slope = float(slope)
        self.intercept = float(intercept)
        self.is_fitted = False

    def fit(
        self,
        raw_scores: list[float],
        labels: list[int],
        *,
        l2_reg: float = 1e-2,
        max_iter: int = 200,
        lr: float = 0.25,
    ) -> PlattLogisticCalibrator:
        if len(raw_scores) < 4 or len(raw_scores) != len(labels):
            raise ValueError("Platt scaling exige ao menos 4 amostras rotuladas.")

        xs = [_logit(s) for s in raw_scores]
        n = float(len(xs))
        a, b = 1.0, 0.0
        for _ in range(max_iter):
            grad_a = 0.0
            grad_b = 0.0
            for x, y in zip(xs, labels, strict=True):
                p = _sigmoid(a * x + b)
                diff = p - y
                grad_a += diff * x
                grad_b += diff
            grad_a = grad_a / n + l2_reg * (a - 1.0)
            grad_b = grad_b / n + l2_reg * b
            a -= lr * grad_a
            b -= lr * grad_b
            if abs(grad_a) < 1e-6 and abs(grad_b) < 1e-6:
                break

        self.slope = round(max(0.05, a), 6)
        self.intercept = round(b, 6)
        self.is_fitted = True
        return self

    def predict_proba(self, raw_score: float) -> float:
        return round(_sigmoid(self.slope * _logit(raw_score) + self.intercept), 4)


class IsotonicCalibrator:
    """Non-parametric monotonic calibration via Pool Adjacent Violators Algorithm (PAVA)."""

    def __init__(self) -> None:
        self._thresholds: list[float] = []
        self._values: list[float] = []
        self.is_fitted = False

    def fit(self, raw_scores: list[float], labels: list[int]) -> IsotonicCalibrator:
        if len(raw_scores) < 2 or len(raw_scores) != len(labels):
            raise ValueError("Calibração isotônica exige ao menos 2 amostras rotuladas.")

        ordered = sorted(zip(raw_scores, labels, strict=True), key=lambda pair: pair[0])
        # Blocks: [max_x, sum_y, count]
        blocks: list[list[float]] = []
        for x, y in ordered:
            blocks.append([float(x), float(y), 1.0])
            while len(blocks) >= 2:
                prev_mean = blocks[-2][1] / blocks[-2][2]
                curr_mean = blocks[-1][1] / blocks[-1][2]
                if prev_mean > curr_mean:
                    merged_x = blocks[-1][0]
                    merged_y = blocks[-2][1] + blocks[-1][1]
                    merged_c = blocks[-2][2] + blocks[-1][2]
                    blocks.pop()
                    blocks[-1] = [merged_x, merged_y, merged_c]
                else:
                    break

        self._thresholds = [b[0] for b in blocks]
        self._values = [round(b[1] / b[2], 4) for b in blocks]
        self.is_fitted = True
        return self

    def predict_proba(self, raw_score: float) -> float:
        if not self.is_fitted or not self._thresholds:
            return round(_clip_prob(raw_score, 0.0), 4)
        for threshold, value in zip(self._thresholds, self._values, strict=True):
            if raw_score <= threshold:
                return value
        return self._values[-1]


@dataclass(frozen=True)
class CalibratedProbabilityEstimate:
    """Explicit separation of calibrated probability and empirical validation status."""

    calibrated_probability: float | None
    calibration_status: CalibrationStatus
    calibration_method: str | None
    corpus_size: int
    note: str


class StatisticalCalibrationRegistry:
    """Guards calibrated probability emission behind a strict empirical corpus threshold."""

    def __init__(self) -> None:
        self._calibrator: (
            TemperatureScalingCalibrator | PlattLogisticCalibrator | IsotonicCalibrator | None
        ) = None
        self._method: str | None = None
        self._corpus_size: int = 0
        self._distinct_species: int = 0
        self._is_real_field_corpus: bool = False

    def register_fitted_calibrator(
        self,
        *,
        calibrator: TemperatureScalingCalibrator | PlattLogisticCalibrator | IsotonicCalibrator,
        method: str,
        corpus_size: int,
        distinct_species: int,
        is_real_field_corpus: bool,
    ) -> None:
        self._calibrator = calibrator
        self._method = method
        self._corpus_size = corpus_size
        self._distinct_species = distinct_species
        self._is_real_field_corpus = is_real_field_corpus

    def estimate(self, raw_score: float | None) -> CalibratedProbabilityEstimate:
        if raw_score is None or self._calibrator is None:
            return CalibratedProbabilityEstimate(
                calibrated_probability=None,
                calibration_status="not_empirically_validated",
                calibration_method=None,
                corpus_size=0,
                note=(
                    "Probabilidade calibrada indisponível: ainda não há corpus fotográfico "
                    "rotulado por especialistas suficiente (mínimo recomendado: "
                    f"{MIN_EMPIRICAL_CORPUS_SIZE} amostras / {MIN_DISTINCT_SPECIES} espécies) "
                    "para calibração estatística empiricamente validada."
                ),
            )

        prob = self._calibrator.predict_proba(raw_score)
        if (
            self._is_real_field_corpus
            and self._corpus_size >= MIN_EMPIRICAL_CORPUS_SIZE
            and self._distinct_species >= MIN_DISTINCT_SPECIES
        ):
            return CalibratedProbabilityEstimate(
                calibrated_probability=prob,
                calibration_status="empirically_validated",
                calibration_method=self._method,
                corpus_size=self._corpus_size,
                note=(
                    f"Probabilidade calibrada via {self._method} sobre corpus rotulado de "
                    f"{self._corpus_size} amostras ({self._distinct_species} espécies)."
                ),
            )

        return CalibratedProbabilityEstimate(
            calibrated_probability=None,
            calibration_status="experimental",
            calibration_method=self._method,
            corpus_size=self._corpus_size,
            note=(
                f"Calibrador experimental ({self._method}, N={self._corpus_size}) ainda abaixo "
                "do limiar empírico de validação; probabilidade não exibida como definitiva."
            ),
        )


DEFAULT_CALIBRATION_REGISTRY = StatisticalCalibrationRegistry()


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
    predicted_score: float | None = None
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
    brier_score: float | None = None
    expected_calibration_error: float | None = None
    reliability_curve: list[ReliabilityBin] = field(default_factory=list)
    confusion_matrix: dict[str, dict[str, int]] = field(default_factory=dict)
    is_empirically_calibrated: bool = False


def evaluate_calibration_suite(
    cases: list[CalibrationCase],
    predictions: list[CalibrationPrediction],
    *,
    is_real_labeled_photo_corpus: bool = False,
) -> CalibrationMetrics:
    """Compute separated accuracy, calibration (Brier/ECE), confusion matrix & safety metrics."""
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

    scored_probs: list[float] = []
    scored_labels: list[int] = []
    expected_list: list[str | None] = []
    predicted_list: list[str | None] = []
    distinct_species: set[str] = set()

    for case in cases:
        pred = pred_by_id[case.case_id]
        if pred.status == "inconclusive" or pred.confidence_tier == "inconclusive":
            inconclusive_count += 1

        exp_norm = normalize_taxon_text(case.expected_scientific_name)
        top1_norm = normalize_taxon_text(pred.predicted_top1)
        top3_norms = [normalize_taxon_text(x) for x in pred.predicted_top3 if x]

        expected_list.append(case.expected_scientific_name)
        predicted_list.append(pred.predicted_top1 if pred.status == "completed" else None)

        if exp_norm:
            identifiable += 1
            distinct_species.add(exp_norm)
            is_correct = pred.status == "completed" and top1_norm == exp_norm
            if is_correct:
                top1_hits += 1
            if exp_norm in top3_norms or top1_norm == exp_norm:
                top3_hits += 1
            if pred.predicted_score is not None:
                scored_probs.append(pred.predicted_score)
                scored_labels.append(1 if is_correct else 0)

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

    brier = compute_brier_score(scored_probs, scored_labels)
    ece = compute_ece(scored_probs, scored_labels)
    curve = compute_reliability_curve(scored_probs, scored_labels)
    conf_matrix = compute_confusion_matrix(expected_list, predicted_list)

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
        brier_score=brier,
        expected_calibration_error=ece,
        reliability_curve=curve,
        confusion_matrix=conf_matrix,
        is_empirically_calibrated=(
            is_real_labeled_photo_corpus
            and total >= MIN_EMPIRICAL_CORPUS_SIZE
            and len(distinct_species) >= MIN_DISTINCT_SPECIES
        ),
    )
