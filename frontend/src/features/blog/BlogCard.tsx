import Link from "next/link";
import { ArrowUpRight, Calendar, Clock } from "lucide-react";
import { formatEditorialDate, getCategoryBySlug } from "@/content/blog/repository";
import type { BlogArticle } from "@/content/blog/types";

interface BlogCardProps {
  article: BlogArticle;
}

export function BlogCard({ article }: BlogCardProps) {
  const category = getCategoryBySlug(article.categorySlug);

  return (
    <article className="group flex h-full flex-col overflow-hidden rounded-2xl border border-graphite-200 bg-white transition hover:border-forest-800/35 hover:shadow-md">
      <Link
        href={`/blog/${article.slug}`}
        className="relative block aspect-[16/10] w-full overflow-hidden bg-graphite-100"
      >
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img
          src={article.coverImage}
          alt={article.coverAlt}
          loading="lazy"
          className="h-full w-full object-cover transition duration-500 group-hover:scale-[1.03]"
        />
        <span className="absolute right-3 top-3 flex h-8 w-8 items-center justify-center rounded-full bg-white/90 text-forest-950 shadow-sm backdrop-blur transition group-hover:bg-forest-800 group-hover:text-white">
          <ArrowUpRight className="h-4 w-4" aria-hidden="true" />
        </span>
      </Link>

      <div className="flex flex-1 flex-col p-5">
        <div className="flex flex-wrap items-center gap-2 text-[11px] font-medium">
          {category && (
            <Link
              href={`/blog/categoria/${category.slug}`}
              className="rounded-full bg-leaf-100 px-2.5 py-0.5 text-forest-900 transition hover:bg-leaf-200"
            >
              {category.name}
            </Link>
          )}
          <span className="inline-flex items-center gap-1 text-graphite-500">
            <Calendar className="h-3 w-3" aria-hidden="true" />
            {formatEditorialDate(article.publishedAt)}
          </span>
          <span className="inline-flex items-center gap-1 text-graphite-500">
            <Clock className="h-3 w-3" aria-hidden="true" />
            {article.readingMinutes} min
          </span>
        </div>

        <h3 className="mt-3 font-display text-lg font-semibold leading-snug text-forest-950 transition group-hover:text-forest-800">
          <Link href={`/blog/${article.slug}`}>{article.title}</Link>
        </h3>

        <p className="mt-2 flex-1 text-sm leading-relaxed text-graphite-600">{article.excerpt}</p>

        <div className="mt-4 flex items-center justify-between border-t border-graphite-200/80 pt-3.5">
          <span className="text-xs text-graphite-500">{article.authorName}</span>
          <Link
            href={`/blog/${article.slug}`}
            className="inline-flex items-center gap-1 text-xs font-semibold text-forest-800 hover:text-forest-950"
          >
            Ler artigo
            <ArrowUpRight className="h-3.5 w-3.5" aria-hidden="true" />
          </Link>
        </div>
      </div>
    </article>
  );
}
