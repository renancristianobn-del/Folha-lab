import type { Metadata } from "next";
import Link from "next/link";
import { ChevronRight } from "lucide-react";
import { JsonLd } from "@/components/JsonLd";
import { LandingNavbar } from "@/features/landing/LandingNavbar";
import { ScientificTransparencyAndFooter } from "@/features/landing/ScientificTransparencyAndFooter";
import { absoluteUrl, buildBreadcrumbJsonLd } from "@/lib/seo";

export const metadata: Metadata = {
  title: "Termos de Uso",
  description:
    "Termos de uso e aviso científico do FolhaLab — plataforma open source de inteligência botânica e análise visual de plantas.",
  alternates: { canonical: "/termos" },
  openGraph: {
    type: "website",
    url: absoluteUrl("/termos"),
    title: "Termos de Uso — FolhaLab",
    description: "Condições de uso e limites científicos dos relatórios visuais do FolhaLab.",
  },
};

export default function TermosPage() {
  return (
    <div className="min-h-screen bg-canvas text-graphite-900">
      <JsonLd
        data={buildBreadcrumbJsonLd([
          { name: "Início", path: "/" },
          { name: "Termos de Uso", path: "/termos" },
        ])}
      />
      <LandingNavbar />

      <main className="mx-auto max-w-4xl px-4 pb-20 pt-10 sm:px-6 lg:px-8">
        <nav aria-label="Navegação estrutural" className="flex items-center gap-1.5 text-xs text-graphite-500">
          <Link href="/" className="hover:text-forest-800">
            Início
          </Link>
          <ChevronRight className="h-3.5 w-3.5" aria-hidden="true" />
          <span className="font-medium text-forest-950">Termos de Uso</span>
        </nav>

        <h1 className="mt-5 font-display text-3xl font-semibold tracking-tight text-forest-950 sm:text-4xl">
          Termos de Uso
        </h1>
        <p className="mt-2 text-xs text-graphite-500">Última atualização: 20 de dezembro de 2026</p>

        <div className="mt-8 space-y-6 text-sm leading-relaxed text-graphite-700">
          <section className="folha-card p-6">
            <h2 className="font-display text-lg font-semibold text-forest-950">
              1. Natureza informativa e educacional
            </h2>
            <p className="mt-2">
              O FolhaLab é uma plataforma open source gratuita de apoio à observação botânica. As
              identificações taxonômicas, observações morfológicas e hipóteses fitossanitárias
              geradas pela plataforma têm caráter informativo e educacional, não constituindo laudo
              agronômico definitivo nem recomendação de ingestão, uso medicinal ou manejo químico.
            </p>
          </section>

          <section className="folha-card p-6">
            <h2 className="font-display text-lg font-semibold text-forest-950">
              2. Responsabilidade do usuário
            </h2>
            <p className="mt-2">
              Nunca consuma ou manipule plantas desconhecidas com base exclusivamente em
              identificação fotográfica automatizada. Para culturas comerciais, pragas quarentenárias
              ou adubação corretiva, consulte um engenheiro agrônomo ou laboratório especializado.
            </p>
          </section>

          <section className="folha-card p-6">
            <h2 className="font-display text-lg font-semibold text-forest-950">
              3. Código aberto e disponibilidade
            </h2>
            <p className="mt-2">
              O código-fonte do FolhaLab é mantido publicamente no GitHub. A disponibilidade de
              provedores externos de identificação e IA multimodal pode variar conforme limites de
              serviço de terceiros; nesses casos, a plataforma informa explicitamente o modo
              preliminar limitado.
            </p>
          </section>
        </div>
      </main>

      <ScientificTransparencyAndFooter compact />
    </div>
  );
}
