import Link from "next/link";
import type { ReactNode } from "react";
import { ArrowLeft } from "lucide-react";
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
    <div className="relative flex min-h-screen flex-col overflow-hidden bg-forest-950">
      {/* Nature backdrop inspired by reference with accessible contrast scrim */}
      <div className="pointer-events-none absolute inset-0">
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img
          src="/images/feature-cultivation.jpg"
          alt=""
          aria-hidden="true"
          className="h-full w-full object-cover"
        />
        <div className="absolute inset-0 bg-gradient-to-br from-[#0D3528]/80 via-[#0D3528]/60 to-[#176B45]/55" />
      </div>

      <header className="relative z-10 border-b border-white/15 bg-forest-950/35 backdrop-blur-md">
        <div className="mx-auto flex max-w-6xl items-center justify-between px-6 py-4">
          <Link href="/" className="flex items-center gap-3">
            <BrandMark className="h-9 w-9" />
            <div>
              <span className="block font-display text-base font-semibold tracking-tight text-white">
                FolhaLab
              </span>
              <span className="block text-xs text-leaf-100/80">
                Entenda sua planta. Cuide melhor.
              </span>
            </div>
          </Link>
          <Link
            href="/"
            className="inline-flex items-center gap-1.5 rounded-full border border-white/25 bg-white/10 px-4 py-1.5 text-xs font-medium text-white backdrop-blur transition hover:bg-white/20"
          >
            <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />
            Voltar ao início
          </Link>
        </div>
      </header>

      <main className="relative z-10 mx-auto flex w-full max-w-md flex-1 flex-col justify-center px-6 py-12">
        <div className="rounded-3xl border border-white/35 bg-white/95 p-8 shadow-xl backdrop-blur-xl">
          <div className="mb-6 space-y-1.5">
            <h1 className="font-display text-2xl font-semibold tracking-tight text-forest-950">
              {title}
            </h1>
            <p className="text-sm text-graphite-600">{subtitle}</p>
          </div>

          {children}

          <p className="mt-6 text-center text-sm text-graphite-600">
            {footerText}{" "}
            <Link
              href={footerLinkHref}
              className="font-semibold text-forest-800 underline-offset-4 hover:underline"
            >
              {footerLinkLabel}
            </Link>
          </p>
        </div>
      </main>
    </div>
  );
}
