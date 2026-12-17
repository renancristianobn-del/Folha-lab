import type { Metadata } from "next";
import "@/styles/globals.css";

export const metadata: Metadata = {
  title: "FolhaLab — Entenda sua planta. Cuide melhor.",
  description:
    "Plataforma open source de inteligência botânica com visão computacional, IA multimodal e bases científicas sobre PostgreSQL.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="pt-BR">
      <body className="min-h-screen font-sans selection:bg-leaf-100 selection:text-forest-900">
        {children}
      </body>
    </html>
  );
}
