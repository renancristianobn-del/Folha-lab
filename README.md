# FolhaLab

**Entenda sua planta. Cuide melhor.**

Plataforma gratuita e open source de inteligência botânica que combina visão computacional, inteligência artificial multimodal e bases científicas (Pl@ntNet e GBIF) para auxiliar na identificação de espécies vegetais e na análise visual de saúde e ambiente de cultivo — construída sobre PostgreSQL padrão com foco em clareza arquitetural e aprendizado prático de SQL.

> **Aviso científico:** O FolhaLab produz análises visuais e hipóteses baseadas em fotografias. Estimativas visuais não substituem medições laboratoriais ou agronômicas confirmadas (como pH, umidade exata ou análise química do solo).

## Estado Atual — Fase 1 (Fundação)

O repositório está na **Fase 1: Fundação**, contendo:

- Estrutura de monorepositório (`frontend/`, `backend/`, `database/`, `docs/`).
- Backend em **Python + FastAPI + Pydantic + SQLAlchemy 2.0 + Alembic** com suporte a **PostgreSQL local (Docker Compose ou nativo)** e **Neon PostgreSQL**.
- Frontend em **Next.js + React + TypeScript + Tailwind CSS** com identidade visual base.
- Primeira migration de infraestrutura versionada em SQL explícito (`database/migrations/`).
- Documentação técnica completa e guia prático de SQL (`docs/SQL_GUIDE.md`).
- Testes automatizados básicos para backend e frontend.

Integrações de IA (Gemini, Grok), identificação botânica (Pl@ntNet, GBIF), autenticação e dashboard completo serão implementados nas próximas fases.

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
- [Guia de Contribuição](docs/CONTRIBUTING.md)

## Licença

Distribuído sob a licença MIT. Veja [LICENSE](LICENSE) para detalhes.
