import Link from "next/link";
import {
  ArrowUpRight,
  BookOpen,
  Camera,
  Database,
  History,
  Layers,
  Microscope,
  ScanSearch,
  ShieldCheck,
} from "lucide-react";

const PLATFORM_PILLARS = [
  {
    title: "Visão computacional",
    description:
      "Validação de integridade, remoção automática de metadados EXIF e triagem objetiva de foco e enquadramento.",
  },
  {
    title: "Identificação taxonômica",
    description:
      "Correspondência multi-imagem via Pl@ntNet e validação nomenclatural de nomes aceitos e sinônimos no GBIF.",
  },
  {
    title: "IA multimodal estruturada",
    description:
      "Análise guiada em 4 etapas (morfologia, alterações, fitossanidade e contexto nutricional) com schema validado.",
  },
  {
    title: "Bases científicas",
    description:
      "Consulta condicionada à espécie identificada para oferecer contexto técnico e referências verificáveis.",
  },
];

const FEATURE_CARDS = [
  {
    title: "Identificação de espécies",
    icon: ScanSearch,
    image: "/images/hero-canopy.jpg",
    imageAlt: "Vegetação verde para ilustração de identificação taxonômica de espécies",
    points: [
      "Identificação assistida por fotografias complementares",
      "Comparação transparente de candidatos taxonômicos",
      "Consulta e validação nomenclatural via GBIF",
    ],
  },
  {
    title: "Análise morfológica",
    icon: Microscope,
    image: "/images/feature-morphology.jpg",
    imageAlt: "Folha em detalhe evidenciando nervuras, margens e textura superficial",
    points: [
      "Observação de folhas, nervuras, margens e filotaxia",
      "Avaliação de consistência entre detalhe e visão geral",
      "Organização clara das evidências morfológicas",
    ],
  },
  {
    title: "Investigação fitossanitária",
    icon: ShieldCheck,
    image: "/images/hero-botanical.jpg",
    imageAlt: "Foliagem analisada para triagem visual de sinais fitossanitários",
    points: [
      "Sinais visuais compatíveis com alterações foliares",
      "Hipóteses acompanhadas de evidências favoráveis e contrárias",
      "Orientações claras sobre métodos de confirmação",
    ],
  },
  {
    title: "Conhecimento científico",
    icon: BookOpen,
    image: "/images/feature-cultivation.jpg",
    imageAlt: "Ambiente botânico representando acervo de conhecimento científico",
    points: [
      "Referências botânicas e links para fontes verificáveis",
      "Hierarquia taxonômica (família, gênero e espécie)",
      "Blog educativo integrado sobre botânica e cultivo",
    ],
  },
  {
    title: "Histórico de análises",
    icon: History,
    image: null,
    imageAlt: "",
    points: [
      "Acompanhamento cronológico das análises realizadas",
      "Catálogo automático das espécies já analisadas na conta",
      "Consulta rápida aos relatórios completos anteriores",
    ],
  },
  {
    title: "Análise multimodal (2 fotos)",
    icon: Layers,
    image: null,
    imageAlt: "",
    points: [
      "Fotografia A detalhada para sintomas e textura foliar",
      "Fotografia B geral para porte, arquitetura e substrato",
      "Hipótese opcional do usuário tratada sem viés",
    ],
  },
];

const WORKFLOW_STEPS = [
  {
    number: "01",
    title: "Fotografe sua planta",
    description:
      "Busque luz natural difusa e foco nítido para destacar nervuras, margens e possíveis alterações.",
    icon: Camera,
  },
  {
    number: "02",
    title: "Envie detalhe + planta inteira",
    description:
      "Faça upload da Fotografia A (detalhamento) e da Fotografia B (visão geral) no fluxo guiado.",
    icon: Layers,
  },
  {
    number: "03",
    title: "Processamento e bases taxonômicas",
    description:
      "O sistema valida os arquivos, remove EXIF e consulta Pl@ntNet, GBIF e referências científicas.",
    icon: Database,
  },
  {
    number: "04",
    title: "Explore candidatos e evidências",
    description:
      "Veja o candidato principal, alternativas, margem visual, divergências e limitações explícitas.",
    icon: Microscope,
  },
  {
    number: "05",
    title: "Consulte relatório e referências",
    description:
      "Acesse as 11 seções do relatório organizado e salve o histórico para acompanhar a evolução.",
    icon: BookOpen,
  },
];

export function OverviewAndSteps() {
  return (
    <>
      {/* 4.2 Presentation Section */}
      <section
        id="apresentacao"
        className="mx-auto max-w-7xl px-4 py-20 sm:px-6 lg:px-8 lg:py-24"
      >
        <div className="grid items-end gap-8 lg:grid-cols-12">
          <div className="lg:col-span-7">
            <span className="inline-flex rounded-full bg-leaf-100 px-3 py-1 text-xs font-semibold uppercase tracking-wider text-forest-800">
              Sobre o FolhaLab
            </span>
            <h2 className="mt-4 font-display text-3xl font-semibold leading-tight tracking-tight text-forest-950 sm:text-5xl">
              A tecnologia aproximando pessoas do conhecimento botânico.
            </h2>
          </div>
          <div className="lg:col-span-5">
            <p className="text-base leading-relaxed text-graphite-600">
              Se você pesquisa fitossanidade em campo ou quer compreender melhor a saúde de uma
              planta em casa, o FolhaLab reúne visão computacional, taxonomia aberta e análise
              visual estruturada em uma única plataforma gratuita e open source.
            </p>
            <Link
              href="/metodologia"
              className="mt-4 inline-flex items-center gap-1.5 text-sm font-semibold text-forest-800 hover:text-forest-950"
            >
              Entender nossa metodologia
              <ArrowUpRight className="h-4 w-4" aria-hidden="true" />
            </Link>
          </div>
        </div>

        <div className="mt-10 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {PLATFORM_PILLARS.map((pillar, idx) => (
            <article key={pillar.title} className="folha-card p-6">
              <span className="inline-flex h-8 w-8 items-center justify-center rounded-full bg-leaf-100 font-display text-xs font-semibold text-forest-800">
                0{idx + 1}
              </span>
              <h3 className="mt-4 font-display text-lg font-semibold text-forest-950">
                {pillar.title}
              </h3>
              <p className="mt-2 text-sm leading-relaxed text-graphite-600">{pillar.description}</p>
            </article>
          ))}
        </div>
      </section>

      {/* 4.3 Features Section */}
      <section
        id="funcionalidades"
        className="border-y border-graphite-200/80 bg-white py-20 lg:py-24"
      >
        <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
          <div className="flex flex-col justify-between gap-4 md:flex-row md:items-end">
            <div className="max-w-2xl">
              <span className="inline-flex rounded-full bg-leaf-100 px-3 py-1 text-xs font-semibold uppercase tracking-wider text-forest-800">
                Funcionalidades
              </span>
              <h2 className="mt-4 font-display text-3xl font-semibold tracking-tight text-forest-950 sm:text-4xl">
                Ferramentas reais para observar, identificar e documentar suas plantas.
              </h2>
            </div>
            <Link href="/cadastro" className="folha-btn-secondary w-fit">
              Criar conta gratuita
              <ArrowUpRight className="h-4 w-4" aria-hidden="true" />
            </Link>
          </div>

          <div className="mt-10 grid gap-6 md:grid-cols-2 lg:grid-cols-3">
            {FEATURE_CARDS.map((card) => {
              const Icon = card.icon;
              return (
                <article
                  key={card.title}
                  className="flex flex-col overflow-hidden rounded-2xl border border-graphite-200 bg-canvas transition hover:border-forest-800/35"
                >
                  {card.image && (
                    <div className="relative aspect-[16/9] w-full overflow-hidden bg-graphite-100">
                      {/* eslint-disable-next-line @next/next/no-img-element */}
                      <img
                        src={card.image}
                        alt={card.imageAlt}
                        loading="lazy"
                        className="h-full w-full object-cover"
                      />
                    </div>
                  )}
                  <div className="flex flex-1 flex-col p-6">
                    <div className="flex items-center gap-3">
                      <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-leaf-100 text-forest-800">
                        <Icon className="h-5 w-5" aria-hidden="true" />
                      </span>
                      <h3 className="font-display text-lg font-semibold text-forest-950">
                        {card.title}
                      </h3>
                    </div>
                    <ul className="mt-4 space-y-2 text-sm text-graphite-600">
                      {card.points.map((pt) => (
                        <li key={pt} className="flex items-start gap-2">
                          <span className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-forest-800" />
                          <span>{pt}</span>
                        </li>
                      ))}
                    </ul>
                  </div>
                </article>
              );
            })}
          </div>
        </div>
      </section>

      {/* 4.4 How It Works (5 visual steps) */}
      <section
        id="como-funciona"
        className="mx-auto max-w-7xl px-4 py-20 sm:px-6 lg:px-8 lg:py-24"
      >
        <div className="max-w-2xl">
          <span className="inline-flex rounded-full bg-leaf-100 px-3 py-1 text-xs font-semibold uppercase tracking-wider text-forest-800">
            Como funciona
          </span>
          <h2 className="mt-4 font-display text-3xl font-semibold tracking-tight text-forest-950 sm:text-4xl">
            Do registro fotográfico ao relatório científico em cinco etapas.
          </h2>
        </div>

        <ol className="mt-10 grid gap-4 md:grid-cols-2 lg:grid-cols-5">
          {WORKFLOW_STEPS.map((step) => {
            const Icon = step.icon;
            return (
              <li
                key={step.number}
                className="folha-card flex flex-col justify-between p-5"
              >
                <div>
                  <div className="flex items-center justify-between">
                    <span className="font-display text-2xl font-semibold text-leaf-500">
                      {step.number}
                    </span>
                    <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-leaf-100 text-forest-800">
                      <Icon className="h-4 w-4" aria-hidden="true" />
                    </span>
                  </div>
                  <h3 className="mt-4 text-base font-semibold text-forest-950">{step.title}</h3>
                  <p className="mt-2 text-xs leading-relaxed text-graphite-600">
                    {step.description}
                  </p>
                </div>
              </li>
            );
          })}
        </ol>
      </section>
    </>
  );
}
