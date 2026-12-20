import type { Metadata } from "next";
import Link from "next/link";
import { ChevronRight, CheckCircle2, ShieldAlert } from "lucide-react";
import { JsonLd } from "@/components/JsonLd";
import { LandingNavbar } from "@/features/landing/LandingNavbar";
import { ScientificTransparencyAndFooter } from "@/features/landing/ScientificTransparencyAndFooter";
import { absoluteUrl, buildBreadcrumbJsonLd } from "@/lib/seo";

export const metadata: Metadata = {
  title: "Metodologia Científica",
  description:
    "Conheça a metodologia do FolhaLab: protocolo de dupla fotografia, consulta taxonômica Pl@ntNet + GBIF, análise multimodal em 4 etapas e transparência de incertezas.",
  alternates: { canonical: "/metodologia" },
  openGraph: {
    type: "website",
    url: absoluteUrl("/metodologia"),
    title: "Metodologia Científica — FolhaLab",
    description:
      "Como o FolhaLab separa observações visuais, hipóteses fitossanitárias, validação nomenclatural e limitações da fotografia.",
  },
};

export default function MetodologiaPage() {
  return (
    <div className="min-h-screen bg-canvas text-graphite-900">
      <JsonLd
        data={buildBreadcrumbJsonLd([
          { name: "Início", path: "/" },
          { name: "Metodologia", path: "/metodologia" },
        ])}
      />
      <LandingNavbar />

      <main className="mx-auto max-w-4xl px-4 pb-20 pt-10 sm:px-6 lg:px-8">
        <nav aria-label="Navegação estrutural" className="flex items-center gap-1.5 text-xs text-graphite-500">
          <Link href="/" className="hover:text-forest-800">
            Início
          </Link>
          <ChevronRight className="h-3.5 w-3.5" aria-hidden="true" />
          <span className="font-medium text-forest-950">Metodologia</span>
        </nav>

        <header className="mt-5">
          <span className="inline-flex rounded-full bg-leaf-100 px-3 py-1 text-xs font-semibold text-forest-900">
            Transparência Científica
          </span>
          <h1 className="mt-3 font-display text-3xl font-semibold tracking-tight text-forest-950 sm:text-5xl">
            Metodologia de análise botânica do FolhaLab.
          </h1>
          <p className="mt-4 text-base leading-relaxed text-graphite-600">
            O FolhaLab foi projetado para apoiar pesquisadores, estudantes e cultivadores sem
            mascarar incertezas nem transformar estimativas visuais em laudos definitivos.
          </p>
        </header>

        <div className="mt-10 space-y-6">
          <section className="folha-card p-6 sm:p-7">
            <h2 className="font-display text-xl font-semibold text-forest-950">
              1. Protocolo de dupla fotografia (Detalhamento + Visão Geral)
            </h2>
            <p className="mt-2 text-sm leading-relaxed text-graphite-700">
              Cada análise utiliza duas fotografias complementares da mesma planta: Fotografia A
              (detalhamento foliar de nervuras, margens e sintomas) e Fotografia B (visão geral do
              porte, disposição das folhas e ambiente de cultivo). Todas as imagens têm metadados
              EXIF removidos antes do armazenamento privado.
            </p>
          </section>

          <section className="folha-card p-6 sm:p-7">
            <h2 className="font-display text-xl font-semibold text-forest-950">
              2. Separação entre classificação visual e validação taxonômica
            </h2>
            <ul className="mt-3 space-y-2.5 text-sm text-graphite-700">
              <li className="flex items-start gap-2.5">
                <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-forest-800" aria-hidden="true" />
                <span>
                  <strong>Pl@ntNet:</strong> realiza correspondência visual multi-imagem e retorna
                  candidatos ordenados com pontuação visual bruta (não calibrada como probabilidade).
                </span>
              </li>
              <li className="flex items-start gap-2.5">
                <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-forest-800" aria-hidden="true" />
                <span>
                  <strong>GBIF Backbone Taxonomy:</strong> valida nomes científicos aceitos,
                  sinônimos e hierarquia taxonômica — nunca é apresentado como confirmação visual
                  independente.
                </span>
              </li>
              <li className="flex items-start gap-2.5">
                <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-forest-800" aria-hidden="true" />
                <span>
                  <strong>Reconciliação de evidências:</strong> separa explicitamente o score bruto
                  do provedor, a sustentação qualitativa das evidências e a probabilidade calibrada
                  (que permanece indisponível até calibração empírica validada).
                </span>
              </li>
            </ul>
          </section>

          <section className="folha-card p-6 sm:p-7">
            <h2 className="font-display text-xl font-semibold text-forest-950">
              3. Análise multimodal em 4 etapas e limitações explícitas
            </h2>
            <p className="mt-2 text-sm leading-relaxed text-graphite-700">
              A camada multimodal estrutura o relatório em Etapa A (caracterização morfológica),
              Etapa B (alterações efetivamente visíveis), Etapa C (hipóteses fitossanitárias com
              sintomas favoráveis, contrários e método de confirmação) e Etapa D (hipóteses
              nutricionais condicionadas à espécie, sem prescrição de dosagens).
            </p>
            <div className="mt-4 flex items-start gap-3 rounded-xl border border-amber-200 bg-amber-50 p-4 text-xs leading-relaxed text-amber-950">
              <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
              <p>
                <strong>O que fotografias não medem:</strong> pH do solo, umidade real das camadas
                internas do substrato, composição química de nutrientes ou confirmação laboratorial
                de patógenos.
              </p>
            </div>
          </section>
        </div>
      </main>

      <ScientificTransparencyAndFooter compact />
    </div>
  );
}
