import Link from "next/link";
import { ArrowRight, ArrowUpRight, Code2 } from "lucide-react";
import { BrandMark } from "@/components/BrandMark";
import { getPublishedArticles } from "@/content/blog/repository";
import { BlogCard } from "@/features/blog/BlogCard";
import { GITHUB_REPO_URL } from "@/lib/seo";

interface ScientificTransparencyAndFooterProps {
  compact?: boolean;
}

export function ScientificTransparencyAndFooter({
  compact = false,
}: ScientificTransparencyAndFooterProps) {
  const recentArticles = compact ? [] : getPublishedArticles().slice(0, 3);

  return (
    <>
      {/* 4.7 Recent Blog Articles Section (Landing page only) */}
      {!compact && recentArticles.length > 0 && (
        <section className="mx-auto max-w-7xl px-4 py-20 sm:px-6 lg:px-8 lg:py-24">
          <div className="flex flex-col justify-between gap-4 md:flex-row md:items-end">
            <div className="max-w-2xl">
              <span className="inline-flex rounded-full bg-leaf-100 px-3 py-1 text-xs font-semibold uppercase tracking-wider text-forest-800">
                Blog Científico
              </span>
              <h2 className="mt-4 font-display text-3xl font-semibold tracking-tight text-forest-950 sm:text-4xl">
                Artigos recentes sobre botânica e fitossanidade.
              </h2>
            </div>
            <Link href="/blog" className="folha-btn-secondary w-fit">
              Ver todos os artigos
              <ArrowUpRight className="h-4 w-4" aria-hidden="true" />
            </Link>
          </div>

          <div className="mt-10 grid gap-6 md:grid-cols-2 lg:grid-cols-3">
            {recentArticles.map((article) => (
              <BlogCard key={article.slug} article={article} />
            ))}
          </div>
        </section>
      )}

      {/* 4.8 Final CTA Banner (Landing page only — Agrone rounded full-bleed banner) */}
      {!compact && (
        <section className="mx-auto max-w-7xl px-4 pb-16 sm:px-6 lg:px-8">
          <div className="relative overflow-hidden rounded-[2rem] bg-forest-950 px-6 py-14 text-center text-white sm:px-12 sm:py-16">
            <div className="absolute inset-0">
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img
                src="/images/hero-canopy.jpg"
                alt=""
                aria-hidden="true"
                loading="lazy"
                className="h-full w-full object-cover opacity-35"
              />
              <div className="absolute inset-0 bg-gradient-to-t from-[#0D3528]/95 via-[#0D3528]/70 to-[#0D3528]/75" />
            </div>

            <div className="relative z-10 mx-auto max-w-2xl">
              <h2 className="font-display text-3xl font-semibold tracking-tight text-white sm:text-5xl">
                Sua próxima descoberta botânica começa aqui.
              </h2>
              <p className="mt-4 text-sm leading-relaxed text-white/80 sm:text-base">
                Crie sua conta gratuita, envie duas fotografias da sua planta e receba um relatório
                organizado com transparência sobre evidências e incertezas.
              </p>
              <div className="mt-8 flex flex-wrap items-center justify-center gap-3">
                <Link
                  href="/cadastro"
                  className="inline-flex items-center gap-2 rounded-full bg-white px-7 py-3.5 text-sm font-semibold text-forest-950 transition hover:bg-leaf-100"
                >
                  Explorar o FolhaLab
                  <ArrowRight className="h-4 w-4" aria-hidden="true" />
                </Link>
                <Link
                  href="/blog"
                  className="inline-flex items-center gap-2 rounded-full border border-white/30 bg-white/10 px-6 py-3.5 text-sm font-medium text-white backdrop-blur-md transition hover:bg-white/20"
                >
                  Ler o blog científico
                </Link>
              </div>
            </div>
          </div>
        </section>
      )}

      {/* Institutional Dark-Forest Footer (Agrone-inspired structure with subtle FolhaLab wordmark) */}
      <footer className="overflow-hidden bg-forest-950 text-white">
        <div className="mx-auto max-w-7xl px-4 pb-8 pt-14 sm:px-6 lg:px-8">
          <div className="grid gap-10 md:grid-cols-2 lg:grid-cols-12">
            <div className="lg:col-span-4">
              <Link href="/" className="flex items-center gap-3">
                <BrandMark className="h-9 w-9" />
                <div>
                  <span className="block font-display text-lg font-semibold text-white">
                    FolhaLab
                  </span>
                  <span className="block text-xs text-leaf-200/80">
                    Entenda sua planta. Cuide melhor.
                  </span>
                </div>
              </Link>
              <p className="mt-4 max-w-sm text-xs leading-relaxed text-white/70">
                Plataforma gratuita e open source de inteligência botânica que combina visão
                computacional, taxonomia científica (Pl@ntNet + GBIF) e IA multimodal com
                transparência sobre seus próprios limites.
              </p>
            </div>

            <div className="lg:col-span-2">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-leaf-200">
                Plataforma
              </h3>
              <ul className="mt-3 space-y-2.5 text-xs text-white/75">
                <li>
                  <Link href="/#funcionalidades" className="hover:text-white">
                    Identificação vegetal
                  </Link>
                </li>
                <li>
                  <Link href="/#como-funciona" className="hover:text-white">
                    Como funciona
                  </Link>
                </li>
                <li>
                  <Link href="/dashboard" className="hover:text-white">
                    Painel autenticado
                  </Link>
                </li>
                <li>
                  <Link href="/cadastro" className="hover:text-white">
                    Criar conta gratuita
                  </Link>
                </li>
              </ul>
            </div>

            <div className="lg:col-span-3">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-leaf-200">
                Conhecimento
              </h3>
              <ul className="mt-3 space-y-2.5 text-xs text-white/75">
                <li>
                  <Link href="/blog" className="hover:text-white">
                    Blog científico
                  </Link>
                </li>
                <li>
                  <Link href="/blog/categoria/morfologia-vegetal" className="hover:text-white">
                    Morfologia vegetal
                  </Link>
                </li>
                <li>
                  <Link href="/blog/categoria/identificacao-de-plantas" className="hover:text-white">
                    Identificação de plantas
                  </Link>
                </li>
                <li>
                  <Link href="/metodologia" className="hover:text-white">
                    Metodologia científica
                  </Link>
                </li>
              </ul>
            </div>

            <div className="lg:col-span-3">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-leaf-200">
                Institucional & Open Source
              </h3>
              <ul className="mt-3 space-y-2.5 text-xs text-white/75">
                <li>
                  <Link href="/privacidade" className="hover:text-white">
                    Política de privacidade
                  </Link>
                </li>
                <li>
                  <Link href="/termos" className="hover:text-white">
                    Termos de uso
                  </Link>
                </li>
                <li>
                  <a
                    href={GITHUB_REPO_URL}
                    target="_blank"
                    rel="noreferrer noopener"
                    className="inline-flex items-center gap-1.5 hover:text-white"
                  >
                    <Code2 className="h-3.5 w-3.5" aria-hidden="true" />
                    Repositório oficial no GitHub
                  </a>
                </li>
                <li>
                  <a
                    href={`${GITHUB_REPO_URL}/issues`}
                    target="_blank"
                    rel="noreferrer noopener"
                    className="hover:text-white"
                  >
                    Contato e comunidade (GitHub Issues)
                  </a>
                </li>
              </ul>
            </div>
          </div>

          <div className="mt-12 flex flex-col items-center justify-between gap-3 border-t border-white/10 pt-6 text-xs text-white/55 sm:flex-row">
            <p>© {new Date().getFullYear()} FolhaLab — Ciência Botânica Open Source.</p>
            <p>Análises visuais não substituem exames laboratoriais ou avaliação agronômica presencial.</p>
          </div>

          <p
            aria-hidden="true"
            className="mt-6 select-none text-center font-display text-[4.5rem] font-semibold leading-none tracking-tight text-white/[0.06] sm:text-[7rem] lg:text-[9.5rem]"
          >
            FolhaLab
          </p>
        </div>
      </footer>
    </>
  );
}
