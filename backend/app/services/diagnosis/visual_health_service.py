"""Structured preliminary visual plant health and environmental screening service.

Implements the strict 4-part scientific separation required by FolhaLab:
1. Observacao visual (what is objectively visible in pixel color/exposure metrics).
2. Hipotese (possible causes framed explicitly as unconfirmed hypotheses).
3. Recomendacao (safe, non-prescriptive inspection and care guidance).
4. Informacao nao verificavel pela fotografia (explicit scientific limitations).

Never claims soil pH, moisture percentage, chemical composition, or that a plant
definitely needs watering from a photograph alone.
"""

from dataclasses import dataclass
from io import BytesIO
from typing import Any

from PIL import Image

SCIENTIFIC_LIMITATIONS_TEXT = (
    "Esta triagem visual preliminar baseia-se exclusivamente na fotografia enviada. "
    "Fotografias nao permitem medir diretamente pH, umidade real, composicao quimica, "
    "salinidade ou niveis de nutrientes do solo, nem substituem exames laboratoriais "
    "ou avaliacao agronomica presencial. Nao altere a rega sem verificar fisicamente o substrato."
)


@dataclass(frozen=True)
class VisualHealthScreening:
    """Structured health diagnostic payload ready for `health_diagnostics`."""

    general_health: str  # healthy | mild_stress | moderate_stress | severe_stress | inconclusive
    visible_symptoms: list[str]
    possible_diseases: list[dict[str, Any]]
    water_stress_indicators: dict[str, Any]
    recommendations: list[str]
    confidence_level: str  # low | medium | high


@dataclass(frozen=True)
class VisualEnvironmentalScreening:
    """Structured environmental assessment payload ready for `environmental_assessments`."""

    apparent_soil_characteristics: dict[str, Any]
    lighting_assessment: str
    drainage_assessment: str
    cultivation_recommendations: list[str]
    limitations: str


def _inspect_foliage_color_ratios(image_bytes: bytes) -> dict[str, float]:
    """Compute lightweight RGB/HSV color distribution ratios using Pillow (no external ML)."""
    with Image.open(BytesIO(image_bytes)) as img:
        small = img.convert("RGB").resize((160, 160), Image.Resampling.BILINEAR)
        hsv = small.convert("HSV")
        pixels = list(hsv.getdata())

    total = len(pixels) or 1
    green_px = 0
    yellow_px = 0
    brown_dark_px = 0
    brightness_sum = 0

    for h, s, v in pixels:
        brightness_sum += v
        # Pillow HSV uses H in 0..255 (360 deg mapped to 255)
        if s >= 35 and v >= 35:
            if 48 <= h <= 118:
                green_px += 1
            elif 26 <= h < 48 and v >= 95:
                yellow_px += 1
            elif (h < 26 or h > 235) and v < 155:
                brown_dark_px += 1

    plant_pixels = green_px + yellow_px + brown_dark_px
    foliage_ratio = plant_pixels / total
    avg_brightness = brightness_sum / total / 255.0

    if plant_pixels < int(total * 0.08):
        return {
            "foliage_ratio": round(foliage_ratio, 3),
            "yellow_share": 0.0,
            "brown_share": 0.0,
            "avg_brightness": round(avg_brightness, 3),
        }

    return {
        "foliage_ratio": round(foliage_ratio, 3),
        "yellow_share": round(yellow_px / plant_pixels, 3),
        "brown_share": round(brown_dark_px / plant_pixels, 3),
        "avg_brightness": round(avg_brightness, 3),
    }


def analyze_visual_health(
    *,
    image_bytes: bytes,
    image_type: str,
) -> tuple[VisualHealthScreening, VisualEnvironmentalScreening]:
    """Produce structured preliminary visual observations, hypotheses, and limitations."""
    metrics = _inspect_foliage_color_ratios(image_bytes)
    foliage_ratio = metrics["foliage_ratio"]
    yellow_share = metrics["yellow_share"]
    brown_share = metrics["brown_share"]
    avg_brightness = metrics["avg_brightness"]

    visible_symptoms: list[str] = []
    possible_diseases: list[dict[str, Any]] = []
    recommendations: list[str] = []

    if avg_brightness < 0.25:
        lighting_assessment = "iluminacao aparente baixa na fotografia"
        visible_symptoms.append(
            "Observacao visual: fotografia com baixa luminosidade, reduzindo a nitidez de detalhes."
        )
        recommendations.append(
            "Fotografe novamente em ambiente com luz natural difusa para melhor leitura foliar."
        )
    elif avg_brightness > 0.85:
        lighting_assessment = "exposicao luminosa intensa na imagem"
        visible_symptoms.append(
            "Observacao visual: imagem muito clara/superexposta, podendo mascarar variacoes de cor."
        )
    else:
        lighting_assessment = "iluminacao aparente moderada"

    if image_type in ("soil", "environment") or foliage_ratio < 0.08:
        general_health = "inconclusive"
        visible_symptoms.append(
            "Observacao visual: predominancia de substrato ou ambiente sem area foliar suficiente "
            "para triagem de saude das folhas."
        )
        recommendations.append(
            "Envie tambem uma fotografia nitida e aproximada das folhas para complementar "
            "a avaliacao visual da planta."
        )
        water_stress = {
            "assessment": "inconclusive",
            "visual_note": (
                "Nao e possivel inferir necessidade de rega apenas por esta fotografia. "
                "Verifique fisicamente a umidade do substrato ao toque."
            ),
        }
    else:
        if yellow_share >= 0.22:
            visible_symptoms.append(
                "Observacao visual: presenca perceptivel de areas amareladas (possivel clorose)."
            )
            possible_diseases.append(
                {
                    "category": "hipotese_clorose_ou_estresse",
                    "label": "Possivel estresse fisiologico, luminoso ou desequilibrio hidrico",
                    "certainty": "hipotese_visual_nao_confirmada",
                }
            )
        if brown_share >= 0.22:
            visible_symptoms.append(
                "Observacao visual: regioes escurecidas ou amarronzadas compativeis com "
                "ressecamento, manchas ou necrose aparente."
            )
            possible_diseases.append(
                {
                    "category": "hipotese_manchas_ou_necrose",
                    "label": "Possivel ressecamento foliar, dano mecanico ou agente fungico/praga",
                    "certainty": "hipotese_visual_nao_confirmada",
                }
            )

        if not visible_symptoms:
            general_health = "healthy"
            visible_symptoms.append(
                "Observacao visual: coloracao verde predominante sem manchas extensas "
                "ou amarelamento acentuado visiveis na triagem preliminar."
            )
            water_stress = {
                "assessment": "no_obvious_visual_sign",
                "visual_note": (
                    "Sem sinais visuais acentuados de murcha ou ressecamento na triagem "
                    "preliminar; confirme sempre a umidade real tocando o substrato."
                ),
            }
        elif yellow_share >= 0.35 or brown_share >= 0.35:
            general_health = "moderate_stress"
            water_stress = {
                "assessment": "possible_visual_stress_unconfirmed",
                "visual_note": (
                    "Alteracoes de coloracao podem estar ligadas tanto a excesso quanto a "
                    "falta de agua, alem de luz ou pragas. Verifique fisicamente o solo antes "
                    "de ajustar a rega."
                ),
            }
        else:
            general_health = "mild_stress"
            water_stress = {
                "assessment": "mild_visual_variation_unconfirmed",
                "visual_note": (
                    "Pequenas variacoes de cor observadas; avalie o substrato fisicamente e "
                    "inspecione o verso das folhas para descartar pragas."
                ),
            }

        recommendations.extend(
            [
                "Inspecione o verso das folhas e caules em busca de sinais fisicos de pragas.",
                "Verifique a umidade real do substrato com o dedo ou medidor antes de regar.",
                "Mantenha registro fotografico periodico para acompanhar a evolucao da planta.",
            ]
        )

    health_screening = VisualHealthScreening(
        general_health=general_health,
        visible_symptoms=visible_symptoms,
        possible_diseases=possible_diseases,
        water_stress_indicators=water_stress,
        recommendations=recommendations,
        confidence_level="low",
    )

    environmental_screening = VisualEnvironmentalScreening(
        apparent_soil_characteristics={
            "image_context": image_type,
            "visual_note": (
                "Textura, compactacao e materia organica do solo requerem foto dedicada do "
                "substrato e confirmacao fisica; pH e nutrientes nao sao mensuraveis por foto."
            ),
        },
        lighting_assessment=lighting_assessment,
        drainage_assessment="nao verificavel por fotografia (inspecione substrato)",
        cultivation_recommendations=[
            "Garanta recipiente com furos de drenagem desobstruidos.",
            "Considere a luminosidade real ao longo do dia no local de cultivo.",
            "Utilize medidores apropriados caso precise confirmar pH ou umidade exata do solo.",
        ],
        limitations=SCIENTIFIC_LIMITATIONS_TEXT,
    )

    return health_screening, environmental_screening
