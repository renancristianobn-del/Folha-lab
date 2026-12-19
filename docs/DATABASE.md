# Arquitetura do Banco de Dados — FolhaLab

O FolhaLab utiliza **PostgreSQL padrão** (compatível com PostgreSQL 16+ local e **Neon PostgreSQL 18.7** remoto), sem dependência de Supabase ou recursos proprietários. Todo o schema é versionado via **Alembic** com SQL explícito, facilitando tanto a administração em produção quanto o aprendizado prático de SQL via **DBeaver Community**.

---

## 1. Estratégia de Ambientes (Neon Oficial vs. PostgreSQL Local)

A troca entre ambientes é controlada exclusivamente por variáveis de ambiente no arquivo `.env` (ignorado pelo Git), resolvidas em `backend/app/core/config.py`:

| Variável | Valores | Descrição |
| --- | --- | --- |
| `DATABASE_TARGET` | `neon` \| `local` | Seleciona qual banco PostgreSQL a API e o Alembic utilizarão. |
| `DATABASE_URL_NEON` | `postgresql+psycopg://...?sslmode=require` | Conexão oficial do Neon PostgreSQL. O sistema força `sslmode=require` automaticamente quando `DATABASE_TARGET=neon`. |
| `DATABASE_URL_LOCAL` | `postgresql+psycopg://...` | Conexão do PostgreSQL local (Docker Compose ou instalação nativa). |
| `DATABASE_URL` | (opcional) | Sobrescreve explicitamente a URL ativa (útil em CI e hospedagem). |

### Neon PostgreSQL (Ambiente Oficial — Validado na Fase 2)
- Projeto existente no painel Neon: `aged-thunder-76585452` (banco `neondb`, PostgreSQL 18.7, SSL obrigatório via `sslmode=require`).
- Credenciais reais ficam **exclusivamente** no `.env` local (nunca no `.env.example`, nunca no Git).

### PostgreSQL Local via Docker Compose (Opcional para dev offline)
```bash
cp .env.example .env
# Ajuste DATABASE_TARGET=local no .env
docker compose up -d postgres
```

---

## 2. Administração com DBeaver Community

### Conectando ao Neon PostgreSQL
1. Abra o **DBeaver Community** → **New Database Connection** → **PostgreSQL**.
2. Preencha **Host**, **Port (`5432`)**, **Database (`neondb`)**, **Username** e **Password** usando os dados do seu `.env` local.
3. Na aba **SSL**, habilite **Use SSL** e selecione **SSL mode = `require`**.
4. Clique em **Test Connection** e execute `database/queries/01_health_and_diagnostics.sql` e `database/queries/02_study_examples.sql`.

---

## 3. Modelagem Relacional Implementada (Fase 2)

Diagrama completo versionado em `database/diagrams/er_model.mmd`:

```mermaid
erDiagram
    users ||--o{ user_sessions : "autentica"
    users ||--o{ plant_analyses : "realiza"
    botanical_species ||--o{ plant_analyses : "especie_consolidada"
    botanical_species ||--o{ plant_identifications : "candidata_identificada"
    plant_analyses ||--o{ plant_images : "contem"
    plant_analyses ||--o{ plant_identifications : "gera"
    plant_analyses ||--o| health_diagnostics : "possui"
    plant_analyses ||--o| environmental_assessments : "possui"
    plant_analyses ||--o{ ai_provider_logs : "registra"
```

### Detalhamento das 9 Tabelas Implementadas

| Tabela | Colunas Principais | Constraints Chave | Índices Dedicados |
| --- | --- | --- | --- |
| `users` | `id`, `name`, `email`, `password_hash`, `is_active`, `created_at`, `updated_at` | `PK(id)`, `UNIQUE(email)`, `CHECK(char_length(trim(name)) >= 2)`, `CHECK(email = lower(trim(email)))` | Índice único de `email` + trigger `trg_users_set_updated_at` |
| `user_sessions` | `id`, `user_id`, `refresh_token_hash`, `user_agent`, `ip_address`, `expires_at`, `revoked_at`, `created_at`, `last_used_at` | `PK(id)`, `FK(user_id) ON DELETE CASCADE`, `UNIQUE(refresh_token_hash)`, `CHECK(expires_at > created_at)` | `ix_user_sessions_user_id_active` (parcial `WHERE revoked_at IS NULL`) |
| `botanical_species` | `id`, `scientific_name`, `common_name`, `family`, `genus`, `taxonomic_rank`, `gbif_taxon_key`, `plantnet_reference`, `created_at`, `updated_at` | `PK(id)`, `UNIQUE(scientific_name)`, `UNIQUE(gbif_taxon_key)`, `CHECK(taxonomic_rank IN (...))`, `CHECK(gbif_taxon_key > 0)` | `ix_botanical_species_family_genus` (B-Tree), `ix_botanical_species_scientific_name_trgm` (GIN `pg_trgm`), `ix_botanical_species_common_name_trgm` (GIN `pg_trgm`) |
| `plant_analyses` | `id`, `user_id`, `status`, `botanical_species_id`, `confidence_score`, `created_at`, `updated_at` | `PK(id)`, `FK(user_id) ON DELETE CASCADE`, `FK(botanical_species_id) ON DELETE SET NULL`, `CHECK(status IN (...))`, `CHECK(confidence_score BETWEEN 0 AND 1)` | `ix_plant_analyses_user_created_at (user_id, created_at DESC)`, `ix_plant_analyses_status_created_at`, `ix_plant_analyses_species_id` (parcial) |
| `plant_images` | `id`, `analysis_id`, `image_type`, `storage_path`, `mime_type`, `file_size`, `created_at` | `PK(id)`, `FK(analysis_id) ON DELETE CASCADE`, `CHECK(image_type IN (...))`, `CHECK(mime_type IN ('image/jpeg','image/png','image/webp'))`, `CHECK(file_size BETWEEN 1 AND 20971520)` | `ix_plant_images_analysis_id` |
| `plant_identifications` | `id`, `analysis_id`, `botanical_species_id`, `provider`, `confidence_score`, `alternatives`, `raw_response`, `created_at` | `PK(id)`, `FK(analysis_id) ON DELETE CASCADE`, `FK(botanical_species_id) ON DELETE SET NULL`, `CHECK(provider IN ('plantnet','gbif','consolidated'))`, `CHECK(confidence_score BETWEEN 0 AND 1)`, `CHECK(jsonb_typeof(alternatives) = 'array')` | `ix_plant_identifications_analysis_confidence (analysis_id, confidence_score DESC)`, `ix_plant_identifications_species_id` (parcial) |
| `health_diagnostics` | `id`, `analysis_id`, `general_health`, `visible_symptoms`, `possible_diseases`, `water_stress_indicators`, `recommendations`, `confidence_level`, `created_at` | `PK(id)`, `UNIQUE(analysis_id)` (1:0..1), `FK(analysis_id) ON DELETE CASCADE`, `CHECK(general_health IN (...))`, `CHECK(confidence_level IN ('low','medium','high'))`, `CHECK(jsonb_typeof(...) = ...)` | Índice único automático em `analysis_id` |
| `environmental_assessments` | `id`, `analysis_id`, `apparent_soil_characteristics`, `lighting_assessment`, `drainage_assessment`, `cultivation_recommendations`, `limitations`, `created_at` | `PK(id)`, `UNIQUE(analysis_id)` (1:0..1), `FK(analysis_id) ON DELETE CASCADE`, `CHECK(jsonb_typeof(...) = ...)` | Índice único automático em `analysis_id` |
| `ai_provider_logs` | `id`, `analysis_id`, `provider`, `model`, `operation`, `status`, `latency_ms`, `error_category`, `created_at` | `PK(id)`, `FK(analysis_id) ON DELETE SET NULL`, `CHECK(provider IN ('gemini','grok','plantnet','gbif'))`, `CHECK(status IN (...))`, `CHECK(latency_ms >= 0)` | `ix_ai_provider_logs_analysis_id` (parcial), `ix_ai_provider_logs_provider_created_at`, `ix_ai_provider_logs_errors` (parcial `WHERE status <> 'success'`) |

---

## 4. Decisões de Normalização e Integridade

1. **UUID nativo (`gen_random_uuid()`):** evita enumeração sequencial de IDs (IDOR) sem depender de extensões extras.
2. **Normalização em 3FN sem duplicação:** `botanical_species` centraliza taxonomia (`scientific_name`, `common_name`, `family`, `genus`, `gbif_taxon_key`). `plant_analyses.botanical_species_id` armazena apenas a FK da espécie consolidada (para consultas rápidas de histórico e agregações), enquanto `plant_identifications` guarda o histórico detalhado por provedor (`plantnet`, `gbif`, `consolidated`).
3. **Critério rigoroso para `JSONB`:** colunas filtráveis/agregáveis (`status`, `general_health`, `confidence_level`, `lighting_assessment`, `drainage_assessment`, `provider`) são colunas escalares tipadas. `JSONB` foi restrito a coleções variáveis (listas de sintomas, hipóteses, alternativas e recomendações), todas protegidas por `CHECK (jsonb_typeof(...) = 'array'|'object')`.
4. **Regras `ON DELETE` explícitas:**
   - `ON DELETE CASCADE` em dados estritamente pertencentes a uma análise ou conta (`user_sessions`, `plant_analyses`, `plant_images`, `plant_identifications`, `health_diagnostics`, `environmental_assessments`).
   - `ON DELETE SET NULL` em `botanical_species_id` e `ai_provider_logs.analysis_id`, preservando telemetria operacional e histórico caso uma referência seja removida.
5. **Imagens fora do PostgreSQL:** `plant_images` persiste apenas metadados (`storage_path`, `mime_type`, `file_size`, `image_type`).
6. **Segurança em logs e sessões:** `ai_provider_logs` nunca armazena tokens ou API keys; `user_sessions` guarda apenas o hash SHA-256 (`CHAR(64)`) do refresh token.

---

## 5. Migrations Versionadas (Alembic)

| Revisão | Arquivo | Status no Neon | Descrição |
| --- | --- | --- | --- |
| `0001_infra` | `database/migrations/versions/20261217_0001_infra_infrastructure_bootstrap.py` | Aplicada | Extensão `pg_trgm` e função `public.set_updated_at()`. |
| `0002_core_schema` | `database/migrations/versions/20261217_0002_core_schema.py` | Aplicada | Criação das 8 tabelas de domínio, 24 `CHECK`s, FKs, 3 triggers `set_updated_at()` e índices B-Tree/Parciais/GIN. |
| `0003_auth_sessions` | `database/migrations/versions/20261217_0003_auth_sessions.py` | Aplicada | Criação da tabela `user_sessions` e índice parcial `ix_user_sessions_user_id_active`. |
| `0004_phase7_multimodal_rag` | `database/migrations/versions/20261219_0004_phase7_multimodal_rag.py` | Pendente de autorização | Migration estritamente aditiva da Fase 7: colunas de hipótese do usuário, divergência taxonômica e idempotência em `plant_analyses`; `capture_role` e `quality_metrics` em `plant_images`; `reconciliation_report` em `plant_identifications`; `morphological_profile`, `nutritional_hypotheses`, `alternative_hypotheses` e `scientific_references` em `health_diagnostics`; extensão dos provedores em `ai_provider_logs` (`pubmed`, `eppo`, `rag_catalog`); criação da tabela `botanical_knowledge_cache`. Os repositórios detectam automaticamente o schema ativo (`0003` vs `0004`) para garantir compatibilidade zero-downtime. |

Comandos de rotina:
```bash
cd backend
alembic current
alembic upgrade head --sql   # Inspecionar SQL puro antes de aplicar
alembic upgrade head         # Aplicar no PostgreSQL configurado em .env
```
