# Guia de Contribuição — FolhaLab

Obrigado pelo interesse em contribuir com o **FolhaLab**! Este projeto é open source e também foi desenhado para promover boas práticas de engenharia de software e aprendizado real de PostgreSQL e SQL.

---

## 1. Pré-requisitos

- **Git**
- **Python 3.11+**
- **Node.js 22+** (com `npm`)
- **Docker + Docker Compose** (recomendado para PostgreSQL 16 local) ou instalação local do PostgreSQL 16+
- **DBeaver Community** (opcional, recomendado para inspecionar o banco e estudar SQL)

---

## 2. Configuração do Ambiente Local

1. Copie o arquivo de variáveis de ambiente:
   ```bash
   cp .env.example .env
   ```
2. Suba o PostgreSQL local:
   ```bash
   docker compose up -d postgres
   ```
3. Configure o backend:
   ```bash
   cd backend
   python -m venv .venv
   # Windows: .\.venv\Scripts\Activate.ps1
   # Linux/macOS: source .venv/bin/activate
   pip install -e ".[dev]"
   alembic upgrade head
   ```
4. Configure o frontend:
   ```bash
   cd frontend
   npm install
   ```

---

## 3. Padrões de Código e Qualidade

- **Backend (Python):** tipagem explícita, Pydantic v2, formatação e lint com `ruff check app tests`, testes com `pytest`.
- **Frontend (TypeScript/Next.js):** TypeScript `strict`, `npm run typecheck`, `npm run lint`, testes com `npm test`.
- **Banco de Dados & SQL:**
  - Toda alteração estrutural exige migration versionada via Alembic em `database/migrations/versions/`.
  - Revise sempre o SQL gerado com `alembic upgrade head --sql` antes de abrir um Pull Request.
  - Documente constraints, índices e decisões de modelagem em `docs/DATABASE.md` e, quando relevante, adicione exemplos práticos em `docs/SQL_GUIDE.md`.
  - Mantenha compatibilidade com PostgreSQL padrão (local e Neon).
- **Rigor Científico:** nunca apresente estimativas visuais como medições físicas ou laboratoriais confirmadas.

---

## 4. Fluxo de Pull Request

1. Crie uma branch descritiva a partir de `main` (ex.: `feat/fase-2-auth-argon2`, `docs/sql-guide-ctes`).
2. Mantenha commits pequenos, claros e com escopo bem definido.
3. Garanta que nenhum segredo ou arquivo `.env` esteja incluído (`git status`).
4. Execute todas as verificações antes de abrir o PR:
   ```bash
   # Backend
   cd backend && ruff check app tests && pytest -v

   # Frontend
   cd frontend && npm run typecheck && npm run lint && npm test && npm run build
   ```
