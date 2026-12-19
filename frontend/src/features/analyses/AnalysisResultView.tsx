"use client";

import {
  AlertCircle,
  CheckCircle2,
  ClipboardCheck,
  Cpu,
  Eye,
  HelpCircle,
  RefreshCw,
  ShieldAlert,
  Sprout,
  Sun,
} from "lucide-react";
import { resolveApiMediaUrl } from "@/services/analyses";
import type { PlantAnalysisDetail } from "@/types/analysis";

const HEALTH_LABELS: Record<string, string> = {
  healthy: "Sem sinais visuais acentuados de estresse",
  mild_stress: "Sinais visuais leves observados",
  moderate_stress: "Sinais visuais moderados observados",
  severe_stress: "Sinais visuais acentuados observados",
  inconclusive: "Avaliação visual foliar inconclusiva",
};

const CONFIDENCE_LABELS: Record<string, string> = {
  low: "Confiança baixa",
  medium: "Confiança moderada",
  high: "Confiança alta",
};

const PROVIDER_LABELS: Record<string, string> = {
  gemini: "IA Multimodal · Gemini",
  grok: "IA Multimodal · Grok (xAI)",
  preliminary_visual: "Triagem visual preliminar",
};

function formatConfidence(score: string | number | null): string | null {
  if (score === null || score === undefined) return null;
  const numeric = typeof score === "number" ? score : Number(score);
  if (Number.isNaN(numeric)) return null;
  return `${Math.round(numeric * 100)}%`;
}

interface AnalysisResultViewProps {
  analysis: PlantAnalysisDetail;
}

export function AnalysisResultView({ analysis }: AnalysisResultViewProps) {
  const confidenceText = formatConfidence(analysis.confidence_score);
  const primaryImage = analysis.images[0] ?? null;
  const imageSrc = resolveApiMediaUrl(primaryImage?.image_url ?? analysis.thumbnail_url);
  const providerLabel = analysis.diagnosis_provider
    ? PROVIDER_LABELS[analysis.diagnosis_provider] ?? analysis.diagnosis_provider
    : null;
  const soil = analysis.environmental_assessment?.apparent_soil_characteristics;
  const unverifiable = soil?.unverifiable_factors ?? [];

  return (
    <div className="space-y-6 rounded-2xl border border-graphite-200 bg-white p-6 shadow-sm">
      <div className="flex flex-col justify-between gap-3 border-b border-graphite-200 pb-5 sm:flex-row sm:items-start">
        <div>
          <p className="text-xs font-semibold uppercase tracking-[0.16em] text-leaf-600">
            Resultado da análise · {new Date(analysis.created_at).toLocaleString("pt-BR")}
          </p>
          <h2 className="mt-1 text-2xl font-semibold text-forest-950">
            {analysis.common_name || analysis.scientific_name || "Identificação não conclusiva"}
          </h2>
          {analysis.scientific_name && (
            <p className="text-sm italic text-graphite-700">{analysis.scientific_name}</p>
          )}
        </div>

        <div className="flex flex-wrap gap-2 text-xs">
          {analysis.family && (
            <span className="rounded-full bg-leaf-100 px-3 py-1 font-medium text-forest-800">
              Família: {analysis.family}
            </span>
          )}
          {confidenceText ? (
            <span className="rounded-full border border-graphite-200 bg-graphite-50 px-3 py-1 font-medium text-graphite-700">
              Confiança estimada: {confidenceText}
            </span>
          ) : (
            <span className="rounded-full border border-amber-200 bg-amber-50 px-3 py-1 font-medium text-amber-900">
              Sem confirmação de espécie
            </span>
          )}
          {providerLabel && (
            <span className="inline-flex items-center gap-1.5 rounded-full border border-forest-800/20 bg-white px-3 py-1 font-medium text-forest-900">
              <Cpu className="h-3.5 w-3.5 text-leaf-600" aria-hidden="true" />
              {providerLabel}
            </span>
          )}
        </div>
      </div>

      {analysis.identification_notice && (
        <div className="flex items-start gap-2.5 rounded-xl border border-forest-800/15 bg-leaf-100/40 px-4 py-3 text-sm text-forest-950">
          <Sprout className="mt-0.5 h-4 w-4 shrink-0 text-forest-800" aria-hidden="true" />
          <span>{analysis.identification_notice}</span>
        </div>
      )}

      {analysis.diagnosis_used_fallback && (
        <div
          role="status"
          className="flex items-start gap-2.5 rounded-xl border border-amber-200 bg-amber-50/70 px-4 py-3 text-xs text-amber-950"
        >
          <RefreshCw className="mt-0.5 h-4 w-4 shrink-0 text-amber-700" aria-hidden="true" />
          <span>
            {analysis.diagnosis_notice ??
              "Análise concluída via provedor alternativo (Grok/xAI) após indisponibilidade temporária do provedor principal."}
          </span>
        </div>
      )}

      {!analysis.diagnosis_used_fallback && analysis.diagnosis_notice && (
        <div
          role="status"
          className="flex items-start gap-2.5 rounded-xl border border-graphite-200 bg-graphite-50 px-4 py-3 text-xs text-graphite-700"
        >
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-graphite-500" aria-hidden="true" />
          <span>{analysis.diagnosis_notice}</span>
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-12">
        <div className="space-y-4 lg:col-span-4">
          {imageSrc && (
            <div className="overflow-hidden rounded-2xl border border-graphite-200 bg-graphite-50">
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img
                src={imageSrc}
                alt={analysis.scientific_name ?? "Fotografia enviada para análise"}
                className="aspect-[4/3] w-full object-cover"
              />
            </div>
          )}

          <div className="rounded-2xl border border-graphite-200 p-4 text-sm">
            <p className="text-xs font-semibold uppercase tracking-wide text-graphite-500">
              Alternativas botânicas
            </p>
            {analysis.alternatives.length === 0 ? (
              <p className="mt-2 text-xs text-graphite-500">
                Nenhuma espécie alternativa adicional foi retornada para esta fotografia.
              </p>
            ) : (
              <ul className="mt-2.5 space-y-2 text-xs">
                {analysis.alternatives.map((alt) => (
                  <li
                    key={`${alt.scientific_name}-${alt.confidence_score}`}
                    className="flex items-center justify-between gap-2 border-b border-graphite-100 pb-1.5 last:border-b-0 last:pb-0"
                  >
                    <div>
                      <span className="block italic text-forest-950">{alt.scientific_name}</span>
                      {alt.common_name && (
                        <span className="text-graphite-500">{alt.common_name}</span>
                      )}
                    </div>
                    <span className="font-medium text-graphite-700">
                      {Math.round(alt.confidence_score * 100)}%
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </div>

          {analysis.environmental_assessment && (
            <section className="rounded-2xl border border-graphite-200 p-4">
              <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-forest-900">
                <Sun className="h-4 w-4 text-leaf-600" aria-hidden="true" />
                Ambiente de cultivo aparente
              </div>
              <dl className="mt-2.5 space-y-2 text-xs text-graphite-700">
                <div>
                  <dt className="font-semibold text-forest-950">Iluminação</dt>
                  <dd>{analysis.environmental_assessment.lighting_assessment}</dd>
                </div>
                <div>
                  <dt className="font-semibold text-forest-950">Drenagem (hipótese)</dt>
                  <dd>{analysis.environmental_assessment.drainage_assessment}</dd>
                </div>
                {soil?.surface_texture && (
                  <div>
                    <dt className="font-semibold text-forest-950">Textura aparente do solo</dt>
                    <dd>{soil.surface_texture}</dd>
                  </div>
                )}
                {soil?.growth_space_note && (
                  <div>
                    <dt className="font-semibold text-forest-950">Espaço disponível</dt>
                    <dd>{soil.growth_space_note}</dd>
                  </div>
                )}
              </dl>
            </section>
          )}
        </div>

        <div className="grid gap-4 sm:grid-cols-2 lg:col-span-8">
          <section className="rounded-2xl border border-graphite-200 p-4">
            <div className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-forest-900">
                <Eye className="h-4 w-4 text-leaf-600" aria-hidden="true" />
                1. Observações visuais
              </div>
              {analysis.health_diagnostic && (
                <span className="rounded-full bg-graphite-50 px-2 py-0.5 text-[10px] font-medium text-graphite-600">
                  {CONFIDENCE_LABELS[analysis.health_diagnostic.confidence_level] ??
                    analysis.health_diagnostic.confidence_level}
                </span>
              )}
            </div>
            {analysis.health_diagnostic ? (
              <div className="mt-2.5 space-y-2 text-sm text-graphite-700">
                <p className="font-medium text-forest-950">
                  {HEALTH_LABELS[analysis.health_diagnostic.general_health] ??
                    analysis.health_diagnostic.general_health}
                </p>
                <ul className="list-disc space-y-1 pl-4 text-xs leading-relaxed">
                  {analysis.health_diagnostic.visible_symptoms.map((item) => (
                    <li key={item}>{item}</li>
                  ))}
                </ul>
              </div>
            ) : (
              <p className="mt-2 text-xs text-graphite-500">
                Triagem visual ainda não registrada para esta análise.
              </p>
            )}
          </section>

          <section className="rounded-2xl border border-graphite-200 p-4">
            <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-forest-900">
              <HelpCircle className="h-4 w-4 text-leaf-600" aria-hidden="true" />
              2. Hipóteses e sinais aparentes
            </div>
            {analysis.health_diagnostic ? (
              <div className="mt-2.5 space-y-2 text-xs leading-relaxed text-graphite-700">
                {analysis.health_diagnostic.possible_diseases.length > 0 ? (
                  <ul className="list-disc space-y-1 pl-4">
                    {analysis.health_diagnostic.possible_diseases.map((item, idx) => (
                      <li key={`${item.category ?? idx}`}>{item.label}</li>
                    ))}
                  </ul>
                ) : (
                  <p>Nenhuma hipótese patológica específica destacada nesta análise.</p>
                )}
                {analysis.health_diagnostic.water_stress_indicators.visual_note && (
                  <p className="rounded-lg bg-graphite-50 p-2.5 text-graphite-700">
                    {analysis.health_diagnostic.water_stress_indicators.visual_note}
                  </p>
                )}
              </div>
            ) : (
              <p className="mt-2 text-xs text-graphite-500">Sem hipóteses registradas.</p>
            )}
          </section>

          <section className="rounded-2xl border border-graphite-200 p-4">
            <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-forest-900">
              <ClipboardCheck className="h-4 w-4 text-leaf-600" aria-hidden="true" />
              3. Recomendações de manejo
            </div>
            {analysis.health_diagnostic && analysis.health_diagnostic.recommendations.length > 0 ? (
              <ul className="mt-2.5 space-y-1.5 text-xs leading-relaxed text-graphite-700">
                {analysis.health_diagnostic.recommendations.map((rec) => (
                  <li key={rec} className="flex items-start gap-2">
                    <CheckCircle2
                      className="mt-0.5 h-3.5 w-3.5 shrink-0 text-leaf-600"
                      aria-hidden="true"
                    />
                    <span>{rec}</span>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="mt-2 text-xs text-graphite-500">Nenhuma recomendação registrada.</p>
            )}
          </section>

          <section className="rounded-2xl border border-amber-200/80 bg-amber-50/40 p-4">
            <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-amber-950">
              <ShieldAlert className="h-4 w-4 text-amber-700" aria-hidden="true" />
              4. Limitações e incertezas
            </div>
            <p className="mt-2.5 text-xs leading-relaxed text-graphite-800">
              {analysis.environmental_assessment?.limitations ??
                "Fotografias não permitem medir pH, umidade real ou composição química do solo. Confirme sempre fisicamente o substrato."}
            </p>
            {unverifiable.length > 0 && (
              <div className="mt-3 border-t border-amber-200/70 pt-2.5">
                <p className="text-[11px] font-semibold text-amber-950">
                  Não verificável pela fotografia:
                </p>
                <ul className="mt-1 list-disc space-y-0.5 pl-4 text-[11px] text-graphite-700">
                  {unverifiable.map((factor) => (
                    <li key={factor}>{factor}</li>
                  ))}
                </ul>
              </div>
            )}
          </section>
        </div>
      </div>
    </div>
  );
}
