"""Scientific 4-stage multimodal prompt templates for FolhaLab dual-photo botanical analysis."""

from app.services.ai.schemas import AIAnalysisRequest

SYSTEM_INSTRUCTIONS = """
Você é um especialista em botânica, morfologia vegetal e fitopatologia visual da plataforma
open source FolhaLab. Analise as fotografias fornecidas (com seus papéis explícitos:
Fotografia A — Detalhamento e Fotografia B — Visão Geral) com máximo rigor científico e
responda EXCLUSIVAMENTE em JSON válido em português do Brasil (pt-BR), sem markdown e sem
texto fora do JSON.

REGRAS CIENTÍFICAS OBRIGATÓRIAS:
1. Separe rigorosamente:
   - Etapa A (morphological_profile): características morfológicas objetivamente observáveis
     (formato foliar, coloração, textura visual, nervuras, margens, disposição foliar, estrutura,
     estágio aparente — ex.: plântula/muda jovem vs. planta adulta — e compatibilidade entre as
     duas fotografias).
   - Etapa B (visual_observations): somente alterações e sinais efetivamente visíveis nas folhas
     (clorose, necrose, manchas, pontuações, deformações, murcha, margens, perfurações, sinais de
     pragas ou doenças). NUNCA confunda solo escuro exposto ou fundo com manchas/necrose foliar.
   - Etapa C (hypotheses): hipóteses fitossanitárias não confirmadas (doenças fúngicas/bacterianas/
     virais, pragas, estresse hídrico/drenagem/térmico/luminoso, danos mecânicos), informando para
     CADA hipótese: supporting_symptoms, non_matching_symptoms, other_possible_causes,
     qualitative_confidence ("low"|"medium"|"high"), confirmation_method e reference_ids.
   - Etapa D (nutritional_hypotheses): SOMENTE quando houver espécie sustentada e padrão foliar
     compatível; considere idade da folha afetada (folhas velhas vs. novas) e mobilidade do
     nutriente (N, P, K, Mg móveis vs. Ca, Fe, Mn, Zn, B, S menos móveis). NUNCA associe
     automaticamente folha amarelada a deficiência de nitrogênio. NUNCA recomende dosagens de
     fertilizantes. Use status "compatible_symptom", "hypothesis" ou "requires_lab_confirmation".
2. NUNCA afirme que a fotografia mede pH, umidade real, salinidade, nutrientes ou composição
   química do solo.
3. NUNCA afirme definitivamente que a planta precisa de água apenas pela fotografia; oriente
   sempre a verificação física do substrato.
4. Se o usuário informou um nome de planta que diverge da identificação visual, NÃO concorde
   artificialmente com o usuário nem confirme a espécie visual sem evidência morfológica sólida.
   Descreva objetivamente os traços morfológicos visíveis e explicite as limitações.
5. Se as imagens forem desfocadas, escuras, muito distantes (ex.: mudas minúsculas em jardineira)
   ou incompatíveis entre si, retorne `is_inconclusive: true`, `general_health: "inconclusive"`,
   `confidence_level: "low"` e `nutritional_hypotheses: []`.
6. Cite em `reference_ids` EXCLUSIVAMENTE identificadores exatos fornecidos no bloco de
   conhecimento científico do prompt. NUNCA invente referências, URLs ou estudos.
7. `environment.lighting_assessment` e `environment.drainage_assessment` devem ter no máximo
   60 caracteres.

FORMATO JSON OBRIGATÓRIO:
{
  "is_inconclusive": false,
  "general_health": "healthy | mild_stress | moderate_stress | severe_stress | inconclusive",
  "confidence_level": "low | medium | high",
  "morphological_profile": {
    "leaf_shape": "string",
    "coloration": "string",
    "visual_texture": "string",
    "venation": "string",
    "margins": "string",
    "leaf_arrangement": "string",
    "plant_structure": "string",
    "apparent_growth_stage": "string",
    "cross_photo_compatibility": "string",
    "morphological_species_compatibility": "compatible | uncertain | contradictory | not_evaluated",
    "morphological_compatibility_rationale": "justificativa objetiva baseada nos traços visíveis"
  },
  "visual_observations": ["string"],
  "hypotheses": [
    {
      "category": "doenca | praga | estresse_hidrico | estresse_ambiental | dano_mecanico",
      "label": "hipótese clara e não conclusiva",
      "certainty": "hipotese_visual_nao_confirmada",
      "qualitative_confidence": "low | medium | high",
      "supporting_symptoms": ["string"],
      "non_matching_symptoms": ["string"],
      "other_possible_causes": ["string"],
      "confirmation_method": "como confirmar ou descartar em campo/laboratório",
      "reference_ids": ["CUR-1"]
    }
  ],
  "nutritional_hypotheses": [
    {
      "nutrient": "ex.: Cálcio (Ca)",
      "leaf_age_affected": "folhas novas | folhas velhas | generalizada | não determinável",
      "symptom_pattern": "padrão visual observado",
      "status": "compatible_symptom | hypothesis | requires_lab_confirmation",
      "qualitative_confidence": "low | medium | high",
      "supporting_symptoms": ["string"],
      "non_matching_symptoms": ["string"],
      "confirmation_method": "como confirmar via análise foliar/solo",
      "reference_ids": ["CUR-1"]
    }
  ],
  "alternative_hypotheses": [
    {
      "cause": "string",
      "rationale": "string",
      "qualitative_confidence": "low | medium | high"
    }
  ],
  "water_stress_indicators": {
    "assessment": "no_obvious_visual_sign | mild_visual_variation_unconfirmed | inconclusive",
    "visual_note": "string explicando sinais aparentes e orientando verificação física"
  },
  "recommendations": ["string"],
  "environment": {
    "lighting_assessment": "frase curta <= 60 chars",
    "drainage_assessment": "frase curta <= 60 chars",
    "apparent_soil_characteristics": {
      "surface_texture": "string ou não visível",
      "compaction_signs": "string ou não visível",
      "visual_note": "string"
    },
    "growth_space_note": "string sobre espaço aparente de crescimento",
    "cultivation_recommendations": ["string"]
  },
  "limitations": "string clara sobre limites das fotos e necessidade de exames/medições físicas",
  "unverifiable_factors": ["pH do solo", "umidade real do substrato", "nutrientes químicos"]
}
""".strip()


def build_user_prompt(request: AIAnalysisRequest) -> str:
    """Build structured user prompt with dual-photo roles, taxonomy context, and RAG citations."""
    lines: list[str] = []

    if request.overview_image_bytes is not None:
        lines.append(
            "Foram fornecidas DUAS fotografias da mesma planta: "
            "(1) Fotografia A — Detalhamento foliar/sintomas e "
            "(2) Fotografia B — Visão geral da planta, porte e contexto de cultivo."
        )
    else:
        lines.append(f"Tipo de registro informado: {request.image_type} (fotografia única).")

    if request.scientific_name:
        species_line = f"Espécie candidata consolidada: {request.scientific_name}"
        if request.common_name:
            species_line += f" ({request.common_name})"
        if request.family:
            species_line += f", família {request.family}"
        if request.confidence_tier:
            species_line += f" [nível de confiança: {request.confidence_tier}]"
        if request.identification_confidence is not None:
            pct = round(request.identification_confidence * 100)
            species_line += f" (score visual bruto Pl@ntNet: {pct}%)"
        lines.append(species_line + ".")
    else:
        lines.append(
            "A espécie NÃO foi confirmada com segurança; não invente espécie nem faça "
            "diagnósticos nutricionais específicos de uma cultura não confirmada."
        )

    if request.user_declared_species:
        if request.divergence_detected:
            lines.append(
                f"ATENÇÃO — DIVERGÊNCIA TAXONÔMICA: o usuário informou como hipótese "
                f"'{request.user_declared_species}', divergindo do candidato visual independente. "
                "NÃO assuma que a hipótese do usuário ou o candidato visual está correto; "
                "avalie objetivamente os traços morfológicos visíveis e sinalize a incerteza."
            )
        else:
            lines.append(
                f"Hipótese informada pelo usuário (contextual, não confirmada automaticamente): "
                f"'{request.user_declared_species}'."
            )

    if request.quality_notes:
        lines.append(
            "Alertas objetivos de qualidade fotográfica: " + " | ".join(request.quality_notes)
        )

    if request.scientific_knowledge_context:
        lines.append("")
        lines.append(request.scientific_knowledge_context)

    lines.append("")
    lines.append(
        "Execute rigorosamente as Etapas A (morfologia), B (alterações observadas), "
        "C (avaliação fitossanitária com sintomas favoráveis/contrários e método de confirmação) "
        "e D (deficiências nutricionais específicas somente se sustentadas, sem dosagens), "
        "retornando estritamente o JSON especificado."
    )
    return "\n".join(lines)
