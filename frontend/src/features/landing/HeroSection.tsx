"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { ArrowRight, ArrowUpRight, Camera, Database, Microscope, Sprout } from "lucide-react";
import { fetchCurrentUser } from "@/services/auth";

export function HeroSection() {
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

  const primaryHref = isAuthenticated ? "/dashboard" : "/cadastro";

  return (
    <section id="inicio" className="mx-auto max-w-7xl px-4 pt-5 sm:px-6 lg:px-8 lg:pt-7">
      <div className="relative overflow-hidden rounded-[2rem] border border-forest-950/10 bg-forest-950 shadow-sm">
        {/* Full-bleed botanical photography */}
        <div className="absolute inset-0">
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img
            src="/images/hero-canopy.jpg"
            alt="Paisagem vegetal exuberante sob luz natural representando ciência e botânica no FolhaLab"
            className="h-full w-full object-cover object-center"
          />
          <div className="absolute inset-0 bg-gradient-to-r from-[#0D3528]/92 via-[#0D3528]/72 to-[#0D3528]/30" />
          <div className="absolute inset-0 bg-gradient-to-t from-[#0D3528]/85 via-transparent to-[#0D3528]/25" />
        </div>

        <div className="relative z-10 flex flex-col justify-between px-6 py-12 sm:px-10 sm:py-16 lg:min-h-[600px] lg:px-14 lg:py-16">
          {/* Top row: Editorial headline + scientific badge */}
          <div className="grid items-start gap-8 lg:grid-cols-12">
            <div className="max-w-2xl lg:col-span-8">
              <span className="inline-flex items-center gap-2 rounded-full border border-white/20 bg-white/10 px-3.5 py-1.5 text-xs font-medium text-leaf-100 backdrop-blur-md">
                <Sprout className="h-3.5 w-3.5 text-leaf-200" aria-hidden="true" />
                Plataforma Open Source de Inteligência Botânica
              </span>

              <h1 className="mt-5 font-display text-4xl font-semibold leading-[1.08] tracking-tight text-white sm:text-5xl lg:text-[3.65rem]">
                Descubra o mundo das plantas com inteligência e ciência.
              </h1>

              <p className="mt-5 max-w-xl text-base leading-relaxed text-white/85 sm:text-lg">
                Identifique espécies vegetais, explore características morfológicas e investigue
                possíveis alterações fitossanitárias com uma plataforma de análise botânica
                assistida por inteligência artificial.
              </p>

              <div className="mt-8 flex flex-wrap items-center gap-3">
                <Link
                  href={primaryHref}
                  className="inline-flex items-center justify-center gap-2 rounded-full bg-white px-6 py-3.5 text-sm font-semibold text-forest-950 shadow-sm transition hover:bg-leaf-100"
                >
                  Começar uma análise
                  <ArrowRight className="h-4 w-4" aria-hidden="true" />
                </Link>
                <a
                  href="#apresentacao"
                  className="inline-flex items-center justify-center gap-2 rounded-full border border-white/30 bg-white/10 px-6 py-3.5 text-sm font-medium text-white backdrop-blur-md transition hover:bg-white/20"
                >
                  Conhecer a plataforma
                </a>
              </div>
            </div>

            {/* Subtle right-side scientific callout card (Agrone editorial balance, zero fake stats) */}
            <div className="hidden lg:col-span-4 lg:flex lg:justify-end">
              <div className="w-72 rounded-3xl border border-white/20 bg-[#176B45]/85 p-5 text-white backdrop-blur-md">
                <div className="flex items-center justify-between">
                  <span className="text-[11px] font-semibold uppercase tracking-wider text-leaf-100">
                    Para dois públicos
                  </span>
                  <span className="flex h-8 w-8 items-center justify-center rounded-full bg-white/15">
                    <Microscope className="h-4 w-4 text-white" aria-hidden="true" />
                  </span>
                </div>
                <p className="mt-3 font-display text-lg font-semibold leading-snug">
                  Rigor para pesquisa, clareza para o cultivo diário.
                </p>
                <p className="mt-2 text-xs leading-relaxed text-white/80">
                  Projetado para botânicos, agrônomos, estudantes e cultivadores — separando
                  evidências visuais, hipóteses e limitações da fotografia.
                </p>
                <Link
                  href="/metodologia"
                  className="mt-4 inline-flex items-center gap-1.5 text-xs font-semibold text-leaf-100 hover:text-white"
                >
                  Ler metodologia científica
                  <ArrowUpRight className="h-3.5 w-3.5" aria-hidden="true" />
                </Link>
              </div>
            </div>
          </div>

          {/* Bottom floating dual highlight cards (Agrone-inspired, real FolhaLab capabilities) */}
          <div className="mt-10 grid gap-4 md:grid-cols-2 lg:mt-14">
            <div className="flex items-center gap-4 rounded-2xl border border-white/20 bg-white/95 p-4 text-forest-950 shadow-sm backdrop-blur-md">
              <div className="relative h-20 w-24 shrink-0 overflow-hidden rounded-xl bg-graphite-100">
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img
                  src="/images/feature-morphology.jpg"
                  alt="Fotografia macro de folha verde destacando nervuras e margens"
                  className="h-full w-full object-cover"
                />
              </div>
              <div className="min-w-0 flex-1">
                <div className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-forest-800">
                  <Camera className="h-3.5 w-3.5" aria-hidden="true" />
                  Dupla Fotografia A + B
                </div>
                <p className="mt-1 text-sm font-semibold text-forest-950">
                  Detalhe foliar + visão geral da planta
                </p>
                <p className="mt-0.5 text-xs leading-relaxed text-graphite-600">
                  Combina textura, nervuras e margens com o porte completo para reduzir ambiguidades
                  taxonômicas.
                </p>
              </div>
            </div>

            <div className="flex items-center gap-4 rounded-2xl border border-white/20 bg-white/95 p-4 text-forest-950 shadow-sm backdrop-blur-md">
              <div className="relative h-20 w-24 shrink-0 overflow-hidden rounded-xl bg-graphite-100">
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img
                  src="/images/feature-cultivation.jpg"
                  alt="Ambiente de cultivo iluminado com plantas saudáveis"
                  className="h-full w-full object-cover"
                />
              </div>
              <div className="min-w-0 flex-1">
                <div className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-forest-800">
                  <Database className="h-3.5 w-3.5" aria-hidden="true" />
                  Pl@ntNet + GBIF + IA Multimodal
                </div>
                <p className="mt-1 text-sm font-semibold text-forest-950">
                  Relatório estruturado em 4 etapas
                </p>
                <p className="mt-0.5 text-xs leading-relaxed text-graphite-600">
                  Valida nomenclatura aceita no GBIF e separa observação visual de hipótese — sem
                  prometer certezas infalíveis.
                </p>
              </div>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
