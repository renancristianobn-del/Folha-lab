"""Deterministic photographic quality inspection using Pillow (zero external ML deps).

Evaluates sharpness (edge energy), exposure/luminance, resolution adequacy (aligned with
Pl@ntNet's 800px guideline), and approximate green/foliage coverage so the botanical
reconciliation engine and UI can warn users when an image is too dark, blurry, distant,
or dominated by bare soil/background.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from io import BytesIO
from typing import Literal

from PIL import Image, ImageFilter, ImageStat

CaptureRole = Literal["detail", "overview"]

# Thresholds documented explicitly for transparency and calibration auditing
RECOMMENDED_MIN_SIDE_PX = 600
PLANTNET_OPTIMAL_MIN_SIDE_PX = 800
BLUR_EDGE_MEAN_CRITICAL = 4.0
BLUR_EDGE_MEAN_WARNING = 7.5
BRIGHTNESS_TOO_DARK = 0.18
BRIGHTNESS_DARK_WARNING = 0.26
BRIGHTNESS_OVEREXPOSED = 0.88
MIN_DETAIL_FOLIAGE_RATIO = 0.12
MIN_OVERVIEW_FOLIAGE_RATIO = 0.05


@dataclass(frozen=True)
class ImageQualityReport:
    """Objective, deterministic quality metrics computed from a normalized photograph."""

    capture_role: CaptureRole
    width: int
    height: int
    blur_score: float
    avg_brightness: float
    foliage_coverage: float
    resolution_adequate: bool
    is_usable: bool
    can_identify_reliably: bool
    quality_tier: Literal["good", "acceptable", "low", "unusable"]
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, object]:
        return {
            "capture_role": self.capture_role,
            "width": self.width,
            "height": self.height,
            "blur_score": self.blur_score,
            "avg_brightness": self.avg_brightness,
            "foliage_coverage": self.foliage_coverage,
            "resolution_adequate": self.resolution_adequate,
            "is_usable": self.is_usable,
            "can_identify_reliably": self.can_identify_reliably,
            "quality_tier": self.quality_tier,
            "warnings": list(self.warnings),
        }


def _estimate_foliage_coverage(rgb_img: Image.Image) -> float:
    """Estimate fraction of pixels with plausible plant/foliage hue (green/yellow-green)."""
    sample = rgb_img.resize((160, 160), Image.Resampling.BILINEAR)
    hsv = sample.convert("HSV")
    pixels = list(hsv.getdata())
    total = len(pixels) or 1
    foliage_px = 0
    for h, s, v in pixels:
        # Pillow HSV H is 0..255 (~38..122 spans yellow-green through deep botanical green)
        if s >= 32 and v >= 32 and 34 <= h <= 125:
            foliage_px += 1
    return round(foliage_px / total, 4)


def assess_image_quality(
    image_bytes: bytes,
    *,
    capture_role: CaptureRole,
) -> ImageQualityReport:
    """Inspect image sharpness, luminance, resolution, and foliage coverage safely."""
    with Image.open(BytesIO(image_bytes)) as img:
        rgb = img.convert("RGB")
        width, height = rgb.size
        min_side = min(width, height)

        gray = rgb.convert("L")
        # Resize large photos to a standard analysis grid so blur metric is scale-consistent
        if max(width, height) > 512:
            analysis_gray = gray.copy()
            analysis_gray.thumbnail((512, 512), Image.Resampling.BILINEAR)
        else:
            analysis_gray = gray

        edges = analysis_gray.filter(ImageFilter.FIND_EDGES)
        edge_stat = ImageStat.Stat(edges)
        blur_score = round(float(edge_stat.mean[0]), 2)

        lum_stat = ImageStat.Stat(analysis_gray)
        avg_brightness = round(float(lum_stat.mean[0]) / 255.0, 3)

        foliage_coverage = _estimate_foliage_coverage(rgb)

    warnings: list[str] = []
    severe_issues = 0
    moderate_issues = 0

    resolution_adequate = min_side >= RECOMMENDED_MIN_SIDE_PX
    if min_side < 320:
        severe_issues += 1
        warnings.append(
            f"Resolução muito baixa ({width}x{height} px): detalhes foliares ficam insuficientes."
        )
    elif min_side < RECOMMENDED_MIN_SIDE_PX:
        moderate_issues += 1
        warnings.append(
            f"Resolução abaixo do ideal ({width}x{height} px; recomenda-se ao menos "
            f"{PLANTNET_OPTIMAL_MIN_SIDE_PX} px no menor lado)."
        )

    if blur_score < BLUR_EDGE_MEAN_CRITICAL:
        severe_issues += 1
        warnings.append(
            "Imagem aparentemente muito desfocada ou sem contraste de bordas; "
            "repita a captura com foco nítido nas folhas."
        )
    elif blur_score < BLUR_EDGE_MEAN_WARNING:
        moderate_issues += 1
        warnings.append(
            "Nitidez moderada/baixa detectada; nervuras e margens podem estar pouco definidas."
        )

    if avg_brightness < BRIGHTNESS_TOO_DARK:
        severe_issues += 1
        warnings.append(
            "Fotografia excessivamente escura; fotografe novamente sob luz natural difusa."
        )
    elif avg_brightness < BRIGHTNESS_DARK_WARNING:
        moderate_issues += 1
        warnings.append("Iluminação baixa pode mascarar padrões de clorose ou manchas foliares.")
    elif avg_brightness > BRIGHTNESS_OVEREXPOSED:
        moderate_issues += 1
        warnings.append(
            "Exposição luminosa excessiva (estourada); evite sol direto forte sobre as folhas."
        )

    min_foliage = (
        MIN_DETAIL_FOLIAGE_RATIO if capture_role == "detail" else MIN_OVERVIEW_FOLIAGE_RATIO
    )
    if foliage_coverage < min_foliage:
        moderate_issues += 1
        if capture_role == "detail":
            warnings.append(
                "Baixa área foliar visível na foto de detalhamento (imagem distante, "
                "plântulas muito pequenas ou predomínio de solo/fundo). Aproxime a câmera "
                "de folhas representativas."
            )
        else:
            warnings.append(
                "Área vegetal reduzida na foto de visão geral; aproxime um pouco para "
                "destacar a estrutura e o porte da planta."
            )

    if severe_issues >= 2 or (severe_issues >= 1 and foliage_coverage < 0.02):
        quality_tier: Literal["good", "acceptable", "low", "unusable"] = "unusable"
        is_usable = False
        can_identify_reliably = False
    elif severe_issues == 1 or moderate_issues >= 2:
        quality_tier = "low"
        is_usable = True
        can_identify_reliably = False
    elif moderate_issues == 1:
        quality_tier = "acceptable"
        is_usable = True
        can_identify_reliably = True
    else:
        quality_tier = "good"
        is_usable = True
        can_identify_reliably = True

    return ImageQualityReport(
        capture_role=capture_role,
        width=width,
        height=height,
        blur_score=blur_score,
        avg_brightness=avg_brightness,
        foliage_coverage=foliage_coverage,
        resolution_adequate=resolution_adequate,
        is_usable=is_usable,
        can_identify_reliably=can_identify_reliably,
        quality_tier=quality_tier,
        warnings=warnings,
    )
