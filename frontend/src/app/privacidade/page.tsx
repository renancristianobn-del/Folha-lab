import type { Metadata } from "next";
import Link from "next/link";
import { ChevronRight } from "lucide-react";
import { JsonLd } from "@/components/JsonLd";
import { LandingNavbar } from "@/features/landing/LandingNavbar";
import { ScientificTransparencyAndFooter } from "@/features/landing/ScientificTransparencyAndFooter";
import { absoluteUrl, buildBreadcrumbJsonLd } from "@/lib/seo";

export const metadata: Metadata = {
  title: "Política de Privacidade",
  description:
    "Política de privacidade e proteção de dados do FolhaLab: remoção de metadados EXIF, armazenamento privado, isolamento por usuário e autenticação segura.",
  alternates: { canonical: "/privacidade" },
  openGraph: {
    type: "website",
    url: absoluteUrl("/privacidade"),
    title: "Política de Privacidade — FolhaLab",
    description: "Como protegemos sua conta, sessões e fotografias botânicas no FolhaLab.",
  },
};

export default function PrivacidadePage() {
  return (
    <div className="min-h-screen bg-canvas text-graphite-900">
      <JsonLd
        data={buildBreadcrumbJsonLd([
          { name: "Início", path: "/" },
          { name: "Privacidade", path: "/privacidade" },
        ])}
      />
      <LandingNavbar />

      <main className="mx-auto max-w-4xl px-4 pb-20 pt-10 sm:px-6 lg:px-8">
        <nav aria-label="Navegação estrutural" className="flex items-center gap-1.5 text-xs text-graphite-500">
          <Link href="/" className="hover:text-forest-800">
            Início
          </Link>
          <ChevronRight className="h-3.5 w-3.5" aria-hidden="true" />
          <span className="font-medium text-forest-950">Política de Privacidade</span>
        </nav>

        <h1 className="mt-5 font-display text-3xl font-semibold tracking-tight text-forest-950 sm:text-4xl">
          Política de Privacidade
        </h1>
        <p className="mt-2 text-xs text-graphite-500">Última atualização: 20 de dezembro de 2026</p>

        <div className="mt-8 space-y-6 text-sm leading-relaxed text-graphite-700">
          <section className="folha-card p-6">
            <h2 className="font-display text-lg font-semibold text-forest-950">
              1. Dados coletados
            </h2>
            <p className="mt-2">
              Coletamos apenas os dados necessários para o funcionamento da conta autenticada (nome,
              e-mail e senha armazenada exclusivamente em hash Argon2id) e as fotografias botânicas
              que você envia voluntariamente para análise.
            </p>
          </section>

          <section className="folha-card p-6">
            <h2 className="font-display text-lg font-semibold text-forest-950">
              2. Tratamento e privacidade de fotografias
            </h2>
            <p className="mt-2">
              Todas as imagens enviadas passam por validação de integridade e remoção automática de
              metadados EXIF (incluindo coordenadas GPS e dados do dispositivo) antes do
              armazenamento privado. O acesso às imagens e relatórios é isolado por conta
              autenticada.
            </p>
          </section>

          <section className="folha-card p-6">
            <h2 className="font-display text-lg font-semibold text-forest-950">
              3. Provedores externos de identificação e IA
            </h2>
            <p className="mt-2">
              Para executar a identificação vegetal e a análise multimodal solicitadas por você,
              cópias otimizadas das fotografias (já sem EXIF) são transmitidas aos serviços
              Pl@ntNet e provedores multimodais configurados exclusivamente para gerar o relatório
              da análise.
            </p>
          </section>

          <section className="folha-card p-6">
            <h2 className="font-display text-lg font-semibold text-forest-950">
              4. Sessões, cookies e segurança
            </h2>
            <p className="mt-2">
              Utilizamos cookies HttpOnly, proteção CSRF e sessões revogáveis com rotação de refresh
              token no PostgreSQL. Você pode encerrar sua sessão a qualquer momento no painel.
            </p>
          </section>
        </div>
      </main>

      <ScientificTransparencyAndFooter compact />
    </div>
  );
}
