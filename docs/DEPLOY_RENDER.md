# Guia de Deploy e Produção — Vercel + Render + Neon + ImageKit

Este documento descreve a configuração real de produção do **FolhaLab** e a transição segura entre domínios padrão de preview (`*.vercel.app` / `*.onrender.com`) e os domínios oficiais (`https://www.folhalab.com.br` e `https://api.folhalab.com.br`).

---

## 1. Arquitetura de Produção

| Camada | Plataforma | Root Directory | Responsabilidade |
| --- | --- | --- | --- |
| **Frontend** | Vercel | `frontend` | Next.js 15 + React 19 + TypeScript (landing page, auth, workspace). |
| **Backend** | Render (Web Service) | `backend` | Python 3.11 + FastAPI + Uvicorn (auth, upload Pillow, Pl@ntNet/GBIF, Gemini/Grok, ImageKit). |
| **Banco de Dados** | Neon PostgreSQL | — | Banco `neondb` (PostgreSQL 18.7, SSL `require`, migrations Alembic). |
| **Armazenamento** | ImageKit | — | Armazenamento externo oficial de imagens **privadas** (`is_private_file=True`, `STORAGE_BACKEND=imagekit`) via SDK oficial `imagekitio`. |

---

## 2. Configuração do Backend na Render (`rootDir: backend`)

| Campo Render | Valor |
| --- | --- |
| **Runtime** | Python `3.11.9` (fixado via `backend/.python-version` e `PYTHON_VERSION=3.11.9`, evitando seleção automática de Python 3.14; `requires-python = ">=3.11,<3.13"`) |
| **Root Directory** | `backend` |
| **Build Command** | `pip install --upgrade pip && pip install .` |
| **Pre-Deploy Command** | `alembic upgrade head` *(usa `../database/migrations` do monorepo)* |
| **Start Command** | `uvicorn app.main:app --host 0.0.0.0 --port $PORT --proxy-headers` |
| **Health Check Path** | `/api/v1/health` *(liveness rápido; `/api/v1/health/db` disponível para readiness Neon)* |

### Proxy Reverso e Anti-Spoofing (`TRUST_PROXY_HEADERS`)
- A Render termina TLS na borda e encaminha tráfego HTTP interno para o container Uvicorn com `X-Forwarded-For` e `X-Forwarded-Proto`.
- Em desenvolvimento local (`TRUST_PROXY_HEADERS=false`, padrão), o backend **ignora** `X-Forwarded-For` enviado pelo cliente, impedindo spoofing de IP no rate limiter de login.
- Na Render, habilite `TRUST_PROXY_HEADERS=true` **junto** com `--proxy-headers` no Uvicorn, pois a Render sobrescreve/anexa o IP real no proxy de borda confiável.

---

## 3. Variáveis de Ambiente Separadas por Plataforma

### A. Variáveis Exclusivas da Render (Backend) — Obrigatórias

| Variável | Descrição / Exemplo Seguro |
| --- | --- |
| `PYTHON_VERSION` | `3.11.9` |
| `APP_ENV` | `production` *(ativa guardas de startup para segredo forte, `APP_DEBUG=false` e cookies `Secure`)* |
| `APP_DEBUG` | `false` |
| `DATABASE_TARGET` | `neon` |
| `DATABASE_URL_NEON` | `postgresql+psycopg://USER:PASSWORD@ENDPOINT.neon.tech/neondb?sslmode=require` |
| `AUTH_SECRET_KEY` | Chave criptográfica aleatória com ≥ 48 caracteres (`python -c "import secrets; print(secrets.token_urlsafe(48))"`) |
| `CORS_ORIGINS` | Origem HTTPS exata do frontend (ex.: `https://www.folhalab.com.br` — **nunca** `*`) |
| `AUTH_COOKIE_SAMESITE` | `lax` com domínios `folhalab.com.br` **ou** `none` enquanto usar `*.vercel.app` ↔ `*.onrender.com` |
| `AUTH_COOKIE_SECURE` | `true` |
| `TRUST_PROXY_HEADERS` | `true` |

### B. Variáveis Exclusivas da Render — Integrações de Botânica & IA Multimodal

*(Modelos multimodais verificados na documentação oficial `ai.google.dev` e `docs.x.ai` em `2026-12-18`; totalmente configuráveis via env sem rebuild.)*

| Variável | Obrigatória? | Padrão / Valor |
| --- | --- | --- |
| `PLANTNET_API_KEY` | Recomendada | Chave Pl@ntNet v2 (se vazia, identificação retorna `inconclusive` com segurança) |
| `GEMINI_API_KEY` | Recomendada | Chave oficial Google AI Studio / Gemini (enviada via header `x-goog-api-key`) |
| `XAI_API_KEY` | Opcional (fallback) | Chave oficial xAI / Grok (acionada **somente** em falha técnica do Gemini) |
| `AI_PRIMARY_PROVIDER` | Opcional | `gemini` |
| `AI_FALLBACK_ENABLED` | Opcional | `true` |
| `AI_MODEL_GEMINI` | Opcional | `gemini-3.8-flash` |
| `AI_MODEL_GROK` | Opcional | `grok-4.7` |
| `AI_REQUEST_TIMEOUT_SECONDS` | Opcional | `15` *(mantém o pior caso com fallback abaixo do limite do proxy Render)* |
| `AI_MAX_RETRIES` | Opcional | `1` |
| `AI_MAX_OUTPUT_TOKENS` | Opcional | `1200` |

### C. Variáveis Exclusivas da Render — ImageKit (Armazenamento Externo Oficial)

Em desenvolvimento local e testes automatizados, utilize `STORAGE_BACKEND=local`. Em produção na Render, utilize `STORAGE_BACKEND=imagekit` com as credenciais abaixo (todas privadas no backend):

| Variável | Obrigatória quando `imagekit`? | Descrição |
| --- | --- | --- |
| `STORAGE_BACKEND` | Sim (`imagekit`) | `local` (desenvolvimento/testes) ou `imagekit` (produção) |
| `IMAGEKIT_PRIVATE_KEY` | Sim | Chave privada ImageKit (exclusiva do backend; nunca logada ou enviada ao frontend) |
| `IMAGEKIT_PUBLIC_KEY` | Sim | Chave pública da conta ImageKit |
| `IMAGEKIT_URL_ENDPOINT` | Sim | Endpoint HTTPS da conta (ex.: `https://ik.imagekit.io/<seu_id>`) |
| `IMAGEKIT_TIMEOUT_SECONDS` | Opcional (`15`) | Timeout HTTP para uploads, exclusões e leitura assinada (`2` a `60` s) |
| `IMAGEKIT_SIGNED_URL_EXPIRE_SECONDS` | Opcional (`300`) | Validade das URLs assinadas de curta duração (`30` a `3600` s) |

> **Privacidade e segurança:** Todas as fotos são enviadas com `is_private_file=True` sob `/folhalab/analyses/<user_id>/<analysis_id>/<image_id>.jpg` (sem PII ou nome original do arquivo). A entrega ao usuário acontece exclusivamente via `GET /api/v1/analyses/{id}/images/{img_id}` após validação de sessão e propriedade (`user_id`), fazendo download interno autenticado com URL assinada de curta duração (`ik-t` + `ik-s`). Não existe fallback silencioso para disco local quando `STORAGE_BACKEND=imagekit` falha.

### D. Variáveis Públicas da Vercel (Frontend — `rootDir: frontend`)

> **Nunca** cadastre API keys de IA, senhas de banco ou `IMAGEKIT_PRIVATE_KEY` com prefixo `NEXT_PUBLIC_`.

| Variável | Produção Final | Preview (antes do domínio próprio) |
| --- | --- | --- |
| `NEXT_PUBLIC_API_URL` | `https://api.folhalab.com.br` | `https://<servico-backend>.onrender.com` |
| `NEXT_PUBLIC_APP_NAME` | `FolhaLab` | `FolhaLab` |

---

## 4. Cookies, CORS e CSRF: Domínio Próprio vs. Domínios Padrão

### Cenário A — Arquitetura Final (`https://www.folhalab.com.br` ↔ `https://api.folhalab.com.br`)
- `.com.br` é um sufixo público (Public Suffix List); logo, `www.folhalab.com.br` e `api.folhalab.com.br` pertencem ao **mesmo site registrável** (`folhalab.com.br`) — são *cross-origin*, mas **same-site**.
- **Configuração recomendada (mais segura e compatível com Safari/ITP):**
  - `CORS_ORIGINS=https://www.folhalab.com.br` (configurar redirect 308 de `folhalab.com.br` → `www.folhalab.com.br` na Vercel).
  - `AUTH_COOKIE_SAMESITE=lax`
  - `AUTH_COOKIE_SECURE=true`
  - `AUTH_COOKIE_DOMAIN` **vazia** (cookie *host-only* restrito estritamente a `api.folhalab.com.br`, sem vazar para outros subdomínios).
- **Proteção CSRF ativa:** [csrf.py](../backend/app/core/csrf.py) exige `Origin`/`Referer` na allowlist `CORS_ORIGINS` + cabeçalho `X-Requested-With: XMLHttpRequest` em toda mutação autenticada por cookie.

### Cenário B — Temporário em Domínios Padrão (`https://<app>.vercel.app` ↔ `https://<api>.onrender.com`)
- `.vercel.app` e `.onrender.com` são **cross-site**.
- Enquanto os domínios próprios não estiverem ativos:
  - `AUTH_COOKIE_SAMESITE=none` e `AUTH_COOKIE_SECURE=true` são obrigatórios para o navegador enviar cookies em `fetch(..., { credentials: "include" })`.
  - **Limitação conhecida:** Safari (ITP), Brave e Firefox em modo estrito podem bloquear cookies `SameSite=None` de terceiros (incluindo miniaturas `<img>`). Por isso, recomenda-se ativar `www.folhalab.com.br` + `api.folhalab.com.br` antes da abertura ao público.

---

## 5. Procedimento de Deploy

1. Publicar o commit aprovado em `origin/main` e confirmar CI verde no GitHub Actions.
2. Configurar as variáveis obrigatórias no Web Service `backend` na Render e acionar o deploy.
3. Verificar `GET https://<api>/api/v1/health` (`200 OK`) e `GET https://<api>/api/v1/health/db` (`200 OK`, `database_target: "neon"`).
4. Configurar `NEXT_PUBLIC_API_URL` na Vercel (`rootDir: frontend`) e acionar o build/deploy.
5. Vincular `api.folhalab.com.br` na Render e `www.folhalab.com.br` (+ redirect de apex) na Vercel, ajustando `CORS_ORIGINS=https://www.folhalab.com.br` e `AUTH_COOKIE_SAMESITE=lax`.
6. Validar na Render `STORAGE_BACKEND=imagekit`, `IMAGEKIT_PRIVATE_KEY`, `IMAGEKIT_PUBLIC_KEY` e `IMAGEKIT_URL_ENDPOINT` (além de `PYTHON_VERSION=3.11.9`).
7. Validar ponta a ponta: cadastro → login → upload de foto privada no ImageKit → identificação Pl@ntNet/GBIF → diagnóstico Gemini (ou fallback Grok) → exibição de imagem autenticada via `GET /api/v1/analyses/{id}/images/{img_id}` → refresh → logout.
