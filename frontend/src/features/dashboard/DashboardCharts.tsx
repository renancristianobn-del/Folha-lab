"use client";

import { useMemo, useState } from "react";
import { BarChart3, Sprout, TrendingUp } from "lucide-react";
import type { PlantAnalysisSummary } from "@/types/analysis";

interface DashboardChartsProps {
  items: PlantAnalysisSummary[];
  isLoading: boolean;
}

export function DashboardCharts({ items, isLoading }: DashboardChartsProps) {
  const [hoveredDay, setHoveredDay] = useState<string | null>(null);

  // Real timeline buckets grouped by YYYY-MM-DD from user's actual analyses
  const timeline = useMemo(() => {
    const counts = new Map<string, number>();
    for (const item of items) {
      const date = new Date(item.created_at);
      if (Number.isNaN(date.getTime())) continue;
      const key = date.toISOString().slice(0, 10);
      counts.set(key, (counts.get(key) ?? 0) + 1);
    }
    return Array.from(counts.entries())
      .sort(([a], [b]) => a.localeCompare(b))
      .slice(-10)
      .map(([iso, count]) => {
        const [, month, day] = iso.split("-");
        return { iso, label: `${day}/${month}`, count };
      });
  }, [items]);

  // Real species distribution from identified analyses
  const speciesDistribution = useMemo(() => {
    const map = new Map<
      string,
      { scientific: string; common: string | null; family: string | null; count: number }
    >();
    let totalIdentified = 0;
    for (const item of items) {
      if (!item.scientific_name) continue;
      totalIdentified += 1;
      const existing = map.get(item.scientific_name);
      if (existing) {
        existing.count += 1;
      } else {
        map.set(item.scientific_name, {
          scientific: item.scientific_name,
          common: item.common_name,
          family: item.family,
          count: 1,
        });
      }
    }
    return {
      totalIdentified,
      rows: Array.from(map.values())
        .sort((a, b) => b.count - a.count)
        .slice(0, 5),
    };
  }, [items]);

  const maxDayCount = Math.max(1, ...timeline.map((d) => d.count));
  const activePoint = timeline.find((d) => d.iso === hoveredDay) ?? null;

  return (
    <section
      aria-label="Gráficos reais da conta"
      className="grid gap-5 lg:grid-cols-12"
    >
      {/* Chart 1: Evolution over time */}
      <article className="folha-card p-5 lg:col-span-7">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="flex items-center gap-2 text-sm font-semibold text-forest-950">
              <TrendingUp className="h-4 w-4 text-forest-800" aria-hidden="true" />
              Evolução de análises por data
            </h2>
            <p className="mt-0.5 text-xs text-graphite-500">
              Unidade: análises/dia · baseado nos registros reais exibidos na conta
            </p>
          </div>
          {activePoint && (
            <span
              role="status"
              className="rounded-full bg-leaf-100 px-3 py-1 text-xs font-semibold text-forest-900"
            >
              {activePoint.label}: {activePoint.count}{" "}
              {activePoint.count === 1 ? "análise" : "análises"}
            </span>
          )}
        </div>

        {isLoading ? (
          <div className="mt-5 h-44 animate-pulse rounded-xl bg-graphite-100" />
        ) : timeline.length < 2 ? (
          <div className="mt-4 flex h-44 flex-col items-center justify-center rounded-xl border border-dashed border-graphite-200 bg-canvas px-4 text-center">
            <BarChart3 className="h-6 w-6 text-leaf-500" aria-hidden="true" />
            <p className="mt-2 text-xs font-semibold text-forest-950">
              Dados insuficientes para série temporal
            </p>
            <p className="mt-1 max-w-sm text-[11px] text-graphite-500">
              Registre análises em pelo menos dois dias distintos para visualizar a curva real de
              evolução ao longo do tempo.
            </p>
          </div>
        ) : (
          <div className="mt-5">
            <svg
              viewBox="0 0 480 175"
              role="img"
              aria-label="Gráfico de barras e linha mostrando a quantidade real de análises por data"
              className="h-44 w-full overflow-visible"
            >
              {/* Horizontal reference gridlines */}
              {[0, 0.5, 1].map((ratio) => {
                const y = 135 - ratio * 105;
                const val = Math.round(maxDayCount * ratio);
                return (
                  <g key={ratio}>
                    <line
                      x1="34"
                      y1={y}
                      x2="470"
                      y2={y}
                      stroke="#E4EAE3"
                      strokeDasharray="3 3"
                    />
                    <text
                      x="26"
                      y={y + 4}
                      textAnchor="end"
                      className="fill-graphite-500 text-[10px]"
                    >
                      {val}
                    </text>
                  </g>
                );
              })}

              {timeline.map((point, idx) => {
                const step = 420 / timeline.length;
                const barWidth = Math.min(34, step * 0.52);
                const x = 44 + idx * step + (step - barWidth) / 2;
                const height = Math.max(6, (point.count / maxDayCount) * 105);
                const y = 135 - height;
                const isHovered = hoveredDay === point.iso;

                return (
                  <g
                    key={point.iso}
                    tabIndex={0}
                    role="button"
                    aria-label={`${point.label}: ${point.count} ${point.count === 1 ? "análise" : "análises"}`}
                    onMouseEnter={() => setHoveredDay(point.iso)}
                    onMouseLeave={() => setHoveredDay(null)}
                    onFocus={() => setHoveredDay(point.iso)}
                    onBlur={() => setHoveredDay(null)}
                    className="cursor-pointer outline-none"
                  >
                    <rect
                      x={x}
                      y={y}
                      width={barWidth}
                      height={height}
                      rx="6"
                      fill={isHovered ? "#0D3528" : "#176B45"}
                      className="transition-colors"
                    />
                    <text
                      x={x + barWidth / 2}
                      y={y - 6}
                      textAnchor="middle"
                      className="fill-forest-950 text-[10px] font-semibold"
                    >
                      {point.count}
                    </text>
                    <text
                      x={x + barWidth / 2}
                      y="156"
                      textAnchor="middle"
                      className="fill-graphite-500 text-[10px]"
                    >
                      {point.label}
                    </text>
                  </g>
                );
              })}
            </svg>
          </div>
        )}
      </article>

      {/* Chart 2: Real Taxonomic Distribution */}
      <article className="folha-card p-5 lg:col-span-5">
        <div>
          <h2 className="flex items-center gap-2 text-sm font-semibold text-forest-950">
            <Sprout className="h-4 w-4 text-forest-800" aria-hidden="true" />
            Distribuição taxonômica identificada
          </h2>
          <p className="mt-0.5 text-xs text-graphite-500">
            Proporção das espécies mais frequentes nas análises recentes
          </p>
        </div>

        {isLoading ? (
          <div className="mt-5 h-44 animate-pulse rounded-xl bg-graphite-100" />
        ) : speciesDistribution.rows.length === 0 ? (
          <div className="mt-4 flex h-44 flex-col items-center justify-center rounded-xl border border-dashed border-graphite-200 bg-canvas px-4 text-center">
            <Sprout className="h-6 w-6 text-leaf-500" aria-hidden="true" />
            <p className="mt-2 text-xs font-semibold text-forest-950">
              Nenhuma espécie distribuída ainda
            </p>
            <p className="mt-1 max-w-xs text-[11px] text-graphite-500">
              Assim que suas análises tiverem espécies sugeridas, a distribuição real aparecerá
              aqui.
            </p>
          </div>
        ) : (
          <div className="mt-5 space-y-3.5">
            {speciesDistribution.rows.map((row) => {
              const pct = Math.round(
                (row.count / Math.max(1, speciesDistribution.totalIdentified)) * 100
              );
              return (
                <div key={row.scientific} className="space-y-1">
                  <div className="flex items-baseline justify-between gap-2 text-xs">
                    <div className="min-w-0 truncate">
                      <span className="font-semibold text-forest-950">
                        {row.common || row.scientific}
                      </span>{" "}
                      <span className="italic text-graphite-500">{row.scientific}</span>
                    </div>
                    <span className="shrink-0 font-semibold text-forest-800">
                      {row.count} ({pct}%)
                    </span>
                  </div>
                  <div
                    className="h-2 w-full overflow-hidden rounded-full bg-leaf-100"
                    role="progressbar"
                    aria-valuenow={pct}
                    aria-valuemin={0}
                    aria-valuemax={100}
                    aria-label={`${row.scientific}: ${pct}%`}
                  >
                    <div
                      className="h-full rounded-full bg-forest-800 transition-all"
                      style={{ width: `${Math.max(8, pct)}%` }}
                    />
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </article>
    </section>
  );
}
