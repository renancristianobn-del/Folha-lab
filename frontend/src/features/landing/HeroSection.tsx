"use client";

import Image from "next/image";
import Link from "next/link";
import { useEffect, useState } from "react";
import { ArrowUpRight, Leaf, ShieldCheck, Microscope } from "lucide-react";
import { fetchCurrentUser } from "@/services/auth";

const HERO_TAGS = [
  "Identificação Pl@ntNet + GBIF",
  "Triagem visual de folhas",
  "Remoção automática de EXIF",
  "Open Source · PostgreSQL",
];

export function HeroSection() {
  const [analyzeHref, setAnalyzeHref] = useState("/cadastro");

  useEffect(() => {
    let active = true;
    fetchCurrentUser()
      .then(() => {
        if (active) setAnalyzeHref("/dashboard?tab=nova-analise");
      })
      .catch(() => {
        if (active) setAnalyzeHref("/cadastro");
      });
    return () => {
      active = false;
    };
  }, []);

  return (
    <section id="inicio" className="mx-auto max-w-6xl px-4 pb-12 pt-6 sm:px-6 sm:pt-8">
      <div className="relative overflow-hidden rounded-[28px] border border-forest-900/15 bg-forest-950 shadow-sm">
        <div className="absolute inset-0">
          <Image
            src="/images/hero-botanical.jpg"
            alt="Folhagens saudáveis de Monstera deliciosa e samambaia em vasos cerâmicos sob luz natural"
            fill
            priority
            sizes="(max-width: 1200px) 100vw, 1152px"
            className="object-cover object-center opacity-50"
          />
          <div className="absolute inset-0 bg-gradient-to-r from-forest-950/92 via-forest-950/75 to-forest-950/35" />
        </div>

        <div className="relative z-10 grid gap-10 px-6 py-14 sm:px-10 lg:grid-cols-12 lg:px-14 lg:py-20">
          <div className="space-y-6 lg:col-span-7">
            <div className="inline-flex items-center gap-2 rounded-full border border-white/20 bg-white/10 px-3.5 py-1.5 text-xs font-medium text-leaf-100 backdrop-blur-sm">
              <Leaf className="h-3.5 w-3.5 text-leaf-500" aria-hidden="true" />
              Plataforma Open Source de Inteligência Botânica
            </div>

            <h1 className="text-3xl font-semibold leading-[1.12] tracking-tight text-white sm:text-5xl">
              Conheça melhor suas plantas.{" "}
              <span className="text-leaf-500">Cuide delas com inteligência.</span>
            </h1>

            <p className="max-w-xl text-base leading-relaxed text-white/85 sm:text-lg">
              Identifique espécies, analise sinais visuais de saúde e descubra informações para
              cuidar melhor do seu cultivo, utilizando tecnologia e conhecimento botânico.
            </p>

            <div className="flex flex-wrap items-center gap-3 pt-2">
              <Link
                href={analyzeHref}
                className="inline-flex items-center gap-3 rounded-full bg-leaf-600 py-2 pl-6 pr-2 text-sm font-medium text-white shadow-sm transition hover:bg-leaf-500"
              >
                <span>Analisar minha planta</span>
                <span className="flex h-8 w-8 items-center justify-center rounded-full bg-white text-forest-950">
                  <ArrowUpRight className="h-4 w-4" aria-hidden="true" />
                </span>
              </Link>
              <a
                href="#como-funciona"
                className="inline-flex items-center gap-2 rounded-full border border-white/25 bg-white/10 px-6 py-3 text-sm font-medium text-white backdrop-blur-sm transition hover:bg-white/20"
              >
                Conhecer a plataforma
              </a>
            </div>
          </div>

          <div className="flex flex-col justify-end lg:col-span-5">
            <div className="rounded-2xl border border-white/15 bg-forest-950/70 p-5 text-white backdrop-blur-md">
              <p className="text-xs font-semibold uppercase tracking-[0.16em] text-leaf-500">
                Base científica aberta
              </p>
              <div className="mt-3 space-y-3 text-xs leading-relaxed text-white/85">
                <div className="flex items-start gap-2.5">
                  <Microscope className="mt-0.5 h-4 w-4 shrink-0 text-leaf-500" aria-hidden="true" />
                  <span>
                    Identificação botânica integrada ao Pl@ntNet com normalização taxonômica GBIF.
                  </span>
                </div>
                <div className="flex items-start gap-2.5">
                  <ShieldCheck
                    className="mt-0.5 h-4 w-4 shrink-0 text-leaf-500"
                    aria-hidden="true"
                  />
                  <span>
                    Separação explícita entre observação visual, hipótese e limitações fotográficas.
                  </span>
                </div>
              </div>
            </div>
          </div>
        </div>

        <div className="relative z-10 border-t border-white/15 bg-forest-950/75 px-6 py-4 backdrop-blur-sm sm:px-10 lg:px-14">
          <div className="flex flex-wrap items-center gap-2">
            {HERO_TAGS.map((tag) => (
              <span
                key={tag}
                className="rounded-full border border-white/15 bg-white/10 px-3 py-1 text-xs font-medium text-white/90"
              >
                {tag}
              </span>
            ))}
          </div>
        </div>
      </div>
    </section>
  );
}
