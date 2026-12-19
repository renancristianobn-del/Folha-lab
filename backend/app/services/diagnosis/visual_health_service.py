"""Structured preliminary visual plant health and environmental screening service.

Fallback used strictly when external multimodal AI providers are unconfigured or temporarily
unavailable. Enforces scientific rigor:
- Never mistakes exposed dark soil/background for foliar necrosis or disease spots.
- Explicitly marks low-foliage/distant seedling photos as `inconclusive`.
- Separates observations, hypotheses, recommendations, and unverifiable limitations.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from io import BytesIO
from typing import Any

from PIL import Image

SCIENTIFIC_LIMITATIONS_TEXT = (
    "Esta triagem visual preliminar baseia-se exclusivamente nas fotografias enviadas. "
    "Fotografias não permitem medir diretamente pH, umidade real, composição química, "
    "salinidade ou níveis de nutrientes do solo, nem substituem exames laboratoriais "
    "ou avaliação agronômica presencial. Não altere a rega sem verificar fisicamente o substrato."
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
    morphological_profile: dict[str, Any] = field(default_factory=dict)
    nutritional_hypotheses: list[dict[str, Any]] = field(default_factory=list)
    alternative_hypotheses: list[dict[str, Any]] = field(default_factory=list)


@dataclass(frozen=True)
class VisualEnvironmentalScreening:
    """Structured environmental assessment payload ready for `environmental_assessments`."""

    apparent_soil_characteristics: dict[str, Any]
    lighting_assessment: str
    drainage_assessment: str
    cultivation_recommendations: list[str]
    limitations: str


def _inspect_foliage_color_ratios(image_bytes: bytes) -> dict[str, float]:
    """Compute conservative foliage HSV ratios separating real green foliage from dark soil."""
    with Image.open(BytesIO(image_bytes)) as img:
        small = img.convert("RGB").resize((160, 160), Image.Resampling.BILINEAR)
        hsv = small.convert("HSV")
        pixels = list(hsv.getdata())

    total = len(pixels) or 1
    green_px = 0
    yellow_px = 0
    brown_foliage_px = 0
    brightness_sum = 0

    for h, s, v in pixels:
        brightness_sum += v
        # Strict saturation/value gate avoids counting dark brown soil or pot shadows as leaves
        if s >= 45 and v >= 45:
            if 44 <= h <= 120:
                green_px += 1
            elif 26 <= h < 44 and v >= 105:
                yellow_px += 1
            elif 12 <= h < 26 and 65 <= v <= 155 and s >= 65:
                brown_foliage_px += 1

    foliage_green_yellow = green_px + yellow_px
    green_ratio = foliage_green_yellow / total
    avg_brightness = brightness_sum / total / 255.0

    # Require substantial visible green/yellow foliage before evaluating brown foliar tissue;
    # otherwise dark soil around young seedlings produces false necrosis alarms.
    if green_ratio < 0.14:
        return {
            "foliage_ratio": round(green_ratio, 3),
            "yellow_share": 0.0,
            "brown_share": 0.0,
            "avg_brightness": round(avg_brightness, 3),
        }

    plant_pixels = foliage_green_yellow + brown_foliage_px
    return {
        "foliage_ratio": round(green_ratio, 3),
        "yellow_share": round(yellow_px / plant_pixels, 3),
        "brown_share": round(brown_foliage_px / plant_pixels, 3),
        "avg_brightness": round(avg_brightness, 3),
    }


def analyze_visual_health(
    *,
    image_bytes: bytes,
    image_type: str,
) -> tuple[VisualHealthScreening, VisualEnvironmentalScreening]:
    """Produce conservative preliminary visual observations, hypotheses, and limitations."""
    metrics = _inspect_foliage_color_ratios(image_bytes)
    foliage_ratio = metrics["foliage_ratio"]
    yellow_share = metrics["yellow_share"]
    brown_share = metrics["brown_share"]
    avg_brightness = metrics["avg_brightness"]

    visible_symptoms: list[str] = []
    possible_diseases: list[dict[str, Any]] = []
    alternative_hypotheses: list[dict[str, Any]] = []
    recommendations: list[str] = []

    if avg_brightness < 0.25:
        lighting_assessment = "Iluminação aparente baixa na fotografia"
        visible_symptoms.append(
            "Observação visual: fotografia com baixa luminosidade, reduzindo a nitidez de detalhes."
        )
        recommendations.append(
            "Fotografe novamente em ambiente com luz natural difusa para melhor leitura foliar."
        )
    elif avg_brightness > 0.85:
        lighting_assessment = "Exposição luminosa intensa na imagem"
        visible_symptoms.append(
            "Observação visual: imagem muito clara/superexposta, podendo mascarar variações de cor."
        )
    else:
        lighting_assessment = "Iluminação aparente moderada"

    if image_type in ("soil", "environment") or foliage_ratio < 0.14:
        general_health = "inconclusive"
        visible_symptoms.append(
            "Observação visual: predominância de substrato, vaso ou fundo com baixa área foliar "
            "visível na fotografia de detalhamento, impedindo avaliar manchas ou necrose foliar "
            "com segurança na triagem preliminar."
        )
        alternative_hypotheses.append(
            {
                "cause": "Enquadramento distante ou estágio inicial de desenvolvimento (plântulas)",
                "rationale": (
                    "Quando o substrato ocupa a maior parte do quadro, cores escuras do solo não "
                    "devem ser interpretadas como sintomas patológicos nas folhas."
                ),
                "qualitative_confidence": "high",
            }
        )
        recommendations.extend(
            [
                "Aproxime a câmera de 2 a 3 folhas representativas na Fotografia A (detalhamento) "
                "para evidenciar nervuras, margens e coloração real.",
                "Verifique fisicamente a umidade do substrato ao toque antes de ajustar a rega.",
            ]
        )
        water_stress = {
            "assessment": "inconclusive",
            "visual_note": (
                "Não é possível inferir necessidade de rega apenas por esta fotografia. "
                "Verifique fisicamente a umidade do substrato ao toque."
            ),
        }
    else:
        if yellow_share >= 0.22:
            visible_symptoms.append(
                "Observação visual: presença perceptível de áreas amareladas na folhagem "
                "(possível clorose, exigindo confirmação multimodal/presencial)."
            )
            possible_diseases.append(
                {
                    "category": "estresse_ambiental",
                    "label": "Possível estresse fisiológico, luminoso ou desequilíbrio hídrico",
                    "certainty": "hipotese_visual_nao_confirmada",
                    "qualitative_confidence": "low",
                    "supporting_symptoms": ["Áreas amareladas detectadas na triagem cromática"],
                    "non_matching_symptoms": [
                        "Padrão de nervuras não verificado por IA multimodal"
                    ],
                    "other_possible_causes": [
                        "Senescência natural de folhas basais",
                        "Variação de luminosidade",
                    ],
                    "confirmation_method": (
                        "Inspecionar se o amarelecimento afeta folhas velhas ou novas e repetir "
                        "análise quando a IA multimodal estiver disponível."
                    ),
                    "reference_ids": [],
                }
            )
        if brown_share >= 0.22:
            visible_symptoms.append(
                "Observação visual: regiões amarronzadas na área foliar compatíveis com "
                "ressecamento, manchas ou dano mecânico aparente."
            )
            possible_diseases.append(
                {
                    "category": "dano_mecanico",
                    "label": "Possível ressecamento foliar, dano mecânico ou agente fúngico/praga",
                    "certainty": "hipotese_visual_nao_confirmada",
                    "qualitative_confidence": "low",
                    "supporting_symptoms": ["Tons amarronzados sobre a área foliar visível"],
                    "non_matching_symptoms": [
                        "Estrutura de lesões não detalhada sem IA multimodal"
                    ],
                    "other_possible_causes": [
                        "Substrato ou sombras sobrepostos às bordas foliares"
                    ],
                    "confirmation_method": (
                        "Examinar frente e verso das folhas afetadas sob luz natural difusa."
                    ),
                    "reference_ids": [],
                }
            )

        if not visible_symptoms:
            general_health = "healthy"
            visible_symptoms.append(
                "Observação visual: coloração verde predominante sem manchas extensas "
                "ou amarelecimento acentuado visíveis na triagem preliminar."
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
                    "Alterações de coloração podem estar ligadas tanto a excesso quanto a "
                    "falta de água, além de luz ou pragas. Verifique fisicamente o solo antes "
                    "de ajustar a rega."
                ),
            }
        else:
            general_health = "mild_stress"
            water_stress = {
                "assessment": "mild_visual_variation_unconfirmed",
                "visual_note": (
                    "Pequenas variações de cor observadas; avalie o substrato fisicamente e "
                    "inspecione o verso das folhas para descartar pragas."
                ),
            }

        recommendations.extend(
            [
                "Inspecione o verso das folhas e caules em busca de sinais físicos de pragas.",
                "Verifique a umidade real do substrato com o dedo ou medidor antes de regar.",
                "Mantenha registro fotográfico periódico para acompanhar a evolução da planta.",
            ]
        )

    morphological_profile = {
        "leaf_shape": "Indisponível na triagem cromática preliminar (requer IA multimodal ativa)",
        "coloration": (
            f"Cobertura foliar verde estimada em ~{round(foliage_ratio * 100)}% do quadro"
        ),
        "visual_texture": "Não avaliável na triagem preliminar",
        "venation": "Não avaliável na triagem preliminar",
        "margins": "Não avaliável na triagem preliminar",
        "leaf_arrangement": "Não avaliável na triagem preliminar",
        "plant_structure": "Não avaliável na triagem preliminar",
        "apparent_growth_stage": (
            "Possivelmente estágio inicial/muda ou captura distante"
            if foliage_ratio < 0.14
            else "Não determinável na triagem preliminar"
        ),
        "cross_photo_compatibility": "Avaliação comparativa completa requer IA multimodal ativa",
    }

    health_screening = VisualHealthScreening(
        general_health=general_health,
        visible_symptoms=visible_symptoms,
        possible_diseases=possible_diseases,
        water_stress_indicators=water_stress,
        recommendations=recommendations,
        confidence_level="low",
        morphological_profile=morphological_profile,
        nutritional_hypotheses=[],
        alternative_hypotheses=alternative_hypotheses,
    )

    environmental_screening = VisualEnvironmentalScreening(
        apparent_soil_characteristics={
            "image_context": image_type,
            "visual_note": (
                "Textura, compactação e matéria orgânica do solo requerem foto dedicada do "
                "substrato e confirmação física; pH e nutrientes não são mensuráveis por foto."
            ),
        },
        lighting_assessment=lighting_assessment,
        drainage_assessment="Não verificável por fotografia (inspecione o substrato)",
        cultivation_recommendations=[
            "Garanta recipiente com furos de drenagem desobstruídos.",
            "Considere a luminosidade real ao longo do dia no local de cultivo.",
            "Utilize medidores apropriados caso precise confirmar pH ou umidade exata do solo.",
        ],
        limitations=SCIENTIFIC_LIMITATIONS_TEXT,
    )

    return health_screening, environmental_screening
