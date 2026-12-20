/**
 * Centralized SEO & structured-data helpers for FolhaLab public pages.
 * Keeps canonical URLs, Google Search Console verification, and JSON-LD consistent
 * without fabricating unverified ratings, prices, or authors.
 */

export const SITE_NAME = "FolhaLab";
export const SITE_TAGLINE = "Entenda sua planta. Cuide melhor.";
export const GOOGLE_SITE_VERIFICATION = "toKQ6setULXxtdyKJiEWaFhkWUzDgMB7fu0nqA_BTDo";
export const GITHUB_REPO_URL = "https://github.com/renancristianobn-del/Folha-lab";

export function getSiteUrl(): string {
  const configured = process.env.NEXT_PUBLIC_SITE_URL?.trim();
  if (configured) {
    return configured.replace(/\/+$/, "");
  }
  return "https://folha-lab.vercel.app";
}

export function absoluteUrl(path: string): string {
  const normalized = path.startsWith("/") ? path : `/${path}`;
  return `${getSiteUrl()}${normalized}`;
}

export function buildOrganizationJsonLd(): Record<string, unknown> {
  const base = getSiteUrl();
  return {
    "@context": "https://schema.org",
    "@type": "Organization",
    name: SITE_NAME,
    url: base,
    logo: `${base}/icon.svg`,
    description:
      "Plataforma open source de inteligência botânica para identificação vegetal assistida, análise morfológica e investigação fitossanitária visual.",
    sameAs: [GITHUB_REPO_URL],
  };
}

export function buildWebSiteJsonLd(): Record<string, unknown> {
  const base = getSiteUrl();
  return {
    "@context": "https://schema.org",
    "@type": "WebSite",
    name: SITE_NAME,
    url: base,
    inLanguage: "pt-BR",
    description:
      "Identificação botânica assistida por fotografia, validação taxonômica e conteúdo científico sobre morfologia e fitossanidade vegetal.",
    potentialAction: {
      "@type": "SearchAction",
      target: `${base}/blog?q={search_term_string}`,
      "query-input": "required name=search_term_string",
    },
  };
}

export function buildSoftwareApplicationJsonLd(): Record<string, unknown> {
  const base = getSiteUrl();
  return {
    "@context": "https://schema.org",
    "@type": "SoftwareApplication",
    name: SITE_NAME,
    applicationCategory: "EducationalApplication",
    operatingSystem: "Web",
    url: base,
    inLanguage: "pt-BR",
    description:
      "Aplicação web open source de análise botânica multimodal com envio de duas fotografias, consulta taxonômica Pl@ntNet + GBIF e relatórios científicos estruturados.",
    isAccessibleForFree: true,
    codeRepository: GITHUB_REPO_URL,
  };
}

export interface BreadcrumbItem {
  name: string;
  path: string;
}

export function buildBreadcrumbJsonLd(items: BreadcrumbItem[]): Record<string, unknown> {
  return {
    "@context": "https://schema.org",
    "@type": "BreadcrumbList",
    itemListElement: items.map((item, idx) => ({
      "@type": "ListItem",
      position: idx + 1,
      name: item.name,
      item: absoluteUrl(item.path),
    })),
  };
}
