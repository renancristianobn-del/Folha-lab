import type { MetadataRoute } from "next";
import { BLOG_CATEGORIES } from "@/content/blog/categories";
import { getPublishedArticles } from "@/content/blog/repository";
import { absoluteUrl } from "@/lib/seo";

/**
 * Dynamic XML sitemap for FolhaLab public pages and published blog content.
 * Explicitly excludes private/auth routes (/dashboard, /conta, /login, /cadastro, /api)
 * and any unpublished draft articles (`published: false`).
 */
export default function sitemap(): MetadataRoute.Sitemap {
  const publishedArticles = getPublishedArticles();
  const latestArticleDate = publishedArticles[0]?.updatedAt || publishedArticles[0]?.publishedAt;

  const staticRoutes: MetadataRoute.Sitemap = [
    {
      url: absoluteUrl("/"),
      lastModified: latestArticleDate ? new Date(latestArticleDate) : new Date(),
      changeFrequency: "weekly",
      priority: 1.0,
    },
    {
      url: absoluteUrl("/blog"),
      lastModified: latestArticleDate ? new Date(latestArticleDate) : new Date(),
      changeFrequency: "weekly",
      priority: 0.9,
    },
    {
      url: absoluteUrl("/metodologia"),
      lastModified: new Date("2026-12-20"),
      changeFrequency: "monthly",
      priority: 0.7,
    },
    {
      url: absoluteUrl("/privacidade"),
      lastModified: new Date("2026-12-20"),
      changeFrequency: "yearly",
      priority: 0.4,
    },
    {
      url: absoluteUrl("/termos"),
      lastModified: new Date("2026-12-20"),
      changeFrequency: "yearly",
      priority: 0.4,
    },
  ];

  const categoryRoutes: MetadataRoute.Sitemap = BLOG_CATEGORIES.map((category) => ({
    url: absoluteUrl(`/blog/categoria/${category.slug}`),
    lastModified: latestArticleDate ? new Date(latestArticleDate) : new Date(),
    changeFrequency: "weekly",
    priority: 0.65,
  }));

  const articleRoutes: MetadataRoute.Sitemap = publishedArticles.map((article) => ({
    url: absoluteUrl(`/blog/${article.slug}`),
    lastModified: new Date(article.updatedAt || article.publishedAt),
    changeFrequency: "monthly",
    priority: 0.8,
  }));

  return [...staticRoutes, ...categoryRoutes, ...articleRoutes];
}
