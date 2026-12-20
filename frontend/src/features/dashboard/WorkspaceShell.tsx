"use client";

import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import {
  AlertCircle,
  AlertTriangle,
  ArrowUpRight,
  BookOpen,
  Clock,
  FileCheck2,
  History,
  LayoutDashboard,
  Loader2,
  LogOut,
  Menu,
  PlusCircle,
  Sprout,
  UserCog,
  X,
} from "lucide-react";
import { BrandMark } from "@/components/BrandMark";
import { getPublishedArticles } from "@/content/blog/repository";
import { AnalysisResultView } from "@/features/analyses/AnalysisResultView";
import { NewAnalysisPanel } from "@/features/analyses/NewAnalysisPanel";
import { BlogCard } from "@/features/blog/BlogCard";
import { DashboardCharts } from "@/features/dashboard/DashboardCharts";
import { AnalysisHistoryPanel } from "@/features/history/AnalysisHistoryPanel";
import { fetchActiveSessions } from "@/services/auth";
import {
  fetchAnalysisDetail,
  fetchDashboardStats,
  fetchUserAnalyses,
} from "@/services/analyses";
import type { SessionSummary, UserProfile } from "@/types/auth";
import type {
  DashboardStats,
  PlantAnalysisDetail,
  PlantAnalysisSummary,
} from "@/types/analysis";

export type WorkspaceTab =
  | "visao-geral"
  | "nova-analise"
  | "minhas-plantas"
  | "historico"
  | "conhecimento"
  | "perfil";

const SIDEBAR_ITEMS: Array<{ id: WorkspaceTab; label: string; shortLabel: string; icon: typeof LayoutDashboard }> = [
  { id: "visao-geral", label: "Visão geral", shortLabel: "Início", icon: LayoutDashboard },
  { id: "nova-analise", label: "Nova análise", shortLabel: "Analisar", icon: PlusCircle },
  { id: "historico", label: "Minhas análises", shortLabel: "Análises", icon: History },
  { id: "minhas-plantas", label: "Minhas plantas", shortLabel: "Plantas", icon: Sprout },
  { id: "conhecimento", label: "Conhecimento e Blog", shortLabel: "Blog", icon: BookOpen },
  { id: "perfil", label: "Perfil e configurações", shortLabel: "Perfil", icon: UserCog },
];

const PAGE_SIZE = 10;

interface WorkspaceShellProps {
  user: UserProfile;
  initialTab?: WorkspaceTab;
  onSignOut: () => Promise<void>;
}

export function WorkspaceShell({
  user,
  initialTab = "visao-geral",
  onSignOut,
}: WorkspaceShellProps) {
  const router = useRouter();
  const [activeTab, setActiveTab] = useState<WorkspaceTab>(initialTab);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [isLoggingOut, setIsLoggingOut] = useState(false);

  const [stats, setStats] = useState<DashboardStats>({
    total_analyses: 0,
    identified_species_count: 0,
    recent_analyses_7d: 0,
    conclusive_analyses_count: 0,
  });
  const [historyItems, setHistoryItems] = useState<PlantAnalysisSummary[]>([]);
  const [historyTotal, setHistoryTotal] = useState(0);
  const [historyPage, setHistoryPage] = useState(0);
  const [isLoadingData, setIsLoadingData] = useState(true);
  const [dataError, setDataError] = useState<string | null>(null);

  const [selectedDetail, setSelectedDetail] = useState<PlantAnalysisDetail | null>(null);
  const [isLoadingDetail, setIsLoadingDetail] = useState(false);

  const [sessions, setSessions] = useState<SessionSummary[]>([]);
  const [isLoadingSessions, setIsLoadingSessions] = useState(false);
  const [sessionsError, setSessionsError] = useState<string | null>(null);

  const knowledgeArticles = useMemo(() => getPublishedArticles().slice(0, 3), []);

  const loadWorkspaceData = useCallback(async (page: number) => {
    setIsLoadingData(true);
    setDataError(null);
    try {
      const [statsRes, listRes] = await Promise.all([
        fetchDashboardStats(),
        fetchUserAnalyses(PAGE_SIZE, page * PAGE_SIZE),
      ]);
      setStats(statsRes);
      setHistoryItems(listRes.items);
      setHistoryTotal(listRes.total);
    } catch {
      setDataError("Não foi possível carregar suas análises no momento.");
    } finally {
      setIsLoadingData(false);
    }
  }, []);

  useEffect(() => {
    void loadWorkspaceData(historyPage);
  }, [historyPage, loadWorkspaceData]);

  useEffect(() => {
    if (activeTab !== "perfil") return;
    let active = true;
    setIsLoadingSessions(true);
    setSessionsError(null);
    void fetchActiveSessions()
      .then((rows) => {
        if (active) setSessions(rows);
      })
      .catch(() => {
        if (active) {
          setSessions([]);
          setSessionsError("Não foi possível consultar as sessões ativas.");
        }
      })
      .finally(() => {
        if (active) setIsLoadingSessions(false);
      });
    return () => {
      active = false;
    };
  }, [activeTab]);

  async function handleSelectAnalysis(analysisId: string) {
    setIsLoadingDetail(true);
    setDataError(null);
    try {
      const detail = await fetchAnalysisDetail(analysisId);
      setSelectedDetail(detail);
    } catch {
      setDataError("Não foi possível carregar os detalhes desta análise.");
    } finally {
      setIsLoadingDetail(false);
    }
  }

  async function handleAnalysisCreated(detail: PlantAnalysisDetail) {
    setSelectedDetail(detail);
    setHistoryPage(0);
    await loadWorkspaceData(0);
  }

  async function handleLogout() {
    setIsLoggingOut(true);
    await onSignOut();
    router.replace("/login");
  }

  const uniqueSpecies = useMemo(() => {
    const map = new Map<
      string,
      { scientific_name: string; common_name: string | null; family: string | null; count: number }
    >();
    for (const item of historyItems) {
      if (!item.scientific_name) continue;
      const existing = map.get(item.scientific_name);
      if (existing) {
        existing.count += 1;
      } else {
        map.set(item.scientific_name, {
          scientific_name: item.scientific_name,
          common_name: item.common_name,
          family: item.family,
          count: 1,
        });
      }
    }
    return Array.from(map.values());
  }, [historyItems]);

  const needsReviewCount = Math.max(0, stats.total_analyses - stats.conclusive_analyses_count);

  const kpiCards = [
    {
      label: "Total de análises",
      value: stats.total_analyses,
      helper: "Registros vinculados à sua conta",
      icon: FileCheck2,
      iconBg: "bg-leaf-100 text-forest-800",
    },
    {
      label: "Espécies identificadas",
      value: stats.identified_species_count,
      helper: "Espécies distintas consolidadas",
      icon: Sprout,
      iconBg: "bg-emerald-50 text-emerald-800",
    },
    {
      label: "Análises recentes",
      value: stats.recent_analyses_7d,
      helper: "Realizadas nos últimos 7 dias",
      icon: Clock,
      iconBg: "bg-leaf-100/70 text-forest-900",
    },
    {
      label: "Para revisão ou confirmação",
      value: needsReviewCount,
      helper: `${stats.conclusive_analyses_count} identificações conclusivas`,
      icon: AlertTriangle,
      iconBg: "bg-amber-50 text-amber-800",
    },
  ];

  const firstName = user.name.split(" ")[0] || user.name;

  return (
    <div className="flex min-h-screen bg-canvas text-graphite-900">
      {/* AgriSmart-inspired Sticky Dark Forest Sidebar */}
      <aside className="hidden w-64 shrink-0 flex-col justify-between bg-forest-950 px-4 py-6 text-white lg:sticky lg:top-0 lg:flex lg:h-screen lg:overflow-y-auto">
        <div>
          <Link href="/" className="flex items-center gap-3 px-2">
            <BrandMark className="h-9 w-9 shrink-0" />
            <div>
              <span className="block font-display text-base font-semibold tracking-tight text-white">
                FolhaLab
              </span>
              <span className="block text-[11px] text-leaf-200/80">Workspace Botânico</span>
            </div>
          </Link>

          <nav aria-label="Menu lateral" className="mt-7 space-y-1">
            {SIDEBAR_ITEMS.map((item) => {
              const Icon = item.icon;
              const active = activeTab === item.id;
              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => setActiveTab(item.id)}
                  className={`flex w-full items-center gap-3 rounded-xl px-3.5 py-2.5 text-sm font-medium transition ${
                    active
                      ? "bg-forest-800 text-white shadow-sm ring-1 ring-leaf-500/40"
                      : "text-white/75 hover:bg-white/10 hover:text-white"
                  }`}
                >
                  <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
                  <span>{item.label}</span>
                </button>
              );
            })}
          </nav>
        </div>

        <div className="space-y-3 pt-6">
          <div className="rounded-2xl border border-white/10 bg-forest-900/90 p-3.5 text-xs text-white/80">
            <p className="font-semibold text-leaf-200">Rigor científico</p>
            <p className="mt-1 leading-relaxed">
              Análises fotográficas apoiam o cuidado, mas não substituem exames laboratoriais ou
              medições físicas de solo.
            </p>
            <Link
              href="/metodologia"
              className="mt-2 inline-flex items-center gap-1 text-[11px] font-semibold text-leaf-100 hover:text-white"
            >
              Ver metodologia
              <ArrowUpRight className="h-3 w-3" aria-hidden="true" />
            </Link>
          </div>

          <button
            type="button"
            onClick={() => void handleLogout()}
            disabled={isLoggingOut}
            className="flex w-full items-center justify-center gap-2 rounded-xl border border-white/15 px-3.5 py-2.5 text-sm font-medium text-white/90 transition hover:bg-white/10 disabled:opacity-50"
          >
            <LogOut className="h-4 w-4" aria-hidden="true" />
            {isLoggingOut ? "Saindo..." : "Encerrar sessão"}
          </button>
        </div>
      </aside>

      {/* Main Content Area */}
      <div className="flex min-w-0 flex-1 flex-col pb-20 lg:pb-8">
        <header className="sticky top-0 z-30 border-b border-graphite-200 bg-white/95 backdrop-blur">
          <div className="mx-auto flex w-full max-w-7xl items-center justify-between gap-4 px-4 py-3.5 sm:px-6 lg:px-8">
            <div className="flex items-center gap-3">
              <button
                type="button"
                aria-label="Abrir menu lateral"
                onClick={() => setMobileMenuOpen((prev) => !prev)}
                className="inline-flex rounded-xl border border-graphite-200 p-2 text-graphite-700 lg:hidden"
              >
                {mobileMenuOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
              </button>
              <div>
                <h1 className="font-display text-lg font-semibold tracking-tight text-forest-950 sm:text-xl">
                  Olá, {firstName}.
                </h1>
                <p className="text-xs text-graphite-500 sm:text-sm">
                  Acompanhe suas análises e descubra mais sobre suas plantas.
                </p>
              </div>
            </div>

            <div className="flex items-center gap-3">
              <Link
                href="/blog"
                className="hidden rounded-full border border-graphite-200 bg-canvas px-3.5 py-1.5 text-xs font-medium text-forest-950 transition hover:border-forest-800/40 md:inline-flex md:items-center md:gap-1.5"
              >
                <BookOpen className="h-3.5 w-3.5 text-forest-800" aria-hidden="true" />
                Blog científico
              </Link>
              <div className="hidden text-right sm:block">
                <p className="text-sm font-medium text-forest-950">{user.name}</p>
                <p className="text-xs text-graphite-500">{user.email}</p>
              </div>
              <button
                type="button"
                onClick={() => setActiveTab("nova-analise")}
                className="folha-btn-primary px-4 py-2 text-xs sm:text-sm"
              >
                <PlusCircle className="h-4 w-4" aria-hidden="true" />
                <span className="hidden sm:inline">Nova análise</span>
              </button>
            </div>
          </div>

          {mobileMenuOpen && (
            <div className="border-t border-graphite-200 bg-forest-950 px-4 py-3 text-white lg:hidden">
              <nav className="flex flex-col gap-1">
                {SIDEBAR_ITEMS.map((item) => {
                  const Icon = item.icon;
                  return (
                    <button
                      key={item.id}
                      type="button"
                      onClick={() => {
                        setActiveTab(item.id);
                        setMobileMenuOpen(false);
                      }}
                      className={`flex items-center gap-3 rounded-xl px-3 py-2 text-left text-sm ${
                        activeTab === item.id
                          ? "bg-forest-800 font-medium text-white"
                          : "text-white/80"
                      }`}
                    >
                      <Icon className="h-4 w-4" aria-hidden="true" />
                      {item.label}
                    </button>
                  );
                })}
                <button
                  type="button"
                  onClick={() => void handleLogout()}
                  className="mt-2 flex items-center gap-3 rounded-xl border border-white/15 px-3 py-2 text-left text-sm text-white/90"
                >
                  <LogOut className="h-4 w-4" aria-hidden="true" />
                  Sair
                </button>
              </nav>
            </div>
          )}
        </header>

        <main className="mx-auto w-full max-w-7xl flex-1 space-y-6 px-4 py-6 sm:px-6 lg:px-8">
          {dataError && (
            <div
              role="alert"
              className="flex items-center gap-2.5 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800"
            >
              <AlertCircle className="h-4 w-4 shrink-0" aria-hidden="true" />
              <span>{dataError}</span>
            </div>
          )}

          {activeTab === "visao-geral" && (
            <>
              <section
                aria-label="Indicadores da conta"
                className="grid gap-3.5 sm:grid-cols-2 xl:grid-cols-4"
              >
                {kpiCards.map((card) => {
                  const Icon = card.icon;
                  return (
                    <article key={card.label} className="folha-card px-5 py-4">
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-xs font-medium text-graphite-500">{card.label}</span>
                        <span
                          className={`flex h-9 w-9 items-center justify-center rounded-xl ${card.iconBg}`}
                        >
                          <Icon className="h-4 w-4" aria-hidden="true" />
                        </span>
                      </div>
                      <p className="mt-2 font-display text-2xl font-semibold tracking-tight text-forest-950 sm:text-3xl">
                        {isLoadingData ? "—" : card.value}
                      </p>
                      <p className="mt-0.5 text-[11px] text-graphite-500">{card.helper}</p>
                    </article>
                  );
                })}
              </section>

              {/* Real-Data Charts (or honest explanatory empty states) */}
              <DashboardCharts items={historyItems} isLoading={isLoadingData} />

              {/* Guided Dual-Photo Upload (8 cols) + Compact History (4 cols) */}
              <div className="grid items-start gap-6 xl:grid-cols-12">
                <div className="xl:col-span-8">
                  <NewAnalysisPanel onAnalysisCreated={handleAnalysisCreated} />
                </div>

                <div className="xl:col-span-4">
                  <AnalysisHistoryPanel
                    items={historyItems}
                    total={historyTotal}
                    page={historyPage}
                    pageSize={PAGE_SIZE}
                    isLoading={isLoadingData}
                    selectedId={selectedDetail?.id ?? null}
                    onSelect={(id) => void handleSelectAnalysis(id)}
                    onPageChange={setHistoryPage}
                    onStartNew={() => setActiveTab("nova-analise")}
                  />
                </div>
              </div>

              {isLoadingDetail && (
                <div className="folha-card flex items-center gap-2 p-6 text-sm text-graphite-600">
                  <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                  Carregando resultado científico completo da análise...
                </div>
              )}
              {selectedDetail && !isLoadingDetail && (
                <AnalysisResultView analysis={selectedDetail} />
              )}
            </>
          )}

          {activeTab === "nova-analise" && (
            <div className="space-y-6">
              <NewAnalysisPanel onAnalysisCreated={handleAnalysisCreated} />
              {selectedDetail && <AnalysisResultView analysis={selectedDetail} />}
            </div>
          )}

          {activeTab === "minhas-plantas" && (
            <section className="folha-card p-6">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <h2 className="font-display text-lg font-semibold text-forest-950">
                    Minhas plantas
                  </h2>
                  <p className="text-sm text-graphite-600">
                    Espécies consolidadas a partir das suas análises reais.
                  </p>
                </div>
                <span className="rounded-full border border-graphite-200 bg-canvas px-3 py-1 text-xs font-medium text-graphite-700">
                  {uniqueSpecies.length}{" "}
                  {uniqueSpecies.length === 1 ? "espécie catalogada" : "espécies catalogadas"}
                </span>
              </div>

              {uniqueSpecies.length === 0 ? (
                <div className="mt-6 rounded-2xl border border-dashed border-graphite-200 bg-canvas p-8 text-center">
                  <Sprout className="mx-auto h-8 w-8 text-leaf-600" aria-hidden="true" />
                  <p className="mt-3 text-sm font-semibold text-forest-950">
                    Nenhuma espécie identificada ainda
                  </p>
                  <p className="mt-1 text-xs text-graphite-500">
                    Quando uma análise de duas fotografias tiver identificação conclusiva, a espécie
                    aparecerá listada aqui automaticamente.
                  </p>
                  <button
                    type="button"
                    onClick={() => setActiveTab("nova-analise")}
                    className="folha-btn-primary mt-4 text-xs"
                  >
                    Fazer nova análise
                  </button>
                </div>
              ) : (
                <div className="mt-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
                  {uniqueSpecies.map((sp) => (
                    <article
                      key={sp.scientific_name}
                      className="rounded-2xl border border-graphite-200 bg-canvas p-4"
                    >
                      <p className="text-sm font-semibold text-forest-950">
                        {sp.common_name || sp.scientific_name}
                      </p>
                      <p className="text-xs italic text-graphite-600">{sp.scientific_name}</p>
                      <div className="mt-3 flex items-center justify-between text-xs text-graphite-500">
                        <span>{sp.family ? `Família ${sp.family}` : "Família não informada"}</span>
                        <span className="rounded-full bg-leaf-100 px-2.5 py-0.5 font-medium text-forest-800">
                          {sp.count} {sp.count === 1 ? "análise" : "análises"}
                        </span>
                      </div>
                    </article>
                  ))}
                </div>
              )}
            </section>
          )}

          {activeTab === "historico" && (
            <div className="space-y-6">
              <AnalysisHistoryPanel
                items={historyItems}
                total={historyTotal}
                page={historyPage}
                pageSize={PAGE_SIZE}
                isLoading={isLoadingData}
                selectedId={selectedDetail?.id ?? null}
                onSelect={(id) => void handleSelectAnalysis(id)}
                onPageChange={setHistoryPage}
                onStartNew={() => setActiveTab("nova-analise")}
              />
              {isLoadingDetail && (
                <div className="folha-card flex items-center gap-2 p-6 text-sm text-graphite-600">
                  <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                  Carregando relatório completo...
                </div>
              )}
              {selectedDetail && !isLoadingDetail && (
                <AnalysisResultView analysis={selectedDetail} />
              )}
            </div>
          )}

          {activeTab === "conhecimento" && (
            <section className="space-y-6">
              <div className="folha-card flex flex-col justify-between gap-4 p-6 sm:flex-row sm:items-center">
                <div>
                  <span className="inline-flex rounded-full bg-leaf-100 px-3 py-1 text-xs font-semibold text-forest-900">
                    Conhecimento Botânico & Blog
                  </span>
                  <h2 className="mt-2 font-display text-xl font-semibold text-forest-950">
                    Guias científicos para interpretar suas análises.
                  </h2>
                  <p className="mt-1 text-sm text-graphite-600">
                    Artigos fundamentados em morfologia foliar, taxonomia GBIF e fitossanidade.
                  </p>
                </div>
                <Link href="/blog" className="folha-btn-primary w-fit text-xs">
                  Abrir blog completo
                  <ArrowUpRight className="h-4 w-4" aria-hidden="true" />
                </Link>
              </div>

              <div className="grid gap-6 md:grid-cols-3">
                {knowledgeArticles.map((article) => (
                  <BlogCard key={article.slug} article={article} />
                ))}
              </div>
            </section>
          )}

          {activeTab === "perfil" && (
            <div className="grid items-start gap-6 lg:grid-cols-12">
              <section className="folha-card p-6 lg:col-span-5">
                <p className="text-xs font-semibold uppercase tracking-[0.16em] text-forest-800">
                  Perfil autenticado
                </p>
                <h2 className="mt-2 font-display text-xl font-semibold text-forest-950">
                  {user.name}
                </h2>
                <p className="mt-1 text-sm text-graphite-700">{user.email}</p>
                <p className="mt-1 text-xs text-graphite-500">
                  Conta criada em {new Date(user.created_at).toLocaleDateString("pt-BR")}
                </p>
              </section>

              <section className="folha-card p-6 lg:col-span-7">
                <h3 className="text-base font-semibold text-forest-950">Sessões ativas</h3>
                <p className="mt-1 text-xs text-graphite-500">
                  Autenticação própria com Argon2id, cookies HttpOnly, proteção CSRF e rotação de
                  refresh token no PostgreSQL.
                </p>

                {isLoadingSessions ? (
                  <p className="mt-4 text-sm text-graphite-500">Carregando sessões ativas...</p>
                ) : sessionsError ? (
                  <p className="mt-4 text-sm text-red-700">{sessionsError}</p>
                ) : sessions.length === 0 ? (
                  <p className="mt-4 text-sm text-graphite-500">
                    Nenhuma sessão adicional listada neste momento.
                  </p>
                ) : (
                  <ul className="mt-4 divide-y divide-graphite-200">
                    {sessions.map((item) => (
                      <li
                        key={item.id}
                        className="flex flex-col gap-1 py-3 text-sm sm:flex-row sm:items-center sm:justify-between"
                      >
                        <div>
                          <span className="font-medium text-graphite-900">
                            {item.is_current ? "Sessão atual" : "Outra sessão ativa"}
                          </span>
                          <p className="text-xs text-graphite-500">
                            IP: {item.ip_address ?? "não informado"} · Expira em{" "}
                            {new Date(item.expires_at).toLocaleDateString("pt-BR")}
                          </p>
                        </div>
                        {item.is_current && (
                          <span className="inline-flex w-fit rounded-full bg-leaf-100 px-2.5 py-0.5 text-xs font-medium text-forest-800">
                            Ativa agora
                          </span>
                        )}
                      </li>
                    ))}
                  </ul>
                )}
              </section>
            </div>
          )}
        </main>
      </div>

      {/* Responsive Mobile Bottom Navigation Bar */}
      <nav
        aria-label="Navegação inferior mobile"
        className="fixed inset-x-0 bottom-0 z-30 grid grid-cols-6 border-t border-graphite-200 bg-white py-2 lg:hidden"
      >
        {SIDEBAR_ITEMS.map((item) => {
          const Icon = item.icon;
          const active = activeTab === item.id;
          return (
            <button
              key={item.id}
              type="button"
              onClick={() => setActiveTab(item.id)}
              className={`flex flex-col items-center justify-center gap-1 px-1 text-[10px] font-medium ${
                active ? "text-forest-800" : "text-graphite-500"
              }`}
            >
              <Icon className="h-4 w-4" aria-hidden="true" />
              <span className="truncate">{item.shortLabel}</span>
            </button>
          );
        })}
      </nav>
    </div>
  );
}
