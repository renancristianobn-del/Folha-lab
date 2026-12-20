import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { ArrowLeft, ChevronRight } from "lucide-react";
import { JsonLd } from "@/components/JsonLd";
import { BLOG_CATEGORIES } from "@/content/blog/categories";
import { getArticlesByCategory, getCategoryBySlug } from "@/content/blog/repository";
import { BlogCard } from "@/features/blog/BlogCard";
import { LandingNavbar } from "@/features/landing/LandingNavbar";
import { ScientificTransparencyAndFooter } from "@/features/landing/ScientificTransparencyAndFooter";
import { absoluteUrl, buildBreadcrumbJsonLd } from "@/lib/seo";

interface PageProps {
  params: Promise<{ slug: string }>;
}

export function generateStaticParams() {
  return BLOG_CATEGORIES.map((category) => ({ slug: category.slug }));
}

export async function generateMetadata({ params }: PageProps): Promise<Metadata> {
  const { slug } = await params;
  const category = getCategoryBySlug(slug);
  if (!category) {
    return { title: "Categoria não encontrada" };
  }
  const canonicalPath = `/blog/categoria/${category.slug}`;
  return {
    title: `${category.name} — Blog FolhaLab`,
    description: category.description,
    alternates: { canonical: canonicalPath },
    openGraph: {
      type: "website",
      url: absoluteUrl(canonicalPath),
      title: `${category.name} — Blog Científico FolhaLab`,
      description: category.description,
    },
  };
}

export default async function BlogCategoryPage({ params }: PageProps) {
  const { slug } = await params;
  const category = getCategoryBySlug(slug);
  if (!category) {
    notFound();
  }

  const articles = getArticlesByCategory(category.slug);

  return (
    <div className="min-h-screen bg-canvas text-graphite-900">
      <JsonLd
        data={buildBreadcrumbJsonLd([
          { name: "Início", path: "/" },
          { name: "Blog", path: "/blog" },
          { name: category.name, path: `/blog/categoria/${category.slug}` },
        ])}
      />
      <LandingNavbar />

      <main className="mx-auto max-w-7xl px-4 pb-20 pt-10 sm:px-6 lg:px-8">
        <nav aria-label="Navegação estrutural" className="flex items-center gap-1.5 text-xs text-graphite-500">
          <Link href="/" className="hover:text-forest-800">
            Início
          </Link>
          <ChevronRight className="h-3.5 w-3.5" aria-hidden="true" />
          <Link href="/blog" className="hover:text-forest-800">
            Blog
          </Link>
          <ChevronRight className="h-3.5 w-3.5" aria-hidden="true" />
          <span className="font-medium text-forest-950">{category.name}</span>
        </nav>

        <header className="mt-5 max-w-3xl">
          <span className="inline-flex rounded-full bg-leaf-100 px-3 py-1 text-xs font-semibold text-forest-900">
            Categoria editorial
          </span>
          <h1 className="mt-3 font-display text-3xl font-semibold tracking-tight text-forest-950 sm:text-5xl">
            {category.name}
          </h1>
          <p className="mt-3 text-base leading-relaxed text-graphite-600">{category.description}</p>
        </header>

        <div className="mt-10">
          {articles.length === 0 ? (
            <div className="rounded-2xl border border-dashed border-graphite-200 bg-white px-6 py-12 text-center">
              <p className="text-sm font-semibold text-forest-950">
                Novos artigos desta categoria estão em preparação editorial.
              </p>
              <p className="mt-1 text-xs text-graphite-600">
                Enquanto isso, explore os guias já publicados sobre morfologia, taxonomia e
                identificação botânica.
              </p>
              <Link href="/blog" className="folha-btn-primary mt-4">
                <ArrowLeft className="h-4 w-4" aria-hidden="true" />
                Voltar para o blog
              </Link>
            </div>
          ) : (
            <div className="grid gap-6 md:grid-cols-2 lg:grid-cols-3">
              {articles.map((article) => (
                <BlogCard key={article.slug} article={article} />
              ))}
            </div>
          )}
        </div>
      </main>

      <ScientificTransparencyAndFooter compact />
    </div>
  );
}
