# FolhaLab

**Entenda sua planta. Cuide melhor.**

Plataforma gratuita e open source de inteligência botânica que combina visão computacional, inteligência artificial multimodal e bases científicas (Pl@ntNet e GBIF) para auxiliar na identificação de espécies vegetais e na análise visual de saúde e ambiente de cultivo — construída sobre PostgreSQL padrão com foco em clareza arquitetural e aprendizado prático de SQL.

> **Aviso científico:** O FolhaLab produz análises visuais e hipóteses baseadas em fotografias. Estimativas visuais não substituem medições laboratoriais ou agronômicas confirmadas (como pH, umidade exata ou análise química do solo).

## Estado Atual — Fases 1 a 6 (Pronto para Produção: Vercel + Render + Neon + ImageKit)

O repositório inclui:

- **PostgreSQL & SQL:** conexão validada com **Neon PostgreSQL** (`sslmode=require`) e suporte a Docker local; 9 tabelas versionadas via Alembic (`0001_infra`, `0002_core_schema`, `0003_auth_sessions`), guia SQL com planos reais `EXPLAIN (ANALYZE, BUFFERS)` e consultas prontas para DBeaver.
- **Autenticação Própria:** Argon2id, cookies `HttpOnly`, proteção CSRF (`Origin`/`Sec-Fetch-Site` + `X-Requested-With`), rotação de refresh token, sessões revogáveis, proteção contra força bruta (`429`) e isolamento estrito por usuário.
- **Pipeline de Imagens, Botânica e IA Multimodal:** upload seguro (magic bytes + Pillow + remoção de EXIF), storage desacoplado (`LocalFileStorage` para dev/testes e `ImageKitStorage` privado com SDK oficial `imagekitio` para produção), identificação **Pl@ntNet + GBIF**, camada multimodal independente **Gemini (`GEMINI_API_KEY`) + fallback técnico Grok/xAI (`XAI_API_KEY`)** com contratos Pydantic estritos em 4 partes e telemetria segura em `ai_provider_logs`.
- **Produto Web (Next.js 15 + Tailwind + Lucide):** landing page pública editorial em `/`, cadastro `/cadastro`, login `/login` e workspace autenticado com sidebar, indicadores reais, upload drag-and-drop, visualização de resultados multimodais (com estados de loading, fallback e inconclusivo) e histórico paginado em `/dashboard` (e `/conta`).

## Stack Tecnológica

| Camada | Tecnologias |
| --- | --- |
| **Frontend** | Next.js (App Router), React, TypeScript, Tailwind CSS, Vitest |
| **Backend** | Python 3.11+, FastAPI, Pydantic v2, Pillow, SQLAlchemy 2.0, psycopg 3, Alembic |
| **Banco de Dados** | PostgreSQL 16 (Local / Docker Compose) e Neon PostgreSQL (Remoto), administração via DBeaver Community |
| **IA & Botânica (Fases futuras)** | Gemini (principal), Grok (fallback), Pl@ntNet API, GBIF |

## Estrutura do Monorepositório

```text
folhalab/
├── frontend/          # Aplicação Next.js + React + TypeScript + Tailwind CSS
├── backend/           # API FastAPI + SQLAlchemy 2.0 + serviços isolados
├── database/          # Migrations Alembic, seeds, diagramas ER, scripts init e consultas SQL
├── docs/              # Arquitetura, API, Banco de Dados, Guia SQL, Segurança e Contribuição
├── .github/           # Workflows de CI e templates de issues
├── docker-compose.yml # PostgreSQL 16 local para desenvolvimento
├── .env.example       # Variáveis de ambiente de referência (sem segredos)
└── LICENSE            # Licença MIT
```

## Início Rápido (Desenvolvimento Local)

### 1. Variáveis de ambiente

```bash
cp .env.example .env
```

Edite `.env` conforme seu ambiente (`DATABASE_TARGET=local` ou `DATABASE_TARGET=neon`).

### 2. Banco de dados PostgreSQL local via Docker Compose

```bash
docker compose up -d postgres
```

Para usar **Neon PostgreSQL**, altere `DATABASE_TARGET=neon` e configure `DATABASE_URL_NEON` no `.env`.

### 3. Backend (FastAPI + Alembic)

```bash
cd backend
python -m venv .venv
# Windows (PowerShell): .\.venv\Scripts\Activate.ps1
# Linux/macOS: source .venv/bin/activate
pip install -e ".[dev]"

# Inspecionar SQL da migration antes de aplicar (modo estudo offline)
alembic upgrade head --sql

# Aplicar migrations no PostgreSQL ativo
alembic upgrade head

# Executar servidor local
uvicorn app.main:app --reload --port 8000
```

Testes do backend:

```bash
cd backend
pytest
```

### 4. Frontend (Next.js)

```bash
cd frontend
npm install
npm run dev
```

Testes e verificações do frontend:

```bash
cd frontend
npm run typecheck
npm run lint
npm test
```

## Documentação

- [Arquitetura do Sistema](docs/ARCHITECTURE.md)
- [Banco de Dados & DBeaver](docs/DATABASE.md)
- [Guia Prático de SQL (PostgreSQL)](docs/SQL_GUIDE.md)
- [Especificação da API](docs/API.md)
- [Segurança](docs/SECURITY.md)
- [Deploy em Produção (Render & Vercel)](docs/DEPLOY_RENDER.md)
- [Guia de Contribuição](docs/CONTRIBUTING.md)

## Licença

Distribuído sob a licença MIT. Veja [LICENSE](LICENSE) para detalhes.
