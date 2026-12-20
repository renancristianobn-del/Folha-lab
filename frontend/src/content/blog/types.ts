export interface BlogCategory {
  slug: string;
  name: string;
  description: string;
}

export interface BlogArticleSection {
  heading: string;
  level?: 2 | 3;
  paragraphs: string[];
  bullets?: string[];
  callout?: {
    title: string;
    body: string;
  };
}

export interface BlogReference {
  label: string;
  organization: string;
  url: string;
}

export interface BlogArticle {
  slug: string;
  title: string;
  seoTitle: string;
  metaDescription: string;
  excerpt: string;
  categorySlug: string;
  tags: string[];
  coverImage: string;
  coverAlt: string;
  published: boolean;
  publishedAt: string; // ISO date YYYY-MM-DD
  updatedAt?: string;
  readingMinutes: number;
  authorName: string;
  authorRole: string;
  sections: BlogArticleSection[];
  references: BlogReference[];
}
