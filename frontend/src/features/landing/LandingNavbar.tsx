"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { ArrowRight, Menu, X } from "lucide-react";
import { BrandMark } from "@/components/BrandMark";
import { fetchCurrentUser } from "@/services/auth";

const NAV_LINKS = [
  { label: "Início", href: "/#inicio" },
  { label: "Funcionalidades", href: "/#funcionalidades" },
  { label: "Como funciona", href: "/#como-funciona" },
  { label: "Metodologia", href: "/metodologia" },
  { label: "Blog", href: "/blog" },
];

export function LandingNavbar() {
  const [mobileOpen, setMobileOpen] = useState(false);
  const [isAuthenticated, setIsAuthenticated] = useState(false);

  useEffect(() => {
    let active = true;
    void fetchCurrentUser()
      .then(() => {
        if (active) setIsAuthenticated(true);
      })
      .catch(() => {
        if (active) setIsAuthenticated(false);
      });
    return () => {
      active = false;
    };
  }, []);

  return (
    <header className="sticky top-0 z-40 border-b border-graphite-200/80 bg-canvas/90 backdrop-blur-md">
      <div className="mx-auto flex max-w-7xl items-center justify-between gap-4 px-4 py-3.5 sm:px-6 lg:px-8">
        <Link href="/" className="flex items-center gap-2.5">
          <BrandMark className="h-9 w-9 shrink-0" />
          <div>
            <span className="block font-display text-lg font-semibold leading-none tracking-tight text-forest-950">
              FolhaLab
            </span>
            <span className="mt-0.5 block text-[11px] font-medium text-graphite-500">
              Inteligência Botânica
            </span>
          </div>
        </Link>

        <nav
          aria-label="Navegação principal"
          className="hidden items-center gap-1 rounded-full border border-graphite-200/90 bg-white/90 px-2 py-1.5 shadow-[0_1px_2px_rgba(13,53,40,0.04)] md:flex"
        >
          {NAV_LINKS.map((item) => (
            <Link
              key={item.href}
              href={item.href}
              className="rounded-full px-3.5 py-1.5 text-xs font-medium text-graphite-700 transition hover:bg-leaf-100/70 hover:text-forest-950 lg:text-sm"
            >
              {item.label}
            </Link>
          ))}
        </nav>

        <div className="hidden items-center gap-2.5 md:flex">
          {isAuthenticated ? (
            <Link href="/dashboard" className="folha-btn-primary text-xs lg:text-sm">
              Ir para o painel
              <ArrowRight className="h-4 w-4" aria-hidden="true" />
            </Link>
          ) : (
            <>
              <Link
                href="/login"
                className="rounded-full px-4 py-2 text-xs font-medium text-graphite-700 transition hover:bg-white hover:text-forest-950 lg:text-sm"
              >
                Entrar
              </Link>
              <Link href="/cadastro" className="folha-btn-primary text-xs lg:text-sm">
                Começar gratuitamente
                <ArrowRight className="h-4 w-4" aria-hidden="true" />
              </Link>
            </>
          )}
        </div>

        <button
          type="button"
          aria-label={mobileOpen ? "Fechar menu" : "Abrir menu"}
          aria-expanded={mobileOpen}
          onClick={() => setMobileOpen((prev) => !prev)}
          className="inline-flex items-center justify-center rounded-full border border-graphite-200 bg-white p-2 text-forest-950 md:hidden"
        >
          {mobileOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
        </button>
      </div>

      {mobileOpen && (
        <div className="border-t border-graphite-200 bg-white px-4 py-4 md:hidden">
          <nav aria-label="Navegação mobile" className="flex flex-col gap-1">
            {NAV_LINKS.map((item) => (
              <Link
                key={item.href}
                href={item.href}
                onClick={() => setMobileOpen(false)}
                className="rounded-xl px-3.5 py-2.5 text-sm font-medium text-graphite-800 hover:bg-leaf-100/60 hover:text-forest-950"
              >
                {item.label}
              </Link>
            ))}
          </nav>

          <div className="mt-4 flex flex-col gap-2 border-t border-graphite-200 pt-4">
            {isAuthenticated ? (
              <Link
                href="/dashboard"
                onClick={() => setMobileOpen(false)}
                className="folha-btn-primary w-full"
              >
                Ir para o painel
              </Link>
            ) : (
              <>
                <Link
                  href="/login"
                  onClick={() => setMobileOpen(false)}
                  className="folha-btn-secondary w-full"
                >
                  Entrar
                </Link>
                <Link
                  href="/cadastro"
                  onClick={() => setMobileOpen(false)}
                  className="folha-btn-primary w-full"
                >
                  Começar gratuitamente
                </Link>
              </>
            )}
          </div>
        </div>
      )}
    </header>
  );
}
