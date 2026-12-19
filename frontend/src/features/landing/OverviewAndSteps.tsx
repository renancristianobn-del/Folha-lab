import { Camera, UploadCloud, FileSearch, Sprout, Eye, BookOpen } from "lucide-react";

const PILLARS = [
  {
    icon: Sprout,
    title: "Identificação botânica",
    description:
      "Integração modular com Pl@ntNet e enriquecimento taxonômico via GBIF para apresentar nome científico, família, gênero e candidatas alternativas.",
  },
  {
    icon: Eye,
    title: "Análise visual",
    description:
      "Triagem estruturada de sinais aparentes nas folhas — como amarelamento, manchas e ressecamento — distinguindo observação visual de hipótese.",
  },
  {
    icon: BookOpen,
    title: "Recomendações contextualizadas",
    description:
      "Orientações práticas de inspeção e cultivo que respeitam os limites da fotografia e indicam quando medições físicas são necessárias.",
  },
];

const STEPS = [
  {
    step: "01",
    icon: Camera,
    title: "Fotografe sua planta",
    description:
      "Capture folhas em foco sob luz natural difusa. Quando possível, inclua a planta inteira ou o substrato para contexto adicional.",
  },
  {
    step: "02",
    icon: UploadCloud,
    title: "Envie a imagem para análise",
    description:
      "O FolhaLab valida a integridade da foto, remove metadados EXIF sensíveis (como geolocalização) e executa o pipeline botânico.",
  },
  {
    step: "03",
    icon: FileSearch,
    title: "Consulte a identificação e os resultados",
    description:
      "Veja a espécie provável com pontuação de confiança, observações visuais, hipóteses e limitações científicas da avaliação.",
  },
];

export function OverviewAndSteps() {
  return (
    <>
      <section id="sobre" className="mx-auto max-w-6xl px-6 py-14 lg:py-16">
        <div className="max-w-2xl space-y-3">
          <p className="text-xs font-semibold uppercase tracking-[0.18em] text-leaf-600">
            Sobre o FolhaLab
          </p>
          <h2 className="text-3xl font-semibold tracking-tight text-forest-950 sm:text-4xl">
            Ciência botânica ao alcance de todos.
          </h2>
          <p className="text-base leading-relaxed text-graphite-700">
            O FolhaLab nasceu como um projeto open source para unir engenharia de software rigorosa,
            bases taxonômicas abertas e visão computacional em uma ferramenta gratuita, auditável e
            acessível para quem cultiva plantas em casa ou estuda botânica.
          </p>
        </div>

        <div className="mt-12 grid gap-6 md:grid-cols-3">
          {PILLARS.map((pillar) => {
            const Icon = pillar.icon;
            return (
              <article
                key={pillar.title}
                className="rounded-2xl border border-graphite-200 bg-white p-6 transition hover:border-leaf-500/60"
              >
                <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-leaf-100 text-forest-800">
                  <Icon className="h-5 w-5" aria-hidden="true" />
                </div>
                <h3 className="mt-5 text-lg font-semibold text-forest-950">{pillar.title}</h3>
                <p className="mt-2 text-sm leading-relaxed text-graphite-700">
                  {pillar.description}
                </p>
              </article>
            );
          })}
        </div>
      </section>

      <section id="como-funciona" className="border-y border-graphite-200/80 bg-white">
        <div className="mx-auto max-w-6xl px-6 py-14 lg:py-16">
          <div className="max-w-2xl space-y-3">
            <p className="text-xs font-semibold uppercase tracking-[0.18em] text-leaf-600">
              Como funciona
            </p>
            <h2 className="text-3xl font-semibold tracking-tight text-forest-950">
              Da fotografia ao relatório botânico em três etapas.
            </h2>
          </div>

          <div className="mt-12 grid gap-6 md:grid-cols-3">
            {STEPS.map((item) => {
              const Icon = item.icon;
              return (
                <div
                  key={item.step}
                  className="relative flex flex-col rounded-2xl border border-graphite-200 bg-graphite-50/70 p-6"
                >
                  <div className="flex items-center justify-between">
                    <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-forest-800 text-white">
                      <Icon className="h-5 w-5" aria-hidden="true" />
                    </span>
                    <span className="text-xs font-semibold tracking-widest text-graphite-500">
                      ETAPA {item.step}
                    </span>
                  </div>
                  <h3 className="mt-5 text-base font-semibold text-forest-950">{item.title}</h3>
                  <p className="mt-2 text-sm leading-relaxed text-graphite-700">
                    {item.description}
                  </p>
                </div>
              );
            })}
          </div>
        </div>
      </section>
    </>
  );
}
