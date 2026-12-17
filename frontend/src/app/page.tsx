import { BrandMark } from "@/components/BrandMark";

const FOUNDATION_PILLARS = [
  {
    title: "Identificação Botânica Científica",
    description:
      "Arquitetura preparada para integrar Pl@ntNet e enriquecimento taxonômico via GBIF, sem inventar nomes científicos.",
    phase: "Planejado",
  },
  {
    title: "Diagnóstico Visual Transparente",
    description:
      "Separação explícita entre observações visuais, hipóteses e recomendações práticas de cultivo, com Gemini e fallback Grok.",
    phase: "Planejado",
  },
  {
    title: "Avaliação de Solo e Ambiente",
    description:
      "Análise visual de textura aparente, iluminação e drenagem, indicando quando medições físicas são necessárias.",
    phase: "Planejado",
  },
  {
    title: "PostgreSQL & SQL Transparente",
    description:
      "Fundação pronta para PostgreSQL local (Docker) e Neon remoto, com Alembic, SQLAlchemy 2.0 e guia prático de SQL.",
    phase: "Fase 1 ativa",
  },
];

export default function HomePage() {
  return (
    <div className="flex min-h-screen flex-col">
      <header className="border-b border-graphite-200 bg-white/90 backdrop-blur">
        <div className="mx-auto flex max-w-6xl items-center justify-between px-6 py-4">
          <div className="flex items-center gap-3">
            <BrandMark className="h-9 w-9" />
            <div>
              <span className="block text-base font-semibold tracking-tight text-forest-900">
                FolhaLab
              </span>
              <span className="block text-xs text-graphite-500">
                Inteligência Botânica Open Source
              </span>
            </div>
          </div>

          <span className="inline-flex items-center gap-2 rounded-full border border-leaf-500/30 bg-leaf-100 px-3 py-1 text-xs font-medium text-forest-800">
            <span className="h-2 w-2 rounded-full bg-leaf-600" />
            Fase 1 · Fundação
          </span>
        </div>
      </header>

      <main className="mx-auto flex w-full max-w-6xl flex-1 flex-col gap-16 px-6 py-16">
        <section className="max-w-3xl space-y-6">
          <p className="text-xs font-semibold uppercase tracking-[0.18em] text-leaf-600">
            Plataforma Open Source de Inteligência Botânica
          </p>
          <h1 className="text-4xl font-semibold tracking-tight text-forest-950 sm:text-5xl">
            Entenda sua planta. Cuide melhor.
          </h1>
          <p className="text-lg leading-relaxed text-graphite-700">
            O FolhaLab combina visão computacional, inteligência artificial multimodal e bases
            científicas abertas para auxiliar na identificação de espécies vegetais e na análise
            visual de saúde e cultivo — com arquitetura limpa e banco relacional PostgreSQL.
          </p>

          <div className="rounded-xl border border-graphite-200 bg-white p-4 text-sm text-graphite-700">
            <strong className="font-semibold text-forest-900">Princípio científico: </strong>
            análises visuais geram hipóteses baseadas em fotografias e nunca substituem medições
            físicas ou laboratoriais confirmadas (como pH, composição ou umidade exata do solo).
          </div>
        </section>

        <section aria-labelledby="pillars-heading" className="space-y-6">
          <div className="flex flex-col gap-1">
            <h2 id="pillars-heading" className="text-xl font-semibold text-forest-950">
              Pilares da Arquitetura
            </h2>
            <p className="text-sm text-graphite-500">
              Construção incremental por fases, priorizando qualidade de código, segurança e
              aprendizado real de PostgreSQL.
            </p>
          </div>

          <div className="grid gap-5 sm:grid-cols-2">
            {FOUNDATION_PILLARS.map((pillar) => (
              <article
                key={pillar.title}
                className="flex flex-col justify-between rounded-2xl border border-graphite-200 bg-white p-6 transition-colors hover:border-leaf-500/60"
              >
                <div className="space-y-2">
                  <div className="flex items-center justify-between gap-2">
                    <h3 className="text-base font-semibold text-forest-900">{pillar.title}</h3>
                    <span className="rounded-md bg-graphite-50 px-2.5 py-0.5 text-xs font-medium text-graphite-700">
                      {pillar.phase}
                    </span>
                  </div>
                  <p className="text-sm leading-relaxed text-graphite-700">{pillar.description}</p>
                </div>
              </article>
            ))}
          </div>
        </section>
      </main>

      <footer className="border-t border-graphite-200 bg-white">
        <div className="mx-auto flex max-w-6xl flex-col gap-2 px-6 py-6 text-xs text-graphite-500 sm:flex-row sm:items-center sm:justify-between">
          <span>FolhaLab · Open Source (Licença MIT)</span>
          <span>Stack: Next.js · FastAPI · PostgreSQL · SQLAlchemy 2.0 · Alembic</span>
        </div>
      </footer>
    </div>
  );
}
