# Arquitetura do Banco de Dados — FolhaLab

O FolhaLab utiliza **PostgreSQL padrão** (versão 16+) como banco relacional principal, sem dependência de Supabase ou recursos proprietários de fornecedores. Todo o esquema, constraints, índices e migrations são compatíveis tanto com **PostgreSQL local** quanto com **Neon PostgreSQL**.

---

## 1. Estratégia de Ambientes (Local vs. Neon)

A troca entre ambientes é controlada exclusivamente por variáveis de ambiente (`.env`), resolvidas em `backend/app/core/config.py`:

| Variável | Valores | Descrição |
| --- | --- | --- |
| `DATABASE_TARGET` | `local` \| `neon` | Seleciona qual URL de conexão o backend e o Alembic utilizarão. |
| `DATABASE_URL_LOCAL` | `postgresql+psycopg://...` | String de conexão do PostgreSQL local (Docker Compose ou instalação nativa). |
| `DATABASE_URL_NEON` | `postgresql+psycopg://...?sslmode=require` | String de conexão do Neon PostgreSQL. O sistema força `sslmode=require` automaticamente quando `DATABASE_TARGET=neon`. |
| `DATABASE_URL` | (opcional) | Sobrescreve explicitamente o alvo (útil em plataformas de hospedagem e CI). |

### Subindo PostgreSQL Local via Docker Compose

```bash
cp .env.example .env
docker compose up -d postgres
docker compose ps
```

O `docker-compose.yml` provisiona `postgres:16-alpine` com:
- Volume persistente nomeado (`folhalab_pgdata`).
- Healthcheck nativo com `pg_isready`.
- Script de inicialização `database/init/01_extensions.sql` (`pg_trgm`).
- Timezone padronizado em `UTC`.

### Alternando para Neon PostgreSQL

1. Crie um projeto e banco no painel do Neon.
2. Copie a connection string PostgreSQL (preferencialmente com endpoint pooled ou direct para migrations).
3. No seu arquivo `.env` local (nunca versionado):
   ```dotenv
   DATABASE_TARGET=neon
   DATABASE_URL_NEON=postgresql+psycopg://SEU_USUARIO:SUA_SENHA@SEU-ENDPOINT.neon.tech/folhalab?sslmode=require
   ```
4. Valide o SQL antes de aplicar e execute a migration:
   ```bash
   cd backend
   alembic upgrade head --sql
   alembic upgrade head
   ```

---

## 2. Administração com DBeaver Community

### Conectando ao PostgreSQL Local
1. Abra o **DBeaver Community** → **New Database Connection** → **PostgreSQL**.
2. Preencha com os valores do seu `.env`:
   - **Host:** `localhost`
   - **Port:** `5432`
   - **Database:** `folhalab_dev`
   - **Username:** `folhalab_dev`
   - **Password:** senha definida em `POSTGRES_PASSWORD`
3. Clique em **Test Connection** e **Finish**.

### Conectando ao Neon PostgreSQL
1. Crie uma nova conexão **PostgreSQL** no DBeaver.
2. Informe **Host** (`*.neon.tech`), **Port** (`5432`), **Database**, **Username** e **Password**.
3. Na aba **SSL**, habilite **Use SSL** e selecione **SSL mode = `require`**.
4. Teste a conexão e execute `database/queries/01_health_and_diagnostics.sql` para inspecionar versão, extensões e revisão Alembic.

---

## 3. Modelagem Relacional Planejada (8 Entidades)

O diagrama ER completo está versionado em `database/diagrams/er_model.mmd`:

```mermaid
erDiagram
    users ||--o{ plant_analyses : "cria"
    plant_analyses ||--o{ plant_images : "contem"
    plant_analyses ||--o{ plant_identifications : "gera"
    botanical_species ||--o{ plant_identifications : "classifica"
    plant_analyses ||--o| health_diagnostics : "possui"
    plant_analyses ||--o| environmental_assessments : "possui"
    plant_analyses ||--o{ ai_provider_logs : "registra"
```

### Resumo das Entidades e Relacionamentos

| Entidade | Papel no Sistema | Relacionamentos Principais |
| --- | --- | --- |
| `users` | Contas de usuários autenticados (hash Argon2, papéis, estado). | `1:N` com `plant_analyses`. |
| `botanical_species` | Catálogo taxonômico normalizado (nome científico, popular, família, gênero, chave GBIF). | `1:N` com `plant_identifications`. |
| `plant_analyses` | Sessão/agregado principal de uma análise enviada pelo usuário. | `N:1` `users`; `1:N` `plant_images`, `plant_identifications`, `ai_provider_logs`; `1:0..1` `health_diagnostics`, `environmental_assessments`. |
| `plant_images` | Metadados e referências de armazenamento de cada fotografia enviada (folha, planta inteira, solo, ambiente). | `N:1` com `plant_analyses` (`ON DELETE CASCADE`). |
| `plant_identifications` | Candidatos e espécie provável retornados por Pl@ntNet + GBIF com pontuação de confiança. | `N:1` `plant_analyses`, `N:1` `botanical_species` (anulável quando confiança insuficiente). |
| `health_diagnostics` | Diagnóstico visual estruturado separando observações, hipóteses e recomendações. | `1:1` (via `UNIQUE(analysis_id)`) com `plant_analyses`. |
| `environmental_assessments` | Avaliação visual de solo, drenagem, iluminação e indicação de medições físicas. | `1:1` (via `UNIQUE(analysis_id)`) com `plant_analyses`. |
| `ai_provider_logs` | Auditoria técnica de chamadas de IA (Gemini/Grok, fallback, latência, tokens, códigos de erro — sem tokens secretos). | `N:1` com `plant_analyses` (`ON DELETE SET NULL`). |

---

## 4. Decisões de Modelagem, Tipos, Constraints e Índices

### Chaves Primárias (`UUID`)
- Utilizamos `UUID` gerado nativamente pelo PostgreSQL (`DEFAULT gen_random_uuid()`, nativo desde PostgreSQL 13) para entidades expostas em URLs ou APIs (`users`, `plant_analyses`, `plant_images`, etc.).
- **Justificativa:** evita enumeração sequencial de IDs (IDOR/scraping) e simplifica integrações distribuídas e merges de dados.

### Timestamps (`TIMESTAMPTZ`)
- Todas as colunas temporais usam `TIMESTAMPTZ` (timestamp with time zone) em UTC com `DEFAULT NOW()`.
- A migration de infraestrutura `0001_infra` cria a função reutilizável `public.set_updated_at()`, que será anexada via trigger `BEFORE UPDATE` nas tabelas mutáveis da Fase 2. Assim, mesmo atualizações diretas via DBeaver mantêm `updated_at` consistente.

### Constraints Explícitas e Convenção de Nomes
Em `backend/app/core/database.py`, definimos uma `naming_convention` determinística para o PostgreSQL:
- `pk_<tabela>` — Primary Key
- `fk_<tabela>_<coluna>_<tabela_ref>` — Foreign Key
- `uq_<tabela>_<coluna>` — Unique Constraint
- `ck_<tabela>_<regra>` — Check Constraint (ex.: `confidence_score BETWEEN 0 AND 1`, `file_size_bytes > 0`)
- `ix_<tabela>_<coluna>` — Índice

### Estratégia de Índices Planejada (Fase 2)
- **B-Tree simples/composto:** `plant_analyses (user_id, created_at DESC)` para histórico paginado por usuário.
- **Índices parciais:** `plant_identifications (analysis_id) WHERE is_primary = TRUE` para busca imediata da identificação principal.
- **GIN com `pg_trgm`:** `botanical_species` em `scientific_name` e `common_name` para buscas parciais e tolerantes a erros de digitação.
- **GIN em `JSONB`:** apenas onde houver consultas por chaves internas (ex.: busca por sintomas/observações estruturadas), evitando índices desnecessários que penalizam escrita.

### Armazenamento de Imagens (Fora do Banco)
**Não armazenamos binários (`BYTEA` / Large Objects) no PostgreSQL.**
- Arquivos são validados com Pillow e gravados em storage dedicado (filesystem local em desenvolvimento; Object Storage compatível com S3 em produção).
- O PostgreSQL guarda apenas `storage_key`, `mime_type`, `file_size_bytes`, dimensões (`width_px`, `height_px`), `sha256_hash` (para integridade/deduplicação) e `image_role` (`leaf`, `whole_plant`, `soil`, `environment`).
- **Justificativa:** mantém backups, vacuum, replicação e custo de armazenamento no Neon/PostgreSQL sob controle.

---

## 5. Fluxo de Migrations (Alembic)

Todas as alterações de schema são versionadas em `database/migrations/versions/`.

```bash
cd backend

# 1. Ver revisão atual e histórico
alembic heads
alembic history --verbose

# 2. Gerar e estudar o SQL puro antes de executar no banco
alembic upgrade head --sql

# 3. Aplicar migrations no banco configurado em DATABASE_TARGET
alembic upgrade head

# 4. Reverter a última migration (quando necessário em dev)
alembic downgrade -1
```

### Migration da Fase 1 (`0001_infra`)
- `database/migrations/versions/20261217_0001_infra_infrastructure_bootstrap.py`
- Habilita `pg_trgm` (extensão padrão PostgreSQL, suportada pelo Neon) e cria a função de trigger `public.set_updated_at()`.
- Nenhuma tabela de domínio foi criada nesta fase — a modelagem física completa das 8 entidades será implementada e migrada na Fase 2.
