import { BLOG_ARTICLES } from "./articles";
import { BLOG_CATEGORIES } from "./categories";
import type { BlogArticle, BlogCategory } from "./types";

export function getPublishedArticles(): BlogArticle[] {
  return BLOG_ARTICLES.filter((article) => article.published).sort((a, b) =>
    b.publishedAt.localeCompare(a.publishedAt)
  );
}

export function getArticleBySlug(slug: string): BlogArticle | undefined {
  return getPublishedArticles().find((article) => article.slug === slug);
}

export function getCategoryBySlug(slug: string): BlogCategory | undefined {
  return BLOG_CATEGORIES.find((cat) => cat.slug === slug);
}

export function getArticlesByCategory(categorySlug: string): BlogArticle[] {
  return getPublishedArticles().filter((article) => article.categorySlug === categorySlug);
}

export function getCategoriesWithCounts(): Array<BlogCategory & { count: number }> {
  const published = getPublishedArticles();
  return BLOG_CATEGORIES.map((category) => ({
    ...category,
    count: published.filter((article) => article.categorySlug === category.slug).length,
  }));
}

export function getRelatedArticles(article: BlogArticle, limit = 3): BlogArticle[] {
  const published = getPublishedArticles().filter((candidate) => candidate.slug !== article.slug);
  const scored = published.map((candidate) => {
    let score = 0;
    if (candidate.categorySlug === article.categorySlug) score += 3;
    const sharedTags = candidate.tags.filter((tag) => article.tags.includes(tag)).length;
    score += sharedTags;
    return { candidate, score };
  });
  return scored
    .sort((a, b) => b.score - a.score)
    .slice(0, limit)
    .map((entry) => entry.candidate);
}

export function formatEditorialDate(isoDate: string): string {
  const [year, month, day] = isoDate.split("-").map(Number);
  if (!year || !month || !day) return isoDate;
  const date = new Date(Date.UTC(year, month - 1, day, 12, 0, 0));
  return date.toLocaleDateString("pt-BR", {
    day: "2-digit",
    month: "short",
    year: "numeric",
    timeZone: "UTC",
  });
}
