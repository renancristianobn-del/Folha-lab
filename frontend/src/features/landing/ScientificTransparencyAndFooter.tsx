import Link from "next/link";
import { ShieldAlert, ArrowRight, Code2 } from "lucide-react";
import { BrandMark } from "@/components/BrandMark";

const SCIENTIFIC_PRINCIPLES = [
  {
    title: "Dependência da qualidade fotográfica",
    text: "Foco, iluminação natural, enquadramento das folhas e ausência de obstruções impactam diretamente a identificação.",
  },
  {
    title: "Incerteza explicitada",
    text: "Quando a confiança é insuficiente, o FolhaLab informa claramente que a identificação não foi conclusiva em vez de chutar uma espécie.",
  },
  {
    title: "Não substitui exames presenciais",
    text: "A análise visual apoia o cuidado diário, mas não substitui exames fitopatológicos laboratoriais nem consultoria agronômica presencial.",
  },
  {
    title: "Medições físicas exigem instrumentos",
    text: "Nenhuma fotografia mede diretamente pH, umidade percentual, salinidade ou composição química do solo.",
  },
];

export function ScientificTransparencyAndFooter() {
  return (
    <>
      <section className="mx-auto max-w-6xl px-6 py-14 lg:py-16">
        <div className="rounded-3xl border border-graphite-200 bg-white p-8 sm:p-10">
          <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
            <div className="space-y-1.5">
              <div className="inline-flex items-center gap-2 text-xs font-semibold uppercase tracking-[0.18em] text-forest-800">
                <ShieldAlert className="h-4 w-4 text-leaf-600" aria-hidden="true" />
                Transparência científica
              </div>
              <h2 className="text-2xl font-semibold tracking-tight text-forest-950 sm:text-3xl">
                Tecnologia honesta sobre seus próprios limites.
              </h2>
            </div>
          </div>

          <div className="mt-8 grid gap-5 sm:grid-cols-2">
            {SCIENTIFIC_PRINCIPLES.map((item) => (
              <div
                key={item.title}
                className="rounded-2xl border border-graphite-200/90 bg-graphite-50/70 p-5"
              >
                <h3 className="text-sm font-semibold text-forest-950">{item.title}</h3>
                <p className="mt-1.5 text-sm leading-relaxed text-graphite-700">{item.text}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      <section className="mx-auto max-w-6xl px-6 pb-14 lg:pb-16">
        <div className="rounded-3xl bg-forest-900 px-8 py-14 text-center text-white sm:px-14">
          <h2 className="text-3xl font-semibold tracking-tight sm:text-4xl">
            Comece a descobrir mais sobre suas plantas.
          </h2>
          <p className="mx-auto mt-3 max-w-xl text-sm leading-relaxed text-leaf-100/90 sm:text-base">
            Crie sua conta gratuita para enviar fotografias, consultar identificações taxonômicas e
            construir o histórico do seu cultivo.
          </p>
          <div className="mt-7 flex flex-wrap justify-center gap-3">
            <Link
              href="/cadastro"
              className="inline-flex items-center gap-2 rounded-full bg-white px-6 py-3 text-sm font-semibold text-forest-950 transition hover:bg-leaf-100"
            >
              Criar conta gratuitamente
              <ArrowRight className="h-4 w-4" aria-hidden="true" />
            </Link>
            <Link
              href="/login"
              className="inline-flex items-center gap-2 rounded-full border border-white/25 px-6 py-3 text-sm font-medium text-white transition hover:bg-white/10"
            >
              Já tenho conta
            </Link>
          </div>
        </div>
      </section>

      <footer className="border-t border-graphite-200 bg-white">
        <div className="mx-auto grid max-w-6xl gap-10 px-6 py-12 md:grid-cols-12">
          <div className="space-y-3 md:col-span-5">
            <div className="flex items-center gap-3">
              <BrandMark className="h-8 w-8" />
              <span className="text-base font-semibold text-forest-950">FolhaLab</span>
            </div>
            <p className="max-w-sm text-sm leading-relaxed text-graphite-600">
              Entenda sua planta. Cuide melhor. Plataforma open source de inteligência botânica
              construída com FastAPI, Next.js e PostgreSQL.
            </p>
            <a
              href="https://github.com/renancristianobn-del/Folha-lab"
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-2 text-sm font-medium text-forest-800 hover:underline"
            >
              <Code2 className="h-4 w-4" aria-hidden="true" />
              Repositório oficial no GitHub
            </a>
          </div>

          <div className="space-y-2.5 text-sm md:col-span-3">
            <p className="font-semibold text-forest-950">Navegação</p>
            <ul className="space-y-2 text-graphite-600">
              <li>
                <a href="#inicio" className="hover:text-forest-800">
                  Início
                </a>
              </li>
              <li>
                <a href="#como-funciona" className="hover:text-forest-800">
                  Como funciona
                </a>
              </li>
              <li>
                <a href="#funcionalidades" className="hover:text-forest-800">
                  Funcionalidades
                </a>
              </li>
              <li>
                <Link href="/login" className="hover:text-forest-800">
                  Entrar
                </Link>
              </li>
              <li>
                <Link href="/cadastro" className="hover:text-forest-800">
                  Criar conta
                </Link>
              </li>
            </ul>
          </div>

          <div className="space-y-2.5 text-sm md:col-span-4">
            <p className="font-semibold text-forest-950">Open Source &amp; Privacidade</p>
            <ul className="space-y-2 text-graphite-600">
              <li>Licença MIT · Código aberto auditável</li>
              <li>
                Privacidade: metadados EXIF são removidos das fotografias e análises são isoladas
                por usuário autenticado.
              </li>
              <li>
                Termos de uso: uso informativo e educativo; não substitui laudo agronômico ou
                laboratorial.
              </li>
            </ul>
          </div>
        </div>

        <div className="border-t border-graphite-200/80 bg-graphite-50">
          <div className="mx-auto flex max-w-6xl flex-col gap-2 px-6 py-4 text-xs text-graphite-500 sm:flex-row sm:items-center sm:justify-between">
            <span>© 2026 FolhaLab · Plataforma Open Source (MIT)</span>
            <span>PostgreSQL · FastAPI · Next.js · Pl@ntNet · GBIF</span>
          </div>
        </div>
      </footer>
    </>
  );
}
