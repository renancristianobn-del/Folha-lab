"use client";

import { ChevronLeft, ChevronRight, FileSearch, ImageIcon } from "lucide-react";
import { resolveApiMediaUrl } from "@/services/analyses";
import type { PlantAnalysisSummary } from "@/types/analysis";

const STATUS_BADGE: Record<string, { label: string; className: string }> = {
  completed: {
    label: "Identificada",
    className: "bg-leaf-100 text-forest-800",
  },
  inconclusive: {
    label: "Não conclusiva",
    className: "bg-amber-50 text-amber-900 border border-amber-200",
  },
  pending: {
    label: "Pendente",
    className: "bg-graphite-50 text-graphite-700 border border-graphite-200",
  },
  processing: {
    label: "Processando",
    className: "bg-graphite-50 text-graphite-700 border border-graphite-200",
  },
  failed: {
    label: "Falhou",
    className: "bg-red-50 text-red-700 border border-red-200",
  },
};

interface AnalysisHistoryPanelProps {
  items: PlantAnalysisSummary[];
  total: number;
  page: number;
  pageSize: number;
  isLoading: boolean;
  selectedId: string | null;
  onSelect: (analysisId: string) => void;
  onPageChange: (nextPage: number) => void;
  onStartNew: () => void;
}

export function AnalysisHistoryPanel({
  items,
  total,
  page,
  pageSize,
  isLoading,
  selectedId,
  onSelect,
  onPageChange,
  onStartNew,
}: AnalysisHistoryPanelProps) {
  const totalPages = Math.max(1, Math.ceil(total / pageSize));

  return (
    <div className="rounded-2xl border border-graphite-200 bg-white p-6 shadow-sm">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold text-forest-950">Histórico de análises</h2>
          <p className="text-xs text-graphite-500">
            Exibindo apenas análises pertencentes à sua conta ({total} no total).
          </p>
        </div>

        <button
          type="button"
          onClick={onStartNew}
          className="rounded-full bg-forest-800 px-4 py-2 text-xs font-medium text-white transition hover:bg-forest-900"
        >
          Nova análise
        </button>
      </div>

      {isLoading ? (
        <div className="mt-6 space-y-3">
          {[1, 2, 3].map((row) => (
            <div key={row} className="h-16 animate-pulse rounded-xl bg-graphite-50" />
          ))}
        </div>
      ) : items.length === 0 ? (
        <div className="mt-8 flex flex-col items-center justify-center rounded-2xl border border-dashed border-graphite-200 bg-graphite-50/60 px-6 py-10 text-center">
          <FileSearch className="h-8 w-8 text-graphite-400" aria-hidden="true" />
          <p className="mt-3 text-sm font-medium text-forest-950">
            Você ainda não realizou nenhuma análise
          </p>
          <p className="mt-1 max-w-sm text-xs text-graphite-500">
            Envie a primeira fotografia de uma planta para registrar espécies identificadas e
            acompanhar seu histórico aqui.
          </p>
          <button
            type="button"
            onClick={onStartNew}
            className="mt-4 rounded-full bg-forest-800 px-5 py-2 text-xs font-medium text-white transition hover:bg-forest-900"
          >
            Enviar primeira fotografia
          </button>
        </div>
      ) : (
        <>
          <ul className="mt-5 divide-y divide-graphite-200/80">
            {items.map((item) => {
              const badge = STATUS_BADGE[item.status] ?? STATUS_BADGE.pending;
              const thumbUrl = resolveApiMediaUrl(item.thumbnail_url);
              const isSelected = selectedId === item.id;
              return (
                <li key={item.id} className="py-3">
                  <button
                    type="button"
                    onClick={() => onSelect(item.id)}
                    className={`flex w-full items-center gap-4 rounded-xl p-2.5 text-left transition ${
                      isSelected
                        ? "bg-leaf-100/60 ring-1 ring-leaf-600/40"
                        : "hover:bg-graphite-50"
                    }`}
                  >
                    <div className="flex h-14 w-14 shrink-0 items-center justify-center overflow-hidden rounded-xl border border-graphite-200 bg-graphite-50">
                      {thumbUrl ? (
                        // eslint-disable-next-line @next/next/no-img-element
                        <img
                          src={thumbUrl}
                          alt={item.scientific_name ?? "Miniatura da análise"}
                          className="h-full w-full object-cover"
                        />
                      ) : (
                        <ImageIcon className="h-5 w-5 text-graphite-400" aria-hidden="true" />
                      )}
                    </div>

                    <div className="min-w-0 flex-1">
                      <p className="truncate text-sm font-semibold text-forest-950">
                        {item.common_name || item.scientific_name || "Espécie não confirmada"}
                      </p>
                      <p className="truncate text-xs text-graphite-500">
                        {item.scientific_name ? (
                          <span className="italic">{item.scientific_name}</span>
                        ) : (
                          "Sem espécie consolidada"
                        )}{" "}
                        · {new Date(item.created_at).toLocaleDateString("pt-BR")}
                        {item.image_count && item.image_count >= 2 ? ` · ${item.image_count} fotos` : ""}
                      </p>
                      {item.taxonomic_divergence_detected && (
                        <span className="mt-1 inline-block rounded-full border border-amber-200 bg-amber-50 px-2 py-0.5 text-[10px] font-medium text-amber-900">
                          Divergência taxonômica
                        </span>
                      )}
                    </div>

                    <span
                      className={`shrink-0 rounded-full px-2.5 py-1 text-[11px] font-medium ${badge.className}`}
                    >
                      {badge.label}
                    </span>
                  </button>
                </li>
              );
            })}
          </ul>

          {totalPages > 1 && (
            <div className="mt-4 flex items-center justify-between border-t border-graphite-200 pt-4 text-xs text-graphite-600">
              <span>
                Página {page + 1} de {totalPages}
              </span>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  disabled={page === 0}
                  onClick={() => onPageChange(page - 1)}
                  className="inline-flex items-center gap-1 rounded-lg border border-graphite-200 px-3 py-1.5 font-medium transition hover:bg-graphite-50 disabled:opacity-40"
                >
                  <ChevronLeft className="h-3.5 w-3.5" aria-hidden="true" />
                  Anterior
                </button>
                <button
                  type="button"
                  disabled={page + 1 >= totalPages}
                  onClick={() => onPageChange(page + 1)}
                  className="inline-flex items-center gap-1 rounded-lg border border-graphite-200 px-3 py-1.5 font-medium transition hover:bg-graphite-50 disabled:opacity-40"
                >
                  Próxima
                  <ChevronRight className="h-3.5 w-3.5" aria-hidden="true" />
                </button>
              </div>
            </div>
          )}
        </>
      )}
    </div>
  );
}
