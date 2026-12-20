import type { Metadata } from "next";
import Link from "next/link";
import { ChevronRight } from "lucide-react";
import { JsonLd } from "@/components/JsonLd";
import { getCategoriesWithCounts, getPublishedArticles } from "@/content/blog/repository";
import { BlogCatalogClient } from "@/features/blog/BlogCatalogClient";
import { LandingNavbar } from "@/features/landing/LandingNavbar";
import { ScientificTransparencyAndFooter } from "@/features/landing/ScientificTransparencyAndFooter";
import { absoluteUrl, buildBreadcrumbJsonLd } from "@/lib/seo";

export const metadata: Metadata = {
  title: "Blog Científico de Botânica e Fitossanidade",
  description:
    "Artigos educativos fundamentados em botânica, morfologia foliar, identificação vegetal, taxonomia (GBIF/Pl@ntNet) e inteligência artificial aplicada às plantas.",
  alternates: {
    canonical: "/blog",
  },
  openGraph: {
    type: "website",
    url: absoluteUrl("/blog"),
    title: "Blog Científico — FolhaLab",
    description:
      "Conteúdos técnicos e guias práticos sobre identificação de plantas, morfologia foliar, nutrição vegetal e fitossanidade.",
    images: [
      {
        url: "/images/feature-morphology.jpg",
        width: 1200,
        height: 900,
        alt: "Blog científico do FolhaLab sobre morfologia foliar e botânica",
      },
    ],
  },
};

export default function BlogIndexPage() {
  const articles = getPublishedArticles();
  const categories = getCategoriesWithCounts();

  return (
    <div className="min-h-screen bg-canvas text-graphite-900">
      <JsonLd
        data={buildBreadcrumbJsonLd([
          { name: "Início", path: "/" },
          { name: "Blog", path: "/blog" },
        ])}
      />
      <LandingNavbar />

      <main className="mx-auto max-w-7xl px-4 pb-20 pt-10 sm:px-6 lg:px-8">
        {/* Breadcrumbs */}
        <nav aria-label="Navegação estrutural" className="flex items-center gap-1.5 text-xs text-graphite-500">
          <Link href="/" className="hover:text-forest-800">
            Início
          </Link>
          <ChevronRight className="h-3.5 w-3.5" aria-hidden="true" />
          <span className="font-medium text-forest-950">Blog</span>
        </nav>

        <header className="mt-5 max-w-3xl">
          <span className="inline-flex rounded-full bg-leaf-100 px-3 py-1 text-xs font-semibold uppercase tracking-wider text-forest-800">
            Conhecimento Botânico Aberto
          </span>
          <h1 className="mt-3 font-display text-3xl font-semibold tracking-tight text-forest-950 sm:text-5xl">
            Artigos sobre botânica, morfologia e ciência vegetal.
          </h1>
          <p className="mt-4 text-base leading-relaxed text-graphite-600">
            Guias técnicos e artigos introdutórios escritos com rigor científico e fontes
            verificáveis — para pesquisadores, estudantes, agrônomos e cultivadores que querem
            interpretar melhor suas plantas.
          </p>
        </header>

        <div className="mt-10">
          <BlogCatalogClient articles={articles} categories={categories} />
        </div>
      </main>

      <ScientificTransparencyAndFooter compact />
    </div>
  );
}
