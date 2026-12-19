import {
  ScanSearch,
  Leaf,
  Sun,
  History,
  Database,
  ClipboardCheck,
  AlertCircle,
  CheckCircle2,
} from "lucide-react";

const FEATURES = [
  {
    icon: ScanSearch,
    title: "Identificação de espécies",
    status: "Disponível",
    description:
      "Envio de duas fotografias (detalhamento + visão geral) ao Pl@ntNet com validação taxonômica GBIF, sinônimos e reconciliação com hipótese opcional.",
  },
  {
    icon: Leaf,
    title: "Análise visual multimodal",
    status: "Disponível",
    description:
      "Avaliação em 4 etapas (morfologia, sintomas observados, hipóteses fitossanitárias e deficiências nutricionais específicas) com Gemini e fallback Grok.",
  },
  {
    icon: Sun,
    title: "Avaliação visual do ambiente",
    status: "Disponível",
    description:
      "Registro da iluminação aparente e orientações sobre drenagem e substrato, indicando quando medições físicas são indispensáveis.",
  },
  {
    icon: History,
    title: "Histórico de análises",
    status: "Disponível",
    description:
      "Acompanhamento cronológico das suas fotografias e resultados salvos com isolamento estrito por conta no PostgreSQL.",
  },
  {
    icon: Database,
    title: "Referências científicas",
    status: "Disponível",
    description:
      "Consulta condicionada à espécie em GBIF, PubMed, EPPO e catálogo institucional (Embrapa/Kew POWO) sem citações inventadas.",
  },
  {
    icon: ClipboardCheck,
    title: "Recomendações de cultivo",
    status: "Disponível",
    description:
      "Passos práticos e seguros de inspeção física e confirmação laboratorial respeitando os limites reais da fotografia.",
  },
];

export function FeaturesAndDemo() {
  return (
    <>
      <section id="funcionalidades" className="mx-auto max-w-6xl px-6 py-14 lg:py-16">
        <div className="max-w-2xl space-y-3">
          <p className="text-xs font-semibold uppercase tracking-[0.18em] text-leaf-600">
            Funcionalidades
          </p>
          <h2 className="text-3xl font-semibold tracking-tight text-forest-950">
            Ferramentas projetadas com transparência técnica.
          </h2>
          <p className="text-sm leading-relaxed text-graphite-600 sm:text-base">
            Cada módulo evolui de forma incremental. Indicamos claramente o que já opera em
            produção e o que está em expansão.
          </p>
        </div>

        <div className="mt-12 grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
          {FEATURES.map((feature) => {
            const Icon = feature.icon;
            const isLive = feature.status === "Disponível";
            return (
              <article
                key={feature.title}
                className="flex flex-col justify-between rounded-2xl border border-graphite-200 bg-white p-6"
              >
                <div>
                  <div className="flex items-center justify-between gap-2">
                    <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-leaf-100 text-forest-800">
                      <Icon className="h-5 w-5" aria-hidden="true" />
                    </span>
                    <span
                      className={`rounded-full px-2.5 py-0.5 text-[11px] font-medium ${
                        isLive
                          ? "bg-leaf-100 text-forest-800"
                          : "bg-graphite-50 text-graphite-600 border border-graphite-200"
                      }`}
                    >
                      {feature.status}
                    </span>
                  </div>
                  <h3 className="mt-4 text-base font-semibold text-forest-950">{feature.title}</h3>
                  <p className="mt-2 text-sm leading-relaxed text-graphite-700">
                    {feature.description}
                  </p>
                </div>
              </article>
            );
          })}
        </div>
      </section>

      <section className="border-y border-graphite-200/80 bg-[#f2f6f3]">
        <div className="mx-auto max-w-6xl px-6 py-14 lg:py-16">
          <div className="flex flex-col justify-between gap-4 md:flex-row md:items-end">
            <div className="max-w-2xl space-y-2">
              <p className="text-xs font-semibold uppercase tracking-[0.18em] text-leaf-600">
                Prévia da interface
              </p>
              <h2 className="text-3xl font-semibold tracking-tight text-forest-950">
                Relatórios claros, estruturados e sem jargões obscuros.
              </h2>
            </div>
            <span className="inline-flex w-fit items-center gap-1.5 rounded-full border border-forest-800/20 bg-white px-3.5 py-1.5 text-xs font-medium text-forest-900">
              <AlertCircle className="h-3.5 w-3.5 text-leaf-600" aria-hidden="true" />
              Exemplo demonstrativo · dados ilustrativos
            </span>
          </div>

          <div className="mt-10 overflow-hidden rounded-3xl border border-graphite-200 bg-white shadow-sm">
            <div className="flex items-center justify-between border-b border-graphite-200 bg-graphite-50 px-6 py-3.5 text-xs text-graphite-500">
              <span className="font-medium text-forest-900">
                FolhaLab Workspace · Exemplo de Resultado Botânico
              </span>
              <span>Ilustração estática (não salva no banco)</span>
            </div>

            <div className="grid gap-6 p-6 lg:grid-cols-12">
              <div className="space-y-4 lg:col-span-5">
                <div className="rounded-2xl border border-graphite-200 bg-graphite-50/60 p-5">
                  <p className="text-xs font-medium uppercase tracking-wider text-graphite-500">
                    Espécie provável (exemplo)
                  </p>
                  <p className="mt-1 text-xl font-semibold text-forest-950">Costela-de-adão</p>
                  <p className="text-sm italic text-graphite-700">Monstera deliciosa</p>
                  <div className="mt-4 flex flex-wrap gap-2 text-xs">
                    <span className="rounded-full bg-leaf-100 px-3 py-1 font-medium text-forest-800">
                      Família: Araceae
                    </span>
                    <span className="rounded-full border border-graphite-200 bg-white px-3 py-1 font-medium text-graphite-700">
                      Confiança estimada: 84%
                    </span>
                  </div>
                </div>

                <div className="rounded-2xl border border-graphite-200 p-4 text-xs text-graphite-700">
                  <p className="font-semibold text-forest-950">Alternativas candidatas (exemplo)</p>
                  <ul className="mt-2 space-y-1.5">
                    <li className="flex items-center justify-between">
                      <span className="italic">Monstera adansonii</span>
                      <span className="font-medium text-graphite-500">9%</span>
                    </li>
                    <li className="flex items-center justify-between">
                      <span className="italic">Philodendron bipinnatifidum</span>
                      <span className="font-medium text-graphite-500">4%</span>
                    </li>
                  </ul>
                </div>
              </div>

              <div className="grid gap-4 sm:grid-cols-2 lg:col-span-7">
                <div className="rounded-2xl border border-graphite-200 p-4">
                  <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-forest-800">
                    <CheckCircle2 className="h-4 w-4 text-leaf-600" aria-hidden="true" />
                    1. Observação visual
                  </div>
                  <p className="mt-2 text-sm leading-relaxed text-graphite-700">
                    Folhagem com verde predominante e pequena borda amarronzada em uma folha
                    inferior visível na foto.
                  </p>
                </div>

                <div className="rounded-2xl border border-graphite-200 p-4">
                  <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-forest-800">
                    <AlertCircle className="h-4 w-4 text-leaf-600" aria-hidden="true" />
                    2. Hipótese não confirmada
                  </div>
                  <p className="mt-2 text-sm leading-relaxed text-graphite-700">
                    Bordas secas podem estar associadas à baixa umidade do ar, exposição solar
                    direta ou variação na frequência de rega.
                  </p>
                </div>

                <div className="rounded-2xl border border-graphite-200 p-4">
                  <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-forest-800">
                    <ClipboardCheck className="h-4 w-4 text-leaf-600" aria-hidden="true" />
                    3. Recomendação prática
                  </div>
                  <p className="mt-2 text-sm leading-relaxed text-graphite-700">
                    Verifique a umidade do substrato ao toque antes de regar e confirme se o vaso
                    possui drenagem desobstruída.
                  </p>
                </div>

                <div className="rounded-2xl border border-forest-800/15 bg-leaf-100/40 p-4">
                  <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-forest-900">
                    <ShieldCheckIcon />
                    4. Limitações da fotografia
                  </div>
                  <p className="mt-2 text-sm leading-relaxed text-graphite-700">
                    A imagem não mede pH, umidade exata ou nutrientes do solo. Confirme condições do
                    substrato com inspeção física.
                  </p>
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>
    </>
  );
}

function ShieldCheckIcon() {
  return <AlertCircle className="h-4 w-4 text-forest-800" aria-hidden="true" />;
}
