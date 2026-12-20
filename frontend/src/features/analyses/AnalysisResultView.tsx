"use client";

import {
  AlertCircle,
  AlertTriangle,
  BookOpen,
  Bug,
  CheckCircle2,
  ClipboardCheck,
  Cpu,
  ExternalLink,
  Eye,
  FlaskConical,
  HelpCircle,
  Layers,
  Microscope,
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

const CONFIDENCE_TIER_BADGE: Record<string, { label: string; className: string }> = {
  high: {
    label: "Sustentação alta",
    className: "border-emerald-200 bg-emerald-50 text-emerald-900",
  },
  moderate: {
    label: "Sustentação moderada",
    className: "border-leaf-500/40 bg-leaf-100/70 text-forest-900",
  },
  low: {
    label: "Confiança baixa",
    className: "border-amber-200 bg-amber-50 text-amber-900",
  },
  inconclusive: {
    label: "Não conclusiva",
    className: "border-amber-300 bg-amber-50 text-amber-950",
  },
};

const QUALITATIVE_CONFIDENCE: Record<string, string> = {
  low: "Confiança baixa",
  medium: "Confiança moderada",
  high: "Confiança alta",
};

const PROVIDER_LABELS: Record<string, string> = {
  gemini: "IA Multimodal · Gemini",
  grok: "IA Multimodal · Grok (xAI)",
  preliminary_visual: "Triagem visual preliminar (limitada)",
};

const CALIBRATION_STATUS_LABEL: Record<string, string> = {
  not_empirically_validated: "Indisponível até validação empírica",
  experimental: "Experimental (corpus insuficiente)",
  empirically_validated: "Validada empiricamente",
};

const PROVIDER_DISPLAY_NAME: Record<string, string> = {
  plantnet: "Pl@ntNet",
  gbif: "GBIF",
  gemini: "Gemini",
  grok: "Grok (xAI)",
  pubmed: "PubMed",
  eppo: "EPPO",
};

function summarizeProviders(analysis: PlantAnalysisDetail): Array<{
  name: string;
  state: string;
  tone: "ok" | "warn" | "muted";
}> {
  const logs = analysis.providers_participated ?? [];
  const byProvider = new Map<string, typeof logs>();
  for (const item of logs) {
    const list = byProvider.get(item.provider) ?? [];
    list.push(item);
    byProvider.set(item.provider, list);
  }

  const rows: Array<{ name: string; state: string; tone: "ok" | "warn" | "muted" }> = [];
  const coreOrder = ["plantnet", "gbif", "gemini", "grok"];
  for (const key of coreOrder) {
    const entries = byProvider.get(key) ?? [];
    const name = PROVIDER_DISPLAY_NAME[key] ?? key;
    if (entries.length === 0) {
      if (key === "grok" && analysis.diagnosis_provider === "gemini") {
        rows.push({ name, state: "Não acionado (Gemini concluiu)", tone: "muted" });
      } else {
        rows.push({ name, state: "Não participou", tone: "muted" });
      }
      continue;
    }
    const okEntry = entries.find((e) => e.status === "success" || e.status === "fallback_success");
    if (okEntry) {
      const suffix = okEntry.status === "fallback_success" ? " (fallback)" : "";
      rows.push({
        name,
        state: `Concluído${suffix} · ${okEntry.latency_ms} ms`,
        tone: "ok",
      });
    } else {
      const last = entries[entries.length - 1];
      const reason = last.error_category || last.status;
      rows.push({
        name,
        state: `Falha (${reason}) · ${last.latency_ms} ms`,
        tone: "warn",
      });
    }
  }
  return rows;
}

const NUTRITIONAL_STATUS_LABEL: Record<string, string> = {
  compatible_symptom: "Sintoma compatível",
  hypothesis: "Hipótese nutricional",
  requires_lab_confirmation: "Requer exame laboratorial",
};

const SOURCE_TIER_LABEL: Record<string, string> = {
  institutional_curated: "Fonte institucional",
  peer_reviewed_api: "Literatura revisada por pares",
  taxonomic_authority: "Autoridade taxonômica",
};

const CAPTURE_ROLE_LABEL: Record<string, string> = {
  detail: "Fotografia A · Detalhamento",
  overview: "Fotografia B · Visão geral",
  legacy: "Fotografia registrada",
};

function formatPercent(score: string | number | null | undefined): string | null {
  if (score === null || score === undefined) return null;
  const numeric = typeof score === "number" ? score : Number(score);
  if (Number.isNaN(numeric)) return null;
  return `${Math.round(numeric * 100)}%`;
}

function SemanticBadge({
  tone,
  children,
}: {
  tone: "observation" | "hypothesis" | "recommendation" | "lab";
  children: string;
}) {
  const styles = {
    observation: "border-emerald-200 bg-emerald-50 text-emerald-900",
    hypothesis: "border-amber-200 bg-amber-50 text-amber-950",
    recommendation: "border-leaf-500/40 bg-leaf-100/60 text-forest-900",
    lab: "border-slate-300 bg-slate-100 text-slate-800",
  }[tone];

  return (
    <span
      className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-[10px] font-semibold uppercase tracking-wide ${styles}`}
    >
      {children}
    </span>
  );
}

interface AnalysisResultViewProps {
  analysis: PlantAnalysisDetail;
}

export function AnalysisResultView({ analysis }: AnalysisResultViewProps) {
  const rawScoreText = formatPercent(
    analysis.reconciliation?.raw_provider_score ?? analysis.confidence_score
  );
  const reconciliation = analysis.reconciliation ?? null;
  const tierKey =
    reconciliation?.confidence_tier ??
    (analysis.status === "inconclusive" ? "inconclusive" : "moderate");
  const tierBadge = CONFIDENCE_TIER_BADGE[tierKey] ?? CONFIDENCE_TIER_BADGE.inconclusive;

  const providerLabel = analysis.diagnosis_provider
    ? PROVIDER_LABELS[analysis.diagnosis_provider] ?? analysis.diagnosis_provider
    : null;

  const health = analysis.health_diagnostic;
  const env = analysis.environmental_assessment;
  const soil = env?.apparent_soil_characteristics;
  const unverifiable = soil?.unverifiable_factors ?? [];
  const morphology = health?.morphological_profile ?? null;
  const nutritional = health?.nutritional_hypotheses ?? [];
  const alternativeHypotheses = health?.alternative_hypotheses ?? [];
  const references = analysis.scientific_references ?? [];
  const knowledgeWarnings = analysis.knowledge_warnings ?? [];

  const galleryImages =
    analysis.images.length > 0
      ? analysis.images
      : analysis.thumbnail_url
        ? [
            {
              id: "primary",
              image_type: "leaf" as const,
              capture_role: "legacy" as const,
              mime_type: "image/jpeg",
              file_size: 0,
              image_url: analysis.thumbnail_url,
              created_at: analysis.created_at,
            },
          ]
        : [];

  const userDeclaredLabel = [
    analysis.user_declared_plant?.common_name,
    analysis.user_declared_plant?.scientific_name,
    analysis.user_declared_plant?.cultivar,
  ]
    .filter(Boolean)
    .join(" · ");

  const isPreliminaryOnly = analysis.diagnosis_provider === "preliminary_visual";
  const supportIndexText = formatPercent(reconciliation?.evidence_support_index ?? null);
  const calibratedProbText =
    reconciliation?.calibration_status === "empirically_validated" &&
    reconciliation?.calibrated_probability !== null &&
    reconciliation?.calibrated_probability !== undefined
      ? formatPercent(reconciliation.calibrated_probability)
      : null;
  const calibrationLabel =
    CALIBRATION_STATUS_LABEL[reconciliation?.calibration_status ?? "not_empirically_validated"] ??
    "Indisponível até validação empírica";
  const missingEvidences = reconciliation?.missing_evidences ?? [];
  const providerSummaryRows =
    (analysis.providers_participated?.length ?? 0) > 0 ? summarizeProviders(analysis) : [];

  return (
    <article className="space-y-6 rounded-2xl border border-graphite-200 bg-white p-5 shadow-sm sm:p-7">
      {/* SECTION 1 & 2: BOTANICAL IDENTIFICATION + 3 SEPARATED CONFIDENCE INDICATORS */}
      <header className="space-y-4 border-b border-graphite-200 pb-6">
        <div className="flex flex-col justify-between gap-4 lg:flex-row lg:items-start">
          <div className="space-y-1">
            <p className="text-xs font-semibold uppercase tracking-[0.16em] text-leaf-600">
              {isPreliminaryOnly
                ? "Triagem visual preliminar (limitada)"
                : "Relatório multimodal científico"}{" "}
              · {new Date(analysis.created_at).toLocaleString("pt-BR")}
            </p>
            <h2 className="text-2xl font-semibold tracking-tight text-forest-950 sm:text-3xl">
              {analysis.common_name || analysis.scientific_name || "Identificação não conclusiva"}
            </h2>
            {analysis.scientific_name && (
              <p className="text-sm italic text-graphite-700">
                {analysis.scientific_name}
                {analysis.taxonomic_rank ? ` · rank ${analysis.taxonomic_rank}` : ""}
              </p>
            )}
            {userDeclaredLabel && (
              <p className="pt-1 text-xs text-graphite-600">
                <strong className="font-semibold text-forest-900">
                  Hipótese informada pelo usuário:
                </strong>{" "}
                {userDeclaredLabel}
              </p>
            )}
          </div>

          <div className="flex flex-wrap items-center gap-2 text-xs">
            {analysis.family && (
              <span className="rounded-full bg-leaf-100 px-3 py-1 font-medium text-forest-900">
                Família: {analysis.family}
              </span>
            )}
            <span className={`rounded-full border px-3 py-1 font-semibold ${tierBadge.className}`}>
              {tierBadge.label}
            </span>
            {rawScoreText && (
              <span className="rounded-full border border-graphite-200 bg-graphite-50 px-3 py-1 font-medium text-graphite-700">
                Score visual bruto: {rawScoreText}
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

        {/* Taxonomic Divergence Alert */}
        {(analysis.taxonomic_divergence_detected || reconciliation?.divergence_detected) && (
          <div
            role="alert"
            className="flex items-start gap-3 rounded-xl border border-amber-300 bg-amber-50 px-4 py-3.5 text-xs leading-relaxed text-amber-950"
          >
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-700" aria-hidden="true" />
            <div>
              <p className="font-semibold">Divergência taxonômica detectada</p>
              <p className="mt-0.5">
                A planta informada pelo usuário diverge da correspondência visual independente. O
                FolhaLab evitou forçar uma identificação definitiva; revise as evidências
                morfológicas abaixo ou reenvie fotografias mais próximas de folhas desenvolvidas.
              </p>
            </div>
          </div>
        )}

        {/* Identification Notice & Fallback Notices */}
        <div className="grid gap-3 lg:grid-cols-2">
          {analysis.identification_notice && (
            <div className="flex items-start gap-2.5 rounded-xl border border-forest-800/15 bg-leaf-100/35 px-4 py-3 text-xs leading-relaxed text-forest-950">
              <Sprout className="mt-0.5 h-4 w-4 shrink-0 text-forest-800" aria-hidden="true" />
              <span>{analysis.identification_notice}</span>
            </div>
          )}

          {analysis.diagnosis_used_fallback ? (
            <div
              role="status"
              className="flex items-start gap-2.5 rounded-xl border border-amber-200 bg-amber-50/70 px-4 py-3 text-xs leading-relaxed text-amber-950"
            >
              <RefreshCw className="mt-0.5 h-4 w-4 shrink-0 text-amber-700" aria-hidden="true" />
              <span>
                {analysis.diagnosis_notice ??
                  "Análise concluída via provedor alternativo (Grok/xAI) após indisponibilidade temporária do provedor principal."}
              </span>
            </div>
          ) : (
            analysis.diagnosis_notice && (
              <div
                role="status"
                className="flex items-start gap-2.5 rounded-xl border border-graphite-200 bg-graphite-50 px-4 py-3 text-xs leading-relaxed text-graphite-700"
              >
                <AlertCircle
                  className="mt-0.5 h-4 w-4 shrink-0 text-graphite-500"
                  aria-hidden="true"
                />
                <span>{analysis.diagnosis_notice}</span>
              </div>
            )
          )}
        </div>
      </header>

      {/* SECTION 2 DETAILS + PHOTO GALLERY + ALTERNATIVES */}
      <section className="grid gap-5 xl:grid-cols-12">
        <div className="space-y-4 xl:col-span-5">
          <div className="grid gap-3 sm:grid-cols-2">
            {galleryImages.map((img) => {
              const src = resolveApiMediaUrl(img.image_url);
              if (!src) return null;
              const roleLabel =
                CAPTURE_ROLE_LABEL[img.capture_role ?? "legacy"] ?? "Fotografia registrada";
              const qTier = img.quality_metrics?.quality_tier;
              return (
                <figure
                  key={img.id}
                  className="overflow-hidden rounded-xl border border-graphite-200 bg-graphite-50"
                >
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img
                    src={src}
                    alt={`${roleLabel} — ${analysis.scientific_name ?? "planta"}`}
                    className="aspect-[4/3] w-full object-cover"
                  />
                  <figcaption className="flex items-center justify-between gap-2 px-3 py-2 text-[11px] text-graphite-600">
                    <span className="truncate font-medium text-forest-950">{roleLabel}</span>
                    {qTier && (
                      <span className="shrink-0 rounded-full bg-white px-2 py-0.5 text-[10px] font-medium uppercase text-graphite-600 ring-1 ring-graphite-200">
                        {qTier}
                      </span>
                    )}
                  </figcaption>
                </figure>
              );
            })}
          </div>

          <div className="rounded-xl border border-graphite-200 bg-graphite-50/50 p-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <p className="text-xs font-semibold uppercase tracking-wide text-forest-900">
                1. Candidatos taxonômicos alternativos
              </p>
              <span className="text-[10px] font-medium text-graphite-500">
                Score visual bruto Pl@ntNet
              </span>
            </div>
            {analysis.alternatives.length === 0 ? (
              <p className="mt-2 text-xs text-graphite-500">
                Nenhuma espécie alternativa adicional foi retornada nesta consulta.
              </p>
            ) : (
              <>
                <p className="mt-1 text-[11px] text-graphite-500">
                  Comparação relativa do score visual retornado pelo provedor (não representa
                  probabilidade calibrada).
                </p>
                <ul className="mt-3 space-y-2.5 text-xs">
                  {analysis.alternatives.map((alt) => {
                    const scorePct = Math.max(0, Math.min(100, Math.round(alt.confidence_score * 100)));
                    return (
                      <li
                        key={`${alt.scientific_name}-${alt.confidence_score}`}
                        className="space-y-1 rounded-lg border border-graphite-200/70 bg-white px-3 py-2"
                      >
                        <div className="flex items-center justify-between gap-3">
                          <div className="min-w-0">
                            <span className="block truncate font-medium italic text-forest-950">
                              {alt.scientific_name}
                            </span>
                            <span className="text-[11px] text-graphite-500">
                              {[alt.common_name, alt.family].filter(Boolean).join(" · ") ||
                                "Candidata visual"}
                            </span>
                          </div>
                          <span className="shrink-0 font-semibold text-forest-900">
                            {scorePct}%
                          </span>
                        </div>
                        <div
                          className="h-1.5 w-full overflow-hidden rounded-full bg-leaf-100"
                          role="progressbar"
                          aria-valuenow={scorePct}
                          aria-valuemin={0}
                          aria-valuemax={100}
                          aria-label={`Score visual bruto de ${alt.scientific_name}: ${scorePct}%`}
                        >
                          <div
                            className="h-full rounded-full bg-forest-800/80"
                            style={{ width: `${Math.max(4, scorePct)}%` }}
                          />
                        </div>
                      </li>
                    );
                  })}
                </ul>
              </>
            )}
          </div>
        </div>

        {/* Section 2 (Confidence & Reconciliation Evidences) + Section 3 (Morphology) */}
        <div className="space-y-4 xl:col-span-7">
          {reconciliation && (
            <div className="rounded-xl border border-graphite-200 p-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3 className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-forest-900">
                  <Microscope className="h-4 w-4 text-leaf-600" aria-hidden="true" />
                  2. Grau de confiança e reconciliação taxonômica
                </h3>
                {reconciliation.top_margin !== null && (
                  <span className="text-[11px] text-graphite-500">
                    Margem Top-1 vs Top-2: {Math.round(reconciliation.top_margin * 100)} p.p.
                  </span>
                )}
              </div>

              {/* 3 Separated Taxonomic Confidence Indicators */}
              <div className="mt-3 grid gap-2.5 sm:grid-cols-3">
                <div className="rounded-lg border border-graphite-200 bg-graphite-50/70 p-2.5">
                  <p className="text-[10px] font-semibold uppercase tracking-wide text-graphite-500">
                    Score Pl@ntNet (bruto)
                  </p>
                  <p className="mt-1 text-base font-semibold text-forest-950">
                    {rawScoreText ?? "—"}
                  </p>
                  <p className="mt-0.5 text-[10px] text-graphite-500">
                    Similaridade visual bruta; não equivale a probabilidade de acerto.
                  </p>
                </div>

                <div className="rounded-lg border border-leaf-500/30 bg-leaf-100/30 p-2.5">
                  <p className="text-[10px] font-semibold uppercase tracking-wide text-forest-900">
                    Sustentação taxonômica
                  </p>
                  <p className="mt-1 text-base font-semibold text-forest-950">
                    {tierBadge.label}
                    {supportIndexText ? ` (${supportIndexText})` : ""}
                  </p>
                  <p className="mt-0.5 text-[10px] text-graphite-600">
                    Índice composto de evidências independentes (sem dupla contagem).
                  </p>
                </div>

                <div className="rounded-lg border border-slate-200 bg-slate-50 p-2.5">
                  <p className="text-[10px] font-semibold uppercase tracking-wide text-slate-600">
                    Probabilidade calibrada
                  </p>
                  <p className="mt-1 text-sm font-semibold text-slate-900">
                    {calibratedProbText ?? calibrationLabel}
                  </p>
                  <p className="mt-0.5 text-[10px] text-slate-600">
                    {calibratedProbText
                      ? "Calibrada sobre corpus rotulado."
                      : "Aguarda corpus fotográfico rotulado por especialistas."}
                  </p>
                </div>
              </div>

              {missingEvidences.length > 0 && (
                <div className="mt-2.5 rounded-lg border border-amber-200/80 bg-amber-50/60 px-3 py-2 text-[11px] text-amber-950">
                  <strong>Evidências ausentes (reduzem a sustentação):</strong>{" "}
                  {missingEvidences.join("; ")}.
                </div>
              )}

              {providerSummaryRows.length > 0 && (
                <div className="mt-3 rounded-lg border border-graphite-200/80 bg-white p-2.5">
                  <p className="text-[10px] font-semibold uppercase tracking-wide text-graphite-500">
                    Provedores participantes nesta execução
                  </p>
                  <div className="mt-1.5 grid gap-1.5 sm:grid-cols-2">
                    {providerSummaryRows.map((row) => (
                      <div
                        key={row.name}
                        className="flex items-center justify-between gap-2 rounded bg-graphite-50 px-2 py-1 text-[11px]"
                      >
                        <span className="font-semibold text-forest-950">{row.name}</span>
                        <span
                          className={
                            row.tone === "ok"
                              ? "text-emerald-800"
                              : row.tone === "warn"
                                ? "text-amber-900"
                                : "text-graphite-500"
                          }
                        >
                          {row.state}
                        </span>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              <div className="mt-3 grid gap-3 sm:grid-cols-2">
                <div className="rounded-lg bg-emerald-50/60 p-3">
                  <p className="text-[11px] font-semibold text-emerald-950">
                    Evidências favoráveis
                  </p>
                  {reconciliation.favorable_evidence.length > 0 ? (
                    <ul className="mt-1.5 list-disc space-y-1 pl-4 text-xs text-graphite-700">
                      {reconciliation.favorable_evidence.map((ev) => (
                        <li key={ev}>{ev}</li>
                      ))}
                    </ul>
                  ) : (
                    <p className="mt-1 text-xs text-graphite-500">
                      Nenhuma evidência forte registrada.
                    </p>
                  )}
                </div>

                <div className="rounded-lg bg-amber-50/70 p-3">
                  <p className="text-[11px] font-semibold text-amber-950">
                    Evidências contrárias ou alertas
                  </p>
                  {reconciliation.contrary_evidence.length > 0 ? (
                    <ul className="mt-1.5 list-disc space-y-1 pl-4 text-xs text-graphite-700">
                      {reconciliation.contrary_evidence.map((ev) => (
                        <li key={ev}>{ev}</li>
                      ))}
                    </ul>
                  ) : (
                    <p className="mt-1 text-xs text-graphite-500">
                      Sem contradições relevantes detectadas.
                    </p>
                  )}
                </div>
              </div>
            </div>
          )}

          {/* Section 3: Morphological Characteristics */}
          <div className="rounded-xl border border-graphite-200 p-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-forest-900">
                <Layers className="h-4 w-4 text-leaf-600" aria-hidden="true" />
                3. Características morfológicas observadas
              </h3>
              <SemanticBadge tone="observation">Observação confirmada na imagem</SemanticBadge>
            </div>

            {morphology ? (
              <dl className="mt-3 grid gap-x-4 gap-y-2.5 text-xs sm:grid-cols-2 lg:grid-cols-3">
                {[
                  ["Formato foliar", morphology.leaf_shape],
                  ["Coloração", morphology.coloration],
                  ["Textura visual", morphology.visual_texture],
                  ["Nervuras", morphology.venation],
                  ["Margens", morphology.margins],
                  ["Disposição foliar", morphology.leaf_arrangement],
                  ["Estrutura e porte", morphology.plant_structure],
                  ["Estágio aparente", morphology.apparent_growth_stage],
                  ["Compatibilidade A ↔ B", morphology.cross_photo_compatibility],
                ]
                  .filter(([, val]) => Boolean(val))
                  .map(([label, val]) => (
                    <div key={label} className="rounded-lg bg-graphite-50/80 px-3 py-2">
                      <dt className="text-[11px] font-semibold text-forest-950">{label}</dt>
                      <dd className="mt-0.5 text-graphite-700">{val}</dd>
                    </div>
                  ))}
              </dl>
            ) : (
              <p className="mt-2 text-xs text-graphite-500">
                Perfil morfológico detalhado disponível para análises realizadas no novo fluxo
                multimodal de duas fotografias.
              </p>
            )}
          </div>
        </div>
      </section>

      {/* SECTION 4 & 5: GENERAL VISUAL CONDITION + OBSERVED SYMPTOMS */}
      <section className="grid gap-5 lg:grid-cols-12">
        <div className="rounded-xl border border-graphite-200 bg-graphite-50/50 p-4 lg:col-span-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-forest-900">
              <Eye className="h-4 w-4 text-leaf-600" aria-hidden="true" />
              4. Condição visual geral
            </h3>
            {health && (
              <span className="rounded-full bg-white px-2.5 py-0.5 text-[10px] font-medium text-graphite-700 ring-1 ring-graphite-200">
                {QUALITATIVE_CONFIDENCE[health.confidence_level] ?? health.confidence_level}
              </span>
            )}
          </div>
          <p className="mt-3 text-base font-semibold text-forest-950">
            {health
              ? HEALTH_LABELS[health.general_health] ?? health.general_health
              : "Avaliação visual ainda não registrada."}
          </p>
          {health?.water_stress_indicators?.visual_note && (
            <p className="mt-2.5 rounded-lg border border-graphite-200/80 bg-white p-3 text-xs leading-relaxed text-graphite-700">
              {health.water_stress_indicators.visual_note}
            </p>
          )}
        </div>

        <div className="rounded-xl border border-graphite-200 p-4 lg:col-span-8">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-forest-900">
              <CheckCircle2 className="h-4 w-4 text-leaf-600" aria-hidden="true" />
              5. Sintomas e alterações encontrados
            </h3>
            <SemanticBadge tone="observation">Observação confirmada na imagem</SemanticBadge>
          </div>

          {health && health.visible_symptoms.length > 0 ? (
            <ul className="mt-3 grid gap-2 text-xs leading-relaxed text-graphite-800 sm:grid-cols-2">
              {health.visible_symptoms.map((item) => (
                <li
                  key={item}
                  className="flex items-start gap-2 rounded-lg bg-emerald-50/50 px-3 py-2"
                >
                  <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-forest-800" />
                  <span>{item}</span>
                </li>
              ))}
            </ul>
          ) : (
            <p className="mt-2.5 text-xs text-graphite-500">
              Nenhum sintoma foliar conclusivo registrado para estas fotografias.
            </p>
          )}
        </div>
      </section>

      {/* SECTION 6 & 7: NUTRITIONAL DEFICIENCIES + DISEASES & PESTS */}
      <section className="grid gap-5 lg:grid-cols-2">
        {/* Section 6: Species-Specific Nutritional Deficiencies */}
        <div className="rounded-xl border border-graphite-200 p-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-forest-900">
              <FlaskConical className="h-4 w-4 text-leaf-600" aria-hidden="true" />
              6. Possíveis deficiências nutricionais
            </h3>
            <div className="flex gap-1.5">
              <SemanticBadge tone="hypothesis">Hipótese</SemanticBadge>
              <SemanticBadge tone="lab">Exame complementar</SemanticBadge>
            </div>
          </div>

          {nutritional.length > 0 ? (
            <div className="mt-3 space-y-3">
              {nutritional.map((item) => (
                <div
                  key={`${item.nutrient}-${item.symptom_pattern}`}
                  className="rounded-lg border border-graphite-200/80 bg-graphite-50/60 p-3 text-xs"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-semibold text-forest-950">{item.nutrient}</span>
                    <div className="flex flex-wrap gap-1.5">
                      <span className="rounded-full bg-amber-50 px-2 py-0.5 text-[10px] font-medium text-amber-900 ring-1 ring-amber-200">
                        {NUTRITIONAL_STATUS_LABEL[item.status] ?? item.status}
                      </span>
                      {item.qualitative_confidence && (
                        <span className="rounded-full bg-white px-2 py-0.5 text-[10px] font-medium text-graphite-600 ring-1 ring-graphite-200">
                          {QUALITATIVE_CONFIDENCE[item.qualitative_confidence] ??
                            item.qualitative_confidence}
                        </span>
                      )}
                    </div>
                  </div>
                  <p className="mt-1.5 text-graphite-700">{item.symptom_pattern}</p>
                  {item.leaf_age_affected && (
                    <p className="mt-1 text-[11px] text-graphite-600">
                      <strong>Idade foliar afetada:</strong> {item.leaf_age_affected}
                    </p>
                  )}
                  {item.confirmation_method && (
                    <p className="mt-1 text-[11px] text-forest-900">
                      <strong>Como confirmar:</strong> {item.confirmation_method}
                    </p>
                  )}
                </div>
              ))}
            </div>
          ) : (
            <p className="mt-3 text-xs leading-relaxed text-graphite-600">
              Nenhuma hipótese de deficiência nutricional específica foi emitida para esta análise
              (espécie não confirmada ou sem padrão foliar característico). O FolhaLab não recomenda
              dosagens de fertilizantes sem análise laboratorial.
            </p>
          )}
        </div>

        {/* Section 7: Possible Diseases & Pests */}
        <div className="rounded-xl border border-graphite-200 p-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-forest-900">
              <Bug className="h-4 w-4 text-leaf-600" aria-hidden="true" />
              7. Possíveis doenças e pragas
            </h3>
            <SemanticBadge tone="hypothesis">Hipótese não confirmada</SemanticBadge>
          </div>

          {health && health.possible_diseases.length > 0 ? (
            <div className="mt-3 space-y-3">
              {health.possible_diseases.map((item, idx) => (
                <div
                  key={`${item.category ?? "hyp"}-${idx}`}
                  className="rounded-lg border border-graphite-200/80 bg-graphite-50/60 p-3 text-xs"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-semibold text-forest-950">{item.label}</span>
                    {item.qualitative_confidence && (
                      <span className="rounded-full bg-white px-2 py-0.5 text-[10px] font-medium text-graphite-600 ring-1 ring-graphite-200">
                        {QUALITATIVE_CONFIDENCE[item.qualitative_confidence] ??
                          item.qualitative_confidence}
                      </span>
                    )}
                  </div>
                  {item.supporting_symptoms && item.supporting_symptoms.length > 0 && (
                    <p className="mt-1.5 text-[11px] text-graphite-700">
                      <strong className="text-emerald-900">Sustenta:</strong>{" "}
                      {item.supporting_symptoms.join("; ")}
                    </p>
                  )}
                  {item.non_matching_symptoms && item.non_matching_symptoms.length > 0 && (
                    <p className="mt-1 text-[11px] text-graphite-700">
                      <strong className="text-amber-900">Não corresponde / incerto:</strong>{" "}
                      {item.non_matching_symptoms.join("; ")}
                    </p>
                  )}
                  {item.confirmation_method && (
                    <p className="mt-1 text-[11px] text-forest-900">
                      <strong>Como confirmar ou descartar:</strong> {item.confirmation_method}
                    </p>
                  )}
                  {item.reference_ids && item.reference_ids.length > 0 && (
                    <div className="mt-1.5 flex flex-wrap gap-1">
                      {item.reference_ids.map((rid) => (
                        <span
                          key={rid}
                          className="rounded bg-leaf-100 px-1.5 py-0.5 text-[10px] font-semibold text-forest-900"
                        >
                          [{rid}]
                        </span>
                      ))}
                    </div>
                  )}
                </div>
              ))}
            </div>
          ) : (
            <p className="mt-3 text-xs text-graphite-600">
              Nenhuma hipótese patológica ou de praga específica foi sustentada pelas fotografias
              atuais.
            </p>
          )}
        </div>
      </section>

      {/* SECTION 8 & 9: ALTERNATIVE HYPOTHESES + RECOMMENDATIONS */}
      <section className="grid gap-5 lg:grid-cols-2">
        <div className="rounded-xl border border-graphite-200 p-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-forest-900">
              <HelpCircle className="h-4 w-4 text-leaf-600" aria-hidden="true" />
              8. Hipóteses alternativas e contexto ambiental
            </h3>
            <SemanticBadge tone="hypothesis">Hipótese</SemanticBadge>
          </div>

          <div className="mt-3 space-y-3 text-xs">
            {alternativeHypotheses.length > 0 ? (
              <ul className="space-y-2">
                {alternativeHypotheses.map((alt) => (
                  <li
                    key={alt.cause}
                    className="rounded-lg bg-graphite-50 px-3 py-2 text-graphite-700"
                  >
                    <strong className="text-forest-950">{alt.cause}:</strong> {alt.rationale}
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-graphite-500">
                Considere fatores abióticos (luz, temperatura, ventilação, estágio juvenil) antes de
                intervenções corretivas.
              </p>
            )}

            {env && (
              <dl className="grid gap-2 border-t border-graphite-200/80 pt-3 sm:grid-cols-2">
                <div className="rounded-lg bg-graphite-50/80 p-2.5">
                  <dt className="flex items-center gap-1 text-[11px] font-semibold text-forest-950">
                    <Sun className="h-3.5 w-3.5 text-leaf-600" aria-hidden="true" />
                    Iluminação aparente
                  </dt>
                  <dd className="mt-0.5 text-graphite-700">{env.lighting_assessment}</dd>
                </div>
                <div className="rounded-lg bg-graphite-50/80 p-2.5">
                  <dt className="text-[11px] font-semibold text-forest-950">
                    Drenagem (hipótese)
                  </dt>
                  <dd className="mt-0.5 text-graphite-700">{env.drainage_assessment}</dd>
                </div>
              </dl>
            )}
          </div>
        </div>

        <div className="rounded-xl border border-graphite-200 p-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-forest-900">
              <ClipboardCheck className="h-4 w-4 text-leaf-600" aria-hidden="true" />
              9. Recomendações de investigação e manejo
            </h3>
            <SemanticBadge tone="recommendation">Recomendação</SemanticBadge>
          </div>

          {health && health.recommendations.length > 0 ? (
            <ul className="mt-3 space-y-2 text-xs leading-relaxed text-graphite-700">
              {health.recommendations.map((rec) => (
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
            <p className="mt-3 text-xs text-graphite-500">Nenhuma recomendação registrada.</p>
          )}
        </div>
      </section>

      {/* SECTION 10 & 11: LIMITATIONS + SCIENTIFIC REFERENCES */}
      <section className="grid gap-5 lg:grid-cols-12">
        <div className="rounded-xl border border-amber-200 bg-amber-50/40 p-4 lg:col-span-5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-amber-950">
              <ShieldAlert className="h-4 w-4 text-amber-700" aria-hidden="true" />
              10. Limitações da análise
            </h3>
            <SemanticBadge tone="lab">Exame complementar</SemanticBadge>
          </div>
          <p className="mt-2.5 text-xs leading-relaxed text-graphite-800">
            {env?.limitations ??
              "Fotografias não permitem medir pH, umidade real ou composição química do solo. Confirme sempre fisicamente o substrato e realize exames laboratoriais quando necessário."}
          </p>
          {unverifiable.length > 0 && (
            <ul className="mt-2.5 list-disc space-y-0.5 border-t border-amber-200/70 pt-2 pl-4 text-[11px] text-graphite-700">
              {unverifiable.map((factor) => (
                <li key={factor}>{factor}</li>
              ))}
            </ul>
          )}
        </div>

        <div className="rounded-xl border border-graphite-200 p-4 lg:col-span-7">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-forest-900">
              <BookOpen className="h-4 w-4 text-leaf-600" aria-hidden="true" />
              11. Referências científicas consultadas
            </h3>
            <span className="text-[11px] text-graphite-500">
              {references.length}{" "}
              {references.length === 1 ? "fonte verificável" : "fontes verificáveis"}
            </span>
          </div>

          {references.length > 0 ? (
            <ul className="mt-3 divide-y divide-graphite-200/70 text-xs">
              {references.map((ref) => (
                <li key={ref.ref_id} className="py-2.5 first:pt-0 last:pb-0">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="inline-flex items-center gap-1.5 font-semibold text-forest-950">
                      <span className="rounded bg-leaf-100 px-1.5 py-0.5 text-[10px] text-forest-900">
                        {ref.ref_id}
                      </span>
                      {ref.source_name}
                    </span>
                    <span className="text-[10px] text-graphite-500">
                      {SOURCE_TIER_LABEL[ref.source_tier] ?? ref.source_tier} · consultado em{" "}
                      {ref.retrieved_at}
                    </span>
                  </div>
                  <a
                    href={ref.url}
                    target="_blank"
                    rel="noreferrer"
                    className="mt-1 inline-flex items-center gap-1 font-medium text-forest-800 hover:underline"
                  >
                    <span>{ref.title}</span>
                    <ExternalLink className="h-3 w-3 shrink-0" aria-hidden="true" />
                  </a>
                  {ref.summary && (
                    <p className="mt-0.5 text-[11px] text-graphite-600">{ref.summary}</p>
                  )}
                </li>
              ))}
            </ul>
          ) : (
            <p className="mt-3 text-xs leading-relaxed text-graphite-600">
              Nenhuma referência científica específica foi vinculada a esta consulta (espécie não
              confirmada ou sem correspondência externa disponível). A ausência de referências não
              indica ausência de doenças ou pragas.
            </p>
          )}

          {knowledgeWarnings.length > 0 && (
            <div className="mt-3 rounded-lg bg-graphite-50 px-3 py-2 text-[11px] text-graphite-600">
              {knowledgeWarnings.join(" ")}
            </div>
          )}
        </div>
      </section>
    </article>
  );
}
