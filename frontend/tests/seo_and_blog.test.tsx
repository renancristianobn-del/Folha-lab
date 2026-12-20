import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { metadata as rootMetadata } from "@/app/layout";
import { metadata as dashboardMetadata } from "@/app/dashboard/layout";
import { metadata as loginMetadata } from "@/app/login/layout";
import { metadata as cadastroMetadata } from "@/app/cadastro/layout";
import { metadata as contaMetadata } from "@/app/conta/layout";
import robots from "@/app/robots";
import sitemap from "@/app/sitemap";
import { getCategoriesWithCounts, getPublishedArticles } from "@/content/blog/repository";
import { BlogCatalogClient } from "@/features/blog/BlogCatalogClient";
import { DashboardCharts } from "@/features/dashboard/DashboardCharts";
import { GOOGLE_SITE_VERIFICATION } from "@/lib/seo";

describe("Phase 8 — Technical SEO, Search Console, Sitemap & Robots", () => {
  it("exposes exact Google Search Console verification tag in root server metadata", () => {
    expect(GOOGLE_SITE_VERIFICATION).toBe("toKQ6setULXxtdyKJiEWaFhkWUzDgMB7fu0nqA_BTDo");
    expect(rootMetadata.verification?.google).toBe(
      "toKQ6setULXxtdyKJiEWaFhkWUzDgMB7fu0nqA_BTDo"
    );
  });

  it("marks private/auth routes as noindex, nofollow", () => {
    for (const meta of [dashboardMetadata, loginMetadata, cadastroMetadata, contaMetadata]) {
      expect(meta.robots).toEqual({ index: false, follow: false });
    }
  });

  it("generates sitemap with public pages & published articles while excluding private routes", () => {
    const entries = sitemap();
    const urls = entries.map((e) => e.url);

    expect(urls.some((u) => u.endsWith("/"))).toBe(true);
    expect(urls.some((u) => u.endsWith("/blog"))).toBe(true);
    expect(urls.some((u) => u.endsWith("/metodologia"))).toBe(true);
    expect(urls.some((u) => u.endsWith("/privacidade"))).toBe(true);
    expect(urls.some((u) => u.endsWith("/termos"))).toBe(true);

    for (const article of getPublishedArticles()) {
      expect(urls.some((u) => u.endsWith(`/blog/${article.slug}`))).toBe(true);
    }

    // Must never index private or auth routes
    for (const forbidden of ["/dashboard", "/conta", "/login", "/cadastro", "/api"]) {
      expect(urls.some((u) => u.includes(forbidden))).toBe(false);
    }
  });

  it("generates robots.txt allowing public pages, disallowing private routes, and referencing sitemap", () => {
    const cfg = robots();
    expect(cfg.sitemap).toMatch(/\/sitemap\.xml$/);
    const rules = Array.isArray(cfg.rules) ? cfg.rules : [cfg.rules];
    const disallowed = rules.flatMap((r) =>
      Array.isArray(r.disallow) ? r.disallow : r.disallow ? [r.disallow] : []
    );
    expect(disallowed).toEqual(
      expect.arrayContaining(["/dashboard", "/conta", "/login", "/cadastro", "/api/"])
    );
  });
});

describe("Phase 8 — Integrated Scientific Blog Catalog & Real-Data Charts", () => {
  it("filters published blog articles by search query and category", () => {
    const articles = getPublishedArticles();
    const categories = getCategoriesWithCounts();
    render(<BlogCatalogClient articles={articles} categories={categories} />);

    expect(screen.getByText(/6 artigos encontrados/i)).toBeInTheDocument();

    const searchInput = screen.getByLabelText(/buscar artigos científicos/i);
    fireEvent.change(searchInput, { target: { value: "GBIF" } });

    expect(screen.getByText(/papel real do gbif/i)).toBeInTheDocument();
    expect(screen.queryByText(/guia prático de campo/i)).not.toBeInTheDocument();
  });

  it("renders honest empty states when user has insufficient real data and charts when data exists", () => {
    const { rerender } = render(<DashboardCharts items={[]} isLoading={false} />);
    expect(screen.getByText(/dados insuficientes para série temporal/i)).toBeInTheDocument();
    expect(screen.getByText(/nenhuma espécie distribuída ainda/i)).toBeInTheDocument();

    rerender(
      <DashboardCharts
        isLoading={false}
        items={[
          {
            id: "a1",
            user_id: "u1",
            status: "completed",
            botanical_species_id: "sp1",
            scientific_name: "Philodendron burle-marxii",
            common_name: "Imbé",
            family: "Araceae",
            genus: "Philodendron",
            confidence_score: 0.9,
            thumbnail_url: null,
            image_count: 2,
            created_at: "2026-12-18T12:00:00Z",
            updated_at: "2026-12-18T12:00:00Z",
          },
          {
            id: "a2",
            user_id: "u1",
            status: "completed",
            botanical_species_id: "sp2",
            scientific_name: "Lactuca sativa",
            common_name: "Alface",
            family: "Asteraceae",
            genus: "Lactuca",
            confidence_score: 0.85,
            thumbnail_url: null,
            image_count: 2,
            created_at: "2026-12-19T12:00:00Z",
            updated_at: "2026-12-19T12:00:00Z",
          },
        ]}
      />
    );

    expect(screen.getByRole("img", { name: /gráfico de barras/i })).toBeInTheDocument();
    expect(screen.getByText(/philodendron burle-marxii/i)).toBeInTheDocument();
    expect(screen.getByText(/lactuca sativa/i)).toBeInTheDocument();
  });
});
