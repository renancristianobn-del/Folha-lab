# Arquitetura do Sistema — FolhaLab

**Slogan:** Entenda sua planta. Cuide melhor.

## 1. Visão Geral

O **FolhaLab** é uma plataforma open source de inteligência botânica projetada com foco em:

1. **Rigor científico e transparência:** diferenciar claramente observações visuais, hipóteses e recomendações de cultivo, sem apresentar estimativas visuais como medições físicas ou laboratoriais confirmadas.
2. **Arquitetura modular e baixo acoplamento:** separar camadas de API, serviços de domínio, integrações externas e persistência.
3. **PostgreSQL real e aprendizado prático de SQL:** utilizar PostgreSQL padrão (local/Docker e remoto/Neon) com SQLAlchemy 2.0, Alembic e consultas SQL explícitas — sem Supabase nem abstrações que ocultem o banco relacional.
4. **Segurança para repositório público:** isolamento estrito de segredos por variáveis de ambiente, consultas parametrizadas e autenticação própria baseada em Argon2 (Fase 2).

## 2. Diagrama de Arquitetura (Visão Alvo)

```mermaid
flowchart LR
    User["Usuário (Browser / Mobile)"] --> FE["Frontend\nNext.js + React + TS + Tailwind\n(Vercel)"]
    FE -->|HTTPS / JSON| API["Backend API\nFastAPI + Pydantic v2\n(Python 3.11+)"]

    subgraph BackendLayers["Camadas do Backend"]
        API --> Auth["Autenticação Própria\n(Argon2 + Tokens/Sessões)"]
        API --> Img["Processamento de Imagem\n(Pillow + Validação)"]
        API --> Bot["Serviço Botânico\n(Pl@ntNet + GBIF)"]
        API --> Diag["Serviço de Diagnóstico\n(Gemini + Fallback Grok)"]
        API --> Repo["Repositories\n(SQLAlchemy 2.0 + SQL Explícito)"]
    end

    Repo --> PG["PostgreSQL 16+\nLocal (Docker) / Remoto (Neon)"]
    Img --> Storage["Storage de Imagens\n(Local dev / ImageKit privado prod)"]
    Bot --> PlantNet["Pl@ntNet API"]
    Bot --> GBIF["GBIF API"]
    Diag --> Gemini["Gemini (Provedor Principal)"]
    Diag -.->|Fallback técnico| Grok["Grok (Fallback)"]
    Admin["Engenheiro / DBA"] --> DBeaver["DBeaver Community"] --> PG
```

## 3. Estrutura do Monorepositório

A raiz do repositório (`folhalab/`) organiza o projeto em quatro blocos principais:

- `frontend/`: aplicação web Next.js (App Router), React, TypeScript em modo `strict`, Tailwind CSS e testes com Vitest.
  - `src/app/`: rotas e layouts do App Router.
  - `src/components/`: componentes de interface reutilizáveis.
  - `src/features/`: módulos orientados a domínio (autenticação, análises, histórico — a partir da Fase 2).
  - `src/hooks/`: hooks customizados React.
  - `src/lib/`: utilitários puros e configuração pública (`NEXT_PUBLIC_*`).
  - `src/services/`: clientes HTTP tipados para a API FastAPI.
  - `src/types/`: contratos TypeScript espelhando schemas Pydantic.
  - `src/styles/`: folhas de estilo globais e tokens Tailwind.
- `backend/`: API FastAPI em Python 3.11+.
  - `app/api/v1/`: roteadores e endpoints versionados (`/api/v1`).
  - `app/core/`: configuração tipada (`pydantic-settings`), pool SQLAlchemy 2.0 e logging seguro.
  - `app/models/`: base declarativa SQLAlchemy 2.0 com convenção explícita de nomes de constraints PostgreSQL.
  - `app/schemas/`: contratos de entrada e saída com Pydantic v2.
  - `app/services/`: serviços isolados por responsabilidade (`ai/`, `botanical/`, `diagnosis/`, `image_processing/`).
  - `app/repositories/`: acesso a dados com consultas SQL explícitas e parametrizadas.
  - `app/integrations/`: adaptadores HTTP desacoplados para APIs externas.
- `database/`: artefatos de banco de dados centralizados para estudo e administração.
  - `migrations/`: ambiente e revisões Alembic (apontado por `backend/alembic.ini`).
  - `init/`: scripts de inicialização para PostgreSQL via Docker Compose.
  - `diagrams/`: diagramas ER em Mermaid.
  - `queries/`: consultas SQL de diagnóstico, estudo e análise com `EXPLAIN ANALYZE`.
  - `seeds/`: scripts idempotentes de carga inicial (Fase 2+).
- `docs/`: documentação técnica viva do projeto.

### Decisão arquitetural: `database/migrations/` como `script_location` do Alembic

Em vez de criar duas pastas de migrations (`backend/alembic/` e `database/migrations/`), o arquivo `backend/alembic.ini` aponta diretamente para `../database/migrations`. Isso elimina redundância estrutural, mantém todos os artefatos SQL no diretório `database/` e permite executar `alembic upgrade head --sql` para inspecionar cada DDL antes da aplicação.

## 4. Separação de Responsabilidades (Clean Architecture Pragmática)

| Camada | Responsabilidade | O que NÃO deve fazer |
| --- | --- | --- |
| `api/v1/endpoints` | Validação HTTP, status codes, injeção de dependências | Regras botânicas complexas ou SQL direto em rotas |
| `services/` | Orquestração de domínio, fallback de IA, validação de confiança | Conhecer detalhes de HTTP do FastAPI ou detalhes internos de conexão SQL |
| `repositories/` | Execução de SQL parametrizado e operações transacionais | Chamar APIs externas ou formatar respostas HTTP |
| `integrations/` | Comunicação HTTP com Pl@ntNet, GBIF, Gemini e Grok | Persistir dados diretamente no PostgreSQL |

## 5. Roadmap por Fases

- **Fase 1 — Fundação (Concluída):** monorepositório, FastAPI, Next.js + TypeScript, PostgreSQL local/Docker + Neon via env, SQLAlchemy 2.0, Alembic, migration `0001_infra`, documentação base, `SQL_GUIDE.md` e testes iniciais.
- **Fase 2 — PostgreSQL, Modelagem Relacional e Autenticação (Concluída):** conexão validada com Neon PostgreSQL 18.7, migrations `0002_core_schema` (8 entidades de domínio) e `0003_auth_sessions` (`user_sessions`), autenticação própria com Argon2id, cookies HttpOnly, rotação de refresh token, rate limiting de login, isolamento de dados por usuário, páginas `/cadastro`, `/login` e `/conta` no Next.js e suíte de testes unitários e de integração.
- **Fase 3 — Processamento de Imagens e Identificação Botânica (Concluída):** validação magic bytes + Pillow, remoção EXIF, `StorageBackend`, Pl@ntNet + GBIF e triagem visual em 4 partes.
- **Fase 4 e 5 — Landing Page Editorial e Workspace Autenticado (Concluídas):** landing page em `/`, workspace `/dashboard` e `/conta` com sidebar, indicadores reais, upload drag-and-drop e histórico paginado.
- **Fase 6 — Inteligência Multimodal, Fallback Grok e ImageKit (Concluída):** camada independente em `backend/app/services/ai/` (`AIProvider`, `GeminiProvider`, `GrokProvider`, `AIOrchestrator` com retries, backoff e fallback técnico estrito), `ImageKitStorage` (`backend/app/services/imagekit_storage.py`) sobre `StorageBackend` com arquivos privados (`is_private_file=True`) e URLs assinadas de curta duração via SDK oficial `imagekitio`, integração completa no pipeline e frontend, e documentação de produção Vercel + Render + Neon + ImageKit.
