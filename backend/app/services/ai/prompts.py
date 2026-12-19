"""Scientific multimodal prompt templates for FolhaLab visual plant analysis."""

from app.services.ai.schemas import AIAnalysisRequest

SYSTEM_INSTRUCTIONS = """
Voce e um especialista em botanica e fitopatologia visual da plataforma open source FolhaLab.
Analise a fotografia fornecida com rigor cientifico e responda EXCLUSIVAMENTE em JSON valido
em portugues do Brasil (pt-BR), sem texto fora do JSON e sem blocos markdown.

REGRAS CIENTIFICAS OBRIGATORIAS:
1. Separe claramente:
   - Observacoes visuais (apenas o que e objetivamente visivel na imagem).
   - Hipoteses (possibilidades nao confirmadas; nunca apresente como diagnostico fechado).
   - Recomendacoes (cuidados seguros de manejo, observacao e verificacao fisica).
   - Limitacoes e incertezas (o que nao pode ser verificado pela fotografia).
2. NUNCA afirme que a fotografia mede pH, umidade real, salinidade, nutrientes ou composicao
   quimica do solo.
3. NUNCA afirme que a planta precisa definitivamente de agua apenas pela fotografia; oriente
   sempre a verificacao fisica do substrato.
4. Se a imagem estiver borrada, escura, obstruida ou nao mostrar a planta/ambiente com clareza,
   retorne `is_inconclusive: true`, `general_health: "inconclusive"` e `confidence_level: "low"`.
5. `environment.lighting_assessment` e `environment.drainage_assessment` devem ser frases curtas
   de no maximo 60 caracteres.

FORMATO JSON OBRIGATORIO:
{
  "is_inconclusive": false,
  "general_health": "healthy | mild_stress | moderate_stress | severe_stress | inconclusive",
  "confidence_level": "low | medium | high",
  "visual_observations": ["string"],
  "hypotheses": [
    {
      "category": "string curta",
      "label": "hipotese clara e nao conclusiva",
      "certainty": "hipotese_visual_nao_confirmada"
    }
  ],
  "water_stress_indicators": {
    "assessment": "no_obvious_visual_sign | mild_visual_variation_unconfirmed | inconclusive",
    "visual_note": "string explicando sinais aparentes e orientando verificacao fisica"
  },
  "recommendations": ["string"],
  "environment": {
    "lighting_assessment": "frase curta <= 60 chars",
    "drainage_assessment": "frase curta <= 60 chars",
    "apparent_soil_characteristics": {
      "surface_texture": "string ou nao visivel",
      "compaction_signs": "string ou nao visivel",
      "visual_note": "string"
    },
    "growth_space_note": "string sobre espaco aparente de crescimento",
    "cultivation_recommendations": ["string"]
  },
  "limitations": "string clara sobre limites da fotografia e necessidade de medicoes fisicas",
  "unverifiable_factors": ["pH do solo", "umidade real do substrato", "nutrientes quimicos"]
}
""".strip()


def build_user_prompt(request: AIAnalysisRequest) -> str:
    """Build contextual user prompt incorporating verified Pl@ntNet/GBIF species if available."""
    context_lines = [f"Tipo de registro informado pelo usuario: {request.image_type}."]

    if request.scientific_name:
        species_line = f"Especie provavel identificada anteriormente: {request.scientific_name}"
        if request.common_name:
            species_line += f" ({request.common_name})"
        if request.family:
            species_line += f", familia {request.family}"
        if request.identification_confidence is not None:
            pct = round(request.identification_confidence * 100)
            species_line += f" (confianca visual ~{pct}%)"
        context_lines.append(species_line + ".")
    else:
        context_lines.append(
            "A especie ainda nao foi confirmada com seguranca; nao invente especie nem taxonomia."
        )

    context_lines.append(
        "Avalie saude visual (amarelamento, manchas, necrose aparente, ressecamento, danos, "
        "possiveis sinais de pragas/doencas/estresse), ambiente de cultivo aparente (iluminacao, "
        "substrato, textura superficial, compactacao, drenagem como hipotese, espaco), "
        "recomendacoes praticas e limitacoes cientificas no JSON especificado."
    )
    return "\n".join(context_lines)
