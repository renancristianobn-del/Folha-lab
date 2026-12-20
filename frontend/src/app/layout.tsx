import type { Metadata, Viewport } from "next";
import { GOOGLE_SITE_VERIFICATION, SITE_NAME, getSiteUrl } from "@/lib/seo";
import "@/styles/globals.css";

const siteUrl = getSiteUrl();

export const viewport: Viewport = {
  themeColor: "#176B45",
  width: "device-width",
  initialScale: 1,
};

export const metadata: Metadata = {
  metadataBase: new URL(siteUrl),
  title: {
    default: `${SITE_NAME} — Inteligência Botânica, Identificação e Ciência Vegetal`,
    template: `%s | ${SITE_NAME}`,
  },
  description:
    "Identifique espécies vegetais, explore características morfológicas e investigue possíveis alterações fitossanitárias com uma plataforma open source de análise botânica assistida por IA.",
  applicationName: SITE_NAME,
  keywords: [
    "identificação de plantas",
    "botânica",
    "morfologia vegetal",
    "fitossanidade",
    "inteligência artificial botânica",
    "Pl@ntNet",
    "GBIF",
    "FolhaLab",
  ],
  authors: [{ name: "FolhaLab" }],
  creator: SITE_NAME,
  publisher: SITE_NAME,
  verification: {
    google: GOOGLE_SITE_VERIFICATION,
  },
  alternates: {
    canonical: "/",
  },
  openGraph: {
    type: "website",
    locale: "pt_BR",
    url: siteUrl,
    siteName: SITE_NAME,
    title: `${SITE_NAME} — Descubra o mundo das plantas com inteligência e ciência`,
    description:
      "Plataforma open source de inteligência botânica com dupla fotografia, reconciliação taxonômica Pl@ntNet + GBIF e análise multimodal em 4 etapas.",
    images: [
      {
        url: "/images/hero-canopy.jpg",
        width: 1200,
        height: 675,
        alt: "FolhaLab — Plataforma de inteligência botânica e ciência vegetal",
      },
    ],
  },
  twitter: {
    card: "summary_large_image",
    title: `${SITE_NAME} — Inteligência Botânica e Ciência Vegetal`,
    description:
      "Identifique espécies vegetais, explore morfologia foliar e investigue alterações fitossanitárias com transparência científica.",
    images: ["/images/hero-canopy.jpg"],
  },
  robots: {
    index: true,
    follow: true,
    googleBot: {
      index: true,
      follow: true,
      "max-image-preview": "large",
      "max-snippet": -1,
    },
  },
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="pt-BR">
      <head>
        <link rel="preconnect" href="https://fonts.googleapis.com" />
        <link rel="preconnect" href="https://fonts.gstatic.com" crossOrigin="anonymous" />
        {/* eslint-disable-next-line @next/next/no-page-custom-font */}
        <link
          href="https://fonts.googleapis.com/css2?family=Fraunces:opsz,wght@9..144,500;9..144,600;9..144,700&family=Plus+Jakarta+Sans:wght@400;500;600;700&display=swap"
          rel="stylesheet"
        />
      </head>
      <body className="min-h-screen bg-canvas font-sans text-graphite-900 selection:bg-leaf-100 selection:text-forest-950">
        {children}
      </body>
    </html>
  );
}
