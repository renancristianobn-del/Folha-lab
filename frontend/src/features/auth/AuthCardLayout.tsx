import Link from "next/link";
import type { ReactNode } from "react";
import { BrandMark } from "@/components/BrandMark";

interface AuthCardLayoutProps {
  title: string;
  subtitle: string;
  children: ReactNode;
  footerText: string;
  footerLinkLabel: string;
  footerLinkHref: string;
}

export function AuthCardLayout({
  title,
  subtitle,
  children,
  footerText,
  footerLinkLabel,
  footerLinkHref,
}: AuthCardLayoutProps) {
  return (
    <div className="flex min-h-screen flex-col bg-graphite-50">
      <header className="border-b border-graphite-200 bg-white">
        <div className="mx-auto flex max-w-6xl items-center justify-between px-6 py-4">
          <Link href="/" className="flex items-center gap-3">
            <BrandMark className="h-9 w-9" />
            <div>
              <span className="block text-base font-semibold tracking-tight text-forest-900">
                FolhaLab
              </span>
              <span className="block text-xs text-graphite-500">
                Entenda sua planta. Cuide melhor.
              </span>
            </div>
          </Link>
          <Link
            href="/"
            className="text-sm font-medium text-graphite-700 transition-colors hover:text-forest-800"
          >
            Voltar ao início
          </Link>
        </div>
      </header>

      <main className="mx-auto flex w-full max-w-md flex-1 flex-col justify-center px-6 py-12">
        <div className="rounded-2xl border border-graphite-200 bg-white p-8 shadow-sm">
          <div className="mb-6 space-y-1.5">
            <h1 className="text-2xl font-semibold tracking-tight text-forest-950">{title}</h1>
            <p className="text-sm text-graphite-500">{subtitle}</p>
          </div>

          {children}

          <p className="mt-6 text-center text-sm text-graphite-500">
            {footerText}{" "}
            <Link
              href={footerLinkHref}
              className="font-medium text-forest-800 underline-offset-4 hover:underline"
            >
              {footerLinkLabel}
            </Link>
          </p>
        </div>
      </main>
    </div>
  );
}
