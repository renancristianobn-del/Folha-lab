"use client";

import { useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  ChevronDown,
  Database,
  Eye,
  FileSearch,
  FlaskConical,
  Leaf,
} from "lucide-react";

const DIFFERENTIALS = [
  {
    id: "reconciliation",
    title: "Integração de fontes taxonômicas (Pl@ntNet + GBIF)",
    summary:
      "Cruza candidatos visuais multi-imagem com nomenclatura aceita, sinônimos e hierarquia taxonômica no GBIF — sem confundir validação nomenclatural com confirmação visual.",
  },
  {
    id: "evidence",
    title: "Separação rigorosa entre evidências e hipóteses",
    summary:
      "Cada relatório distingue objetivamente o que está visível na folha das hipóteses fitossanitárias e nutricionais, sempre acompanhadas de evidências contrárias e método de confirmação.",
  },
  {
    id: "uncertainty",
    title: "Indicação explícita de incertezas e divergências",
    summary:
      "Scores visuais brutos nunca são vendidos como probabilidade calibrada. Se a imagem estiver desfocada ou divergir do nome informado pelo usuário, a plataforma alerta com transparência.",
  },
  {
    id: "reports",
    title: "Relatórios organizados em 11 seções com referências",
    summary:
      "Do perfil morfológico às referências botânicas recuperadas, cada análise fica salva no histórico autenticado com isolamento total por usuário.",
  },
];

export function FeaturesAndDemo() {
  const [openDiff, setOpenDiff] = useState<string>("reconciliation");

  return (
    <>
      {/* 4.5 Differentials Section (Agrone-inspired interactive "Why FolhaLab?" panel) */}
      <section className="mx-auto max-w-7xl px-4 pb-20 sm:px-6 lg:px-8">
        <div className="rounded-[2rem] border border-graphite-200 bg-white p-6 shadow-sm sm:p-10 lg:p-12">
          <div className="grid items-center gap-10 lg:grid-cols-12">
            <div className="lg:col-span-6">
              <span className="inline-flex rounded-full bg-leaf-100 px-3 py-1 text-xs font-semibold uppercase tracking-wider text-forest-800">
                Diferenciais
              </span>
              <h2 className="mt-4 font-display text-3xl font-semibold tracking-tight text-forest-950 sm:text-4xl">
                Muito além de descobrir o nome de uma planta.
              </h2>
              <p className="mt-3 text-sm leading-relaxed text-graphite-600 sm:text-base">
                Tecnologia honesta sobre seus próprios limites: cada camada foi construída para
                fornecer transparência metodológica em vez de respostas genéricas.
              </p>

              <div className="mt-6 divide-y divide-graphite-200 rounded-2xl border border-graphite-200 bg-canvas">
                {DIFFERENTIALS.map((item) => {
                  const isOpen = openDiff === item.id;
                  return (
                    <div key={item.id} className="p-4">
                      <button
                        type="button"
                        aria-expanded={isOpen}
                        onClick={() => setOpenDiff(item.id)}
                        className="flex w-full items-center justify-between gap-3 text-left"
                      >
                        <span className="text-sm font-semibold text-forest-950">{item.title}</span>
                        <ChevronDown
                          className={`h-4 w-4 shrink-0 text-forest-800 transition-transform ${
                            isOpen ? "rotate-180" : ""
                          }`}
                          aria-hidden="true"
                        />
                      </button>
                      {isOpen && (
                        <p className="mt-2.5 text-sm leading-relaxed text-graphite-600">
                          {item.summary}
                        </p>
                      )}
                    </div>
                  );
                })}
              </div>
            </div>

            <div className="lg:col-span-6">
              <div className="relative overflow-hidden rounded-3xl border border-graphite-200 bg-forest-950">
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img
                  src="/images/feature-cultivation.jpg"
                  alt="Estufa botânica iluminada representando análise estruturada de cultivo"
                  loading="lazy"
                  className="aspect-[4/3] w-full object-cover"
                />
                <div className="absolute inset-x-4 bottom-4 rounded-2xl border border-white/20 bg-white/95 p-4 backdrop-blur-md">
                  <div className="flex items-center gap-2 text-xs font-semibold text-forest-800">
                    <FlaskConical className="h-4 w-4" aria-hidden="true" />
                    Compromisso com transparência científica
                  </div>
                  <p className="mt-1 text-xs leading-relaxed text-graphite-700">
                    Fotografias não medem pH, umidade interna do substrato nem composição química do
                    solo. Sempre que medições físicas ou exames laboratoriais forem necessários, o
                    relatório informa explicitamente.
                  </p>
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* 4.6 Software Preview / Demonstration Section */}
      <section className="border-y border-graphite-200/80 bg-white py-20 lg:py-24">
        <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
          <div className="mx-auto max-w-2xl text-center">
            <span className="inline-flex rounded-full border border-graphite-200 bg-canvas px-3.5 py-1 text-xs font-semibold text-forest-900">
              Exemplo demonstrativo · dados ilustrativos
            </span>
            <h2 className="mt-4 font-display text-3xl font-semibold tracking-tight text-forest-950 sm:text-4xl">
              Veja como o FolhaLab organiza cada análise.
            </h2>
            <p className="mt-3 text-sm leading-relaxed text-graphite-600 sm:text-base">
              Prévia fiel da hierarquia real do relatório autenticado: identificação taxonômica,
              separação entre score bruto e sustentação de evidências, morfologia foliar e
              hipóteses fitossanitárias.
            </p>
          </div>

          <div className="mt-10 overflow-hidden rounded-3xl border border-graphite-200 bg-canvas shadow-sm">
            {/* Browser/App chrome bar */}
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-graphite-200 bg-white px-5 py-3.5">
              <div className="flex items-center gap-2">
                <span className="h-2.5 w-2.5 rounded-full bg-graphite-300" />
                <span className="h-2.5 w-2.5 rounded-full bg-graphite-300" />
                <span className="h-2.5 w-2.5 rounded-full bg-leaf-500" />
                <span className="ml-2 text-xs font-medium text-graphite-500">
                  FolhaLab · Relatório Botânico Estruturado (Prévia Ilustrativa)
                </span>
              </div>
              <span className="rounded-full bg-leaf-100 px-3 py-1 text-[11px] font-semibold text-forest-900">
                11 seções científicas
              </span>
            </div>

            <div className="grid gap-6 p-6 lg:grid-cols-12 lg:p-8">
              {/* Left: Sample Taxonomic Identification & 3 Indicators */}
              <div className="space-y-4 lg:col-span-7">
                <div className="rounded-2xl border border-graphite-200 bg-white p-5">
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div>
                      <span className="inline-flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-forest-800">
                        <Leaf className="h-3.5 w-3.5" aria-hidden="true" />
                        Identificação sugerida (exemplo)
                      </span>
                      <h3 className="mt-1 font-display text-2xl font-semibold text-forest-950">
                        Filodendro-imbe
                      </h3>
                      <p className="text-sm italic text-graphite-600">
                        Philodendron burle-marxii · Família Araceae
                      </p>
                    </div>
                    <span className="inline-flex items-center gap-1 rounded-full bg-leaf-100 px-3 py-1 text-xs font-semibold text-forest-900">
                      <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                      GBIF: Nome aceito
                    </span>
                  </div>

                  {/* 3 strictly separated scientific confidence indicators */}
                  <div className="mt-5 grid gap-3 sm:grid-cols-3">
                    <div className="rounded-xl border border-graphite-200 bg-canvas p-3">
                      <p className="text-[11px] font-medium text-graphite-500">
                        Score Pl@ntNet (bruto)
                      </p>
                      <p className="mt-1 text-base font-semibold text-forest-950">0,89</p>
                      <p className="text-[10px] text-graphite-500">Similaridade visual relativa</p>
                    </div>
                    <div className="rounded-xl border border-graphite-200 bg-canvas p-3">
                      <p className="text-[11px] font-medium text-graphite-500">
                        Sustentação taxonômica
                      </p>
                      <p className="mt-1 text-base font-semibold text-forest-800">Moderada</p>
                      <p className="text-[10px] text-graphite-500">Margem Top-1/Top-2 + 2 fotos</p>
                    </div>
                    <div className="rounded-xl border border-amber-200 bg-amber-50/70 p-3">
                      <p className="text-[11px] font-medium text-amber-900">
                        Probabilidade calibrada
                      </p>
                      <p className="mt-1 text-xs font-semibold text-amber-950">
                        Indisponível até calibração empírica
                      </p>
                      <p className="text-[10px] text-amber-800">Sem percentuais inventados</p>
                    </div>
                  </div>
                </div>

                {/* Morphological Evidence preview */}
                <div className="rounded-2xl border border-graphite-200 bg-white p-5">
                  <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-forest-800">
                    <Eye className="h-4 w-4" aria-hidden="true" />
                    Evidências morfológicas observáveis (Etapa A)
                  </div>
                  <dl className="mt-3 grid gap-3 text-xs sm:grid-cols-2">
                    <div className="rounded-xl bg-canvas p-3">
                      <dt className="font-semibold text-forest-950">Formato e margem foliar</dt>
                      <dd className="mt-0.5 text-graphite-600">
                        Lâmina alongada com base lobada e margens inteiras lisas.
                      </dd>
                    </div>
                    <div className="rounded-xl bg-canvas p-3">
                      <dt className="font-semibold text-forest-950">Nervação e superfície</dt>
                      <dd className="mt-0.5 text-graphite-600">
                        Nervura central evidente, superfície lisa com brilho ceroso natural.
                      </dd>
                    </div>
                  </dl>
                </div>
              </div>

              {/* Right: Dual photo + Fitossanidade / Limitations preview */}
              <div className="space-y-4 lg:col-span-5">
                <div className="rounded-2xl border border-graphite-200 bg-white p-5">
                  <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-forest-800">
                    <FileSearch className="h-4 w-4" aria-hidden="true" />
                    Par fotográfico analisado
                  </div>
                  <div className="mt-3 grid grid-cols-2 gap-3">
                    <figure className="overflow-hidden rounded-xl border border-graphite-200">
                      {/* eslint-disable-next-line @next/next/no-img-element */}
                      <img
                        src="/images/feature-morphology.jpg"
                        alt="Exemplo de Fotografia A — detalhamento foliar"
                        loading="lazy"
                        className="aspect-[4/3] w-full object-cover"
                      />
                      <figcaption className="bg-canvas px-2.5 py-1.5 text-[11px] font-medium text-graphite-700">
                        Foto A · Detalhe foliar
                      </figcaption>
                    </figure>
                    <figure className="overflow-hidden rounded-xl border border-graphite-200">
                      {/* eslint-disable-next-line @next/next/no-img-element */}
                      <img
                        src="/images/feature-cultivation.jpg"
                        alt="Exemplo de Fotografia B — visão geral da planta"
                        loading="lazy"
                        className="aspect-[4/3] w-full object-cover"
                      />
                      <figcaption className="bg-canvas px-2.5 py-1.5 text-[11px] font-medium text-graphite-700">
                        Foto B · Visão geral
                      </figcaption>
                    </figure>
                  </div>
                </div>

                <div className="rounded-2xl border border-graphite-200 bg-white p-5">
                  <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-forest-800">
                    <Database className="h-4 w-4" aria-hidden="true" />
                    Limitações e verificação presencial
                  </div>
                  <div className="mt-3 flex items-start gap-2.5 rounded-xl border border-amber-200 bg-amber-50/70 p-3 text-xs leading-relaxed text-amber-950">
                    <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
                    <span>
                      Fotografias não medem pH, umidade interna do substrato nem teores químicos de
                      nutrientes. Confirme no substrato antes de ajustar rega ou adubação.
                    </span>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>
    </>
  );
}
