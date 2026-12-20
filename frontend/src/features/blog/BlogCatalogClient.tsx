"use client";

import Link from "next/link";
import { useMemo, useState } from "react";
import { BookOpen, ChevronLeft, ChevronRight, Search, Tag, X } from "lucide-react";
import { BlogCard } from "@/features/blog/BlogCard";
import type { BlogArticle, BlogCategory } from "@/content/blog/types";

const PAGE_SIZE = 6;

interface BlogCatalogClientProps {
  articles: BlogArticle[];
  categories: Array<BlogCategory & { count: number }>;
  initialQuery?: string;
}

export function BlogCatalogClient({
  articles,
  categories,
  initialQuery = "",
}: BlogCatalogClientProps) {
  const [query, setQuery] = useState(initialQuery);
  const [selectedCategory, setSelectedCategory] = useState<string>("all");
  const [selectedTag, setSelectedTag] = useState<string | null>(null);
  const [page, setPage] = useState(1);

  const allTags = useMemo(() => {
    const tagSet = new Set<string>();
    for (const art of articles) {
      for (const tag of art.tags) tagSet.add(tag);
    }
    return Array.from(tagSet).sort((a, b) => a.localeCompare(b, "pt-BR"));
  }, [articles]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return articles.filter((article) => {
      if (selectedCategory !== "all" && article.categorySlug !== selectedCategory) {
        return false;
      }
      if (selectedTag && !article.tags.includes(selectedTag)) {
        return false;
      }
      if (!q) return true;
      const haystack = [
        article.title,
        article.excerpt,
        article.metaDescription,
        ...article.tags,
      ]
        .join(" ")
        .toLowerCase();
      return haystack.includes(q);
    });
  }, [articles, query, selectedCategory, selectedTag]);

  const totalPages = Math.max(1, Math.ceil(filtered.length / PAGE_SIZE));
  const safePage = Math.min(page, totalPages);
  const paginated = filtered.slice((safePage - 1) * PAGE_SIZE, safePage * PAGE_SIZE);

  function resetFilters() {
    setQuery("");
    setSelectedCategory("all");
    setSelectedTag(null);
    setPage(1);
  }

  return (
    <div className="space-y-8">
      {/* Search + Category & Tag Controls */}
      <div className="rounded-2xl border border-graphite-200 bg-white p-5 shadow-sm">
        <div className="flex flex-col gap-4 md:flex-row md:items-center md:justify-between">
          <div className="relative flex-1">
            <label htmlFor="blog-search-input" className="sr-only">
              Buscar artigos científicos
            </label>
            <Search
              className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-graphite-400"
              aria-hidden="true"
            />
            <input
              id="blog-search-input"
              type="search"
              value={query}
              onChange={(e) => {
                setQuery(e.target.value);
                setPage(1);
              }}
              placeholder="Buscar por morfologia, GBIF, clorose, identificação..."
              className="w-full rounded-full border border-graphite-200 bg-graphite-50 py-2.5 pl-10 pr-10 text-sm text-graphite-900 placeholder:text-graphite-400 focus:border-forest-800 focus:bg-white"
            />
            {query && (
              <button
                type="button"
                aria-label="Limpar busca"
                onClick={() => {
                  setQuery("");
                  setPage(1);
                }}
                className="absolute right-3 top-1/2 -translate-y-1/2 rounded-full p-1 text-graphite-400 hover:text-graphite-700"
              >
                <X className="h-3.5 w-3.5" aria-hidden="true" />
              </button>
            )}
          </div>

          <p className="text-xs font-medium text-graphite-500">
            {filtered.length} {filtered.length === 1 ? "artigo encontrado" : "artigos encontrados"}
          </p>
        </div>

        {/* Category filter bar */}
        <div className="mt-4 flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => {
              setSelectedCategory("all");
              setPage(1);
            }}
            className={`rounded-full px-3.5 py-1.5 text-xs font-medium transition ${
              selectedCategory === "all"
                ? "bg-forest-800 text-white"
                : "border border-graphite-200 bg-graphite-50 text-graphite-700 hover:border-forest-800/40"
            }`}
          >
            Todas ({articles.length})
          </button>
          {categories
            .filter((cat) => cat.count > 0)
            .map((cat) => (
              <button
                key={cat.slug}
                type="button"
                onClick={() => {
                  setSelectedCategory(cat.slug);
                  setPage(1);
                }}
                className={`rounded-full px-3.5 py-1.5 text-xs font-medium transition ${
                  selectedCategory === cat.slug
                    ? "bg-forest-800 text-white"
                    : "border border-graphite-200 bg-white text-graphite-700 hover:border-forest-800/40"
                }`}
              >
                {cat.name} ({cat.count})
              </button>
            ))}
        </div>

        {/* Tags strip */}
        <div className="mt-3 flex flex-wrap items-center gap-1.5 border-t border-graphite-200/70 pt-3">
          <span className="inline-flex items-center gap-1 text-[11px] font-medium text-graphite-500">
            <Tag className="h-3 w-3" aria-hidden="true" />
            Tags:
          </span>
          {allTags.map((tag) => {
            const active = selectedTag === tag;
            return (
              <button
                key={tag}
                type="button"
                onClick={() => {
                  setSelectedTag(active ? null : tag);
                  setPage(1);
                }}
                className={`rounded-full px-2.5 py-0.5 text-[11px] font-medium transition ${
                  active
                    ? "bg-forest-950 text-white"
                    : "bg-leaf-100/70 text-forest-900 hover:bg-leaf-100"
                }`}
              >
                #{tag}
              </button>
            );
          })}
          {(query || selectedCategory !== "all" || selectedTag) && (
            <button
              type="button"
              onClick={resetFilters}
              className="ml-auto text-xs font-medium text-forest-800 underline underline-offset-4"
            >
              Limpar filtros
            </button>
          )}
        </div>
      </div>

      {/* Article Grid */}
      {paginated.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-graphite-200 bg-white px-6 py-12 text-center">
          <BookOpen className="mx-auto h-8 w-8 text-leaf-600" aria-hidden="true" />
          <p className="mt-3 text-sm font-semibold text-forest-950">
            Nenhum artigo corresponde aos filtros selecionados
          </p>
          <p className="mt-1 text-xs text-graphite-500">
            Tente outro termo de busca ou explore todas as categorias editoriais abaixo.
          </p>
          <button type="button" onClick={resetFilters} className="folha-btn-primary mt-4">
            Ver todos os artigos
          </button>
        </div>
      ) : (
        <div className="grid gap-6 md:grid-cols-2 lg:grid-cols-3">
          {paginated.map((article) => (
            <BlogCard key={article.slug} article={article} />
          ))}
        </div>
      )}

      {/* Pagination */}
      {totalPages > 1 && (
        <nav
          aria-label="Paginação de artigos"
          className="flex items-center justify-center gap-3 pt-2"
        >
          <button
            type="button"
            disabled={safePage <= 1}
            onClick={() => setPage((p) => Math.max(1, p - 1))}
            className="folha-btn-secondary px-4 py-2 text-xs"
          >
            <ChevronLeft className="h-4 w-4" aria-hidden="true" />
            Anterior
          </button>
          <span className="text-xs font-medium text-graphite-600">
            Página {safePage} de {totalPages}
          </span>
          <button
            type="button"
            disabled={safePage >= totalPages}
            onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
            className="folha-btn-secondary px-4 py-2 text-xs"
          >
            Próxima
            <ChevronRight className="h-4 w-4" aria-hidden="true" />
          </button>
        </nav>
      )}

      {/* All Editorial Categories Index (for SEO internal linking) */}
      <section className="rounded-2xl border border-graphite-200 bg-white p-6">
        <h2 className="font-display text-lg font-semibold text-forest-950">
          Categorias editoriais do FolhaLab
        </h2>
        <p className="mt-1 text-xs text-graphite-600">
          Explore nossos eixos temáticos dedicados à botânica aplicada, morfologia e fitossanidade.
        </p>
        <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {categories.map((cat) => (
            <Link
              key={cat.slug}
              href={`/blog/categoria/${cat.slug}`}
              className="group rounded-xl border border-graphite-200 bg-graphite-50/60 p-4 transition hover:border-forest-800/40 hover:bg-leaf-100/40"
            >
              <div className="flex items-center justify-between gap-2">
                <span className="text-sm font-semibold text-forest-950 group-hover:text-forest-800">
                  {cat.name}
                </span>
                <span className="rounded-full bg-white px-2 py-0.5 text-[11px] font-medium text-graphite-600">
                  {cat.count}
                </span>
              </div>
              <p className="mt-1.5 text-xs leading-relaxed text-graphite-600">{cat.description}</p>
            </Link>
          ))}
        </div>
      </section>
    </div>
  );
}
