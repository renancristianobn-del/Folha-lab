import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import {
  ArrowLeft,
  ArrowRight,
  Calendar,
  ChevronRight,
  Clock,
  ExternalLink,
  Info,
  Sparkles,
} from "lucide-react";
import { JsonLd } from "@/components/JsonLd";
import {
  formatEditorialDate,
  getArticleBySlug,
  getCategoryBySlug,
  getPublishedArticles,
  getRelatedArticles,
} from "@/content/blog/repository";
import { BlogCard } from "@/features/blog/BlogCard";
import { LandingNavbar } from "@/features/landing/LandingNavbar";
import { ScientificTransparencyAndFooter } from "@/features/landing/ScientificTransparencyAndFooter";
import { SITE_NAME, absoluteUrl, buildBreadcrumbJsonLd } from "@/lib/seo";

interface PageProps {
  params: Promise<{ slug: string }>;
}

export function generateStaticParams() {
  return getPublishedArticles().map((article) => ({ slug: article.slug }));
}

export async function generateMetadata({ params }: PageProps): Promise<Metadata> {
  const { slug } = await params;
  const article = getArticleBySlug(slug);
  if (!article) {
    return { title: "Artigo não encontrado" };
  }

  const canonicalPath = `/blog/${article.slug}`;
  return {
    title: article.seoTitle,
    description: article.metaDescription,
    keywords: article.tags,
    alternates: {
      canonical: canonicalPath,
    },
    openGraph: {
      type: "article",
      url: absoluteUrl(canonicalPath),
      title: article.seoTitle,
      description: article.metaDescription,
      publishedTime: article.publishedAt,
      modifiedTime: article.updatedAt || article.publishedAt,
      authors: [article.authorName],
      tags: article.tags,
      images: [
        {
          url: article.coverImage,
          width: 1200,
          height: 675,
          alt: article.coverAlt,
        },
      ],
    },
    twitter: {
      card: "summary_large_image",
      title: article.seoTitle,
      description: article.metaDescription,
      images: [article.coverImage],
    },
  };
}

export default async function BlogArticlePage({ params }: PageProps) {
  const { slug } = await params;
  const article = getArticleBySlug(slug);
  if (!article) {
    notFound();
  }

  const category = getCategoryBySlug(article.categorySlug);
  const related = getRelatedArticles(article, 3);

  const blogPostingJsonLd: Record<string, unknown> = {
    "@context": "https://schema.org",
    "@type": "BlogPosting",
    headline: article.title,
    description: article.metaDescription,
    image: absoluteUrl(article.coverImage),
    datePublished: article.publishedAt,
    dateModified: article.updatedAt || article.publishedAt,
    inLanguage: "pt-BR",
    mainEntityOfPage: {
      "@type": "WebPage",
      "@id": absoluteUrl(`/blog/${article.slug}`),
    },
    author: {
      "@type": "Organization",
      name: article.authorName,
      url: absoluteUrl("/"),
    },
    publisher: {
      "@type": "Organization",
      name: SITE_NAME,
      logo: {
        "@type": "ImageObject",
        url: absoluteUrl("/icon.svg"),
      },
    },
    keywords: article.tags.join(", "),
  };

  const breadcrumbs = [
    { name: "Início", path: "/" },
    { name: "Blog", path: "/blog" },
    ...(category
      ? [{ name: category.name, path: `/blog/categoria/${category.slug}` }]
      : []),
    { name: article.title, path: `/blog/${article.slug}` },
  ];

  return (
    <div className="min-h-screen bg-canvas text-graphite-900">
      <JsonLd data={[blogPostingJsonLd, buildBreadcrumbJsonLd(breadcrumbs)]} />
      <LandingNavbar />

      <main className="mx-auto max-w-4xl px-4 pb-20 pt-10 sm:px-6 lg:px-8">
        <nav aria-label="Navegação estrutural" className="flex flex-wrap items-center gap-1.5 text-xs text-graphite-500">
          <Link href="/" className="hover:text-forest-800">
            Início
          </Link>
          <ChevronRight className="h-3.5 w-3.5" aria-hidden="true" />
          <Link href="/blog" className="hover:text-forest-800">
            Blog
          </Link>
          {category && (
            <>
              <ChevronRight className="h-3.5 w-3.5" aria-hidden="true" />
              <Link href={`/blog/categoria/${category.slug}`} className="hover:text-forest-800">
                {category.name}
              </Link>
            </>
          )}
        </nav>

        <article className="mt-6">
          <header>
            {category && (
              <Link
                href={`/blog/categoria/${category.slug}`}
                className="inline-flex rounded-full bg-leaf-100 px-3 py-1 text-xs font-semibold text-forest-900 transition hover:bg-leaf-200"
              >
                {category.name}
              </Link>
            )}

            <h1 className="mt-4 font-display text-3xl font-semibold leading-tight tracking-tight text-forest-950 sm:text-5xl">
              {article.title}
            </h1>

            <p className="mt-4 text-base leading-relaxed text-graphite-600 sm:text-lg">
              {article.excerpt}
            </p>

            <div className="mt-5 flex flex-wrap items-center gap-x-5 gap-y-2 border-y border-graphite-200 py-3.5 text-xs text-graphite-600">
              <div>
                <span className="font-semibold text-forest-950">{article.authorName}</span>
                <span className="text-graphite-400"> · {article.authorRole}</span>
              </div>
              <span className="inline-flex items-center gap-1.5">
                <Calendar className="h-3.5 w-3.5 text-forest-800" aria-hidden="true" />
                Publicado em {formatEditorialDate(article.publishedAt)}
              </span>
              {article.updatedAt && article.updatedAt !== article.publishedAt && (
                <span>Atualizado em {formatEditorialDate(article.updatedAt)}</span>
              )}
              <span className="inline-flex items-center gap-1.5">
                <Clock className="h-3.5 w-3.5 text-forest-800" aria-hidden="true" />
                {article.readingMinutes} min de leitura
              </span>
            </div>
          </header>

          <figure className="mt-7 overflow-hidden rounded-3xl border border-graphite-200 bg-white">
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img
              src={article.coverImage}
              alt={article.coverAlt}
              className="aspect-[16/9] w-full object-cover"
            />
            <figcaption className="border-t border-graphite-200 bg-graphite-50/70 px-5 py-2.5 text-xs text-graphite-500">
              {article.coverAlt}
            </figcaption>
          </figure>

          <div className="mt-10 space-y-8">
            {article.sections.map((section) => (
              <section key={section.heading} className="space-y-4">
                {section.level === 3 ? (
                  <h3 className="font-display text-xl font-semibold text-forest-950">
                    {section.heading}
                  </h3>
                ) : (
                  <h2 className="font-display text-2xl font-semibold tracking-tight text-forest-950">
                    {section.heading}
                  </h2>
                )}

                {section.paragraphs.map((paragraph) => (
                  <p
                    key={paragraph}
                    className="text-[15px] leading-relaxed text-graphite-800 sm:text-base"
                  >
                    {paragraph}
                  </p>
                ))}

                {section.bullets && section.bullets.length > 0 && (
                  <ul className="space-y-2 rounded-2xl border border-graphite-200 bg-white p-5">
                    {section.bullets.map((bullet) => (
                      <li
                        key={bullet}
                        className="flex items-start gap-2.5 text-sm leading-relaxed text-graphite-700"
                      >
                        <span className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-forest-800" />
                        <span>{bullet}</span>
                      </li>
                    ))}
                  </ul>
                )}

                {section.callout && (
                  <aside className="rounded-2xl border border-leaf-200 bg-leaf-100/60 p-5">
                    <div className="flex items-start gap-3">
                      <Info className="mt-0.5 h-4 w-4 shrink-0 text-forest-800" aria-hidden="true" />
                      <div>
                        <p className="text-sm font-semibold text-forest-950">
                          {section.callout.title}
                        </p>
                        <p className="mt-1 text-sm leading-relaxed text-forest-900">
                          {section.callout.body}
                        </p>
                      </div>
                    </div>
                  </aside>
                )}
              </section>
            ))}
          </div>

          {/* Tags */}
          <div className="mt-10 flex flex-wrap items-center gap-2 border-t border-graphite-200 pt-6">
            {article.tags.map((tag) => (
              <span
                key={tag}
                className="rounded-full border border-graphite-200 bg-white px-3 py-1 text-xs font-medium text-graphite-700"
              >
                #{tag}
              </span>
            ))}
          </div>

          {/* Verifiable Scientific References */}
          {article.references.length > 0 && (
            <section className="mt-8 rounded-2xl border border-graphite-200 bg-white p-6">
              <h2 className="font-display text-lg font-semibold text-forest-950">
                Referências e fontes verificáveis
              </h2>
              <ul className="mt-3 space-y-2.5">
                {article.references.map((ref) => (
                  <li key={ref.url} className="text-sm">
                    <a
                      href={ref.url}
                      target="_blank"
                      rel="noreferrer noopener"
                      className="inline-flex items-center gap-1.5 font-medium text-forest-800 underline-offset-4 hover:underline"
                    >
                      {ref.label}
                      <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
                    </a>
                    <span className="block text-xs text-graphite-500">{ref.organization}</span>
                  </li>
                ))}
              </ul>
            </section>
          )}

          {/* Contextual CTA into the platform */}
          <section className="mt-10 rounded-3xl bg-forest-950 p-7 text-white sm:p-8">
            <div className="flex flex-col justify-between gap-5 sm:flex-row sm:items-center">
              <div className="max-w-xl">
                <span className="inline-flex items-center gap-1.5 rounded-full bg-white/10 px-3 py-1 text-xs font-medium text-leaf-100">
                  <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
                  Aplique na prática
                </span>
                <h2 className="mt-3 font-display text-2xl font-semibold text-white">
                  Experimente a análise botânica por dupla fotografia no FolhaLab.
                </h2>
                <p className="mt-2 text-sm text-leaf-100/80">
                  Envie uma foto detalhada da folha e uma visão geral da planta para consultar
                  candidatos taxonômicos, evidências morfológicas e limitações científicas.
                </p>
              </div>
              <Link
                href="/cadastro"
                className="inline-flex shrink-0 items-center justify-center gap-2 rounded-full bg-white px-5 py-3 text-sm font-semibold text-forest-950 transition hover:bg-leaf-100"
              >
                Começar uma análise
                <ArrowRight className="h-4 w-4" aria-hidden="true" />
              </Link>
            </div>
          </section>
        </article>

        {/* Related Articles */}
        {related.length > 0 && (
          <section className="mt-14">
            <div className="flex items-center justify-between gap-4">
              <h2 className="font-display text-2xl font-semibold text-forest-950">
                Artigos relacionados
              </h2>
              <Link
                href="/blog"
                className="inline-flex items-center gap-1 text-xs font-semibold text-forest-800 hover:underline"
              >
                <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />
                Todos os artigos
              </Link>
            </div>
            <div className="mt-6 grid gap-6 md:grid-cols-3">
              {related.map((item) => (
                <BlogCard key={item.slug} article={item} />
              ))}
            </div>
          </section>
        )}
      </main>

      <ScientificTransparencyAndFooter compact />
    </div>
  );
}
