# Guia Prático de SQL (PostgreSQL) — FolhaLab

Este guia documenta consultas SQL reais do **FolhaLab** executáveis diretamente sobre o schema implementado na **Fase 2** no **Neon PostgreSQL** ou no **PostgreSQL local** (via DBeaver Community ou `psql`).

---

## Índice

1. [Constraints e Integridade Relacional](#1-constraints-e-integridade-relacional)
2. [SELECT — Projeção, Filtros e Ordenação](#2-select--projeção-filtros-e-ordenação)
3. [INSERT — Inserção Segura com RETURNING e UPSERT](#3-insert--inserção-segura-com-returning-e-upsert)
4. [UPDATE — Atualizações Controladas e Trigger `updated_at`](#4-update--atualizações-controladas-e-trigger-updated_at)
5. [DELETE — Exclusão e Propagação `ON DELETE`](#5-delete--exclusão-e-propagação-on-delete)
6. [JOIN — Usuários, Análises, Espécies e Diagnósticos](#6-join--usuários-análises-espécies-e-diagnósticos)
7. [GROUP BY e HAVING — Espécies e Diagnósticos](#7-group-by-e-having--espécies-e-diagnósticos)
8. [Subqueries — Consultas Aninhadas e EXISTS](#8-subqueries--consultas-aninhadas-e-exists)
9. [CTEs (WITH) — Telemetria de Provedores de IA](#9-ctes-with--telemetria-de-provedores-de-ia)
10. [Window Functions — Rankings e Evolução por Usuário](#10-window-functions--rankings-e-evolução-por-usuário)
11. [Indexes — B-Tree, Compostos, Parciais e GIN (`pg_trgm`)](#11-indexes--b-tree-compostos-parciais-e-gin-pg_trgm)
12. [Views — Relatórios Consolidados](#12-views--relatórios-consolidados)
13. [Transactions — Atomicidade em Cadastro e Rotação de Sessão](#13-transactions--atomicidade-em-cadastro-e-rotação-de-sessão)
14. [EXPLAIN (ANALYZE, BUFFERS) Real no Neon PostgreSQL 18.7](#14-explain-analyze-buffers-real-no-neon-postgresql-187)
15. [Consultas Parametrizadas e Prevenção de SQL Injection](#15-consultas-parametrizadas-e-prevenção-de-sql-injection)

---

## 1. Constraints e Integridade Relacional

Exemplo real da tabela `users` criada na migration `0002_core_schema`:

```sql
CREATE TABLE users (
    id UUID NOT NULL DEFAULT gen_random_uuid(),
    name VARCHAR(120) NOT NULL,
    email VARCHAR(255) NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT pk_users PRIMARY KEY (id),
    CONSTRAINT uq_users_email UNIQUE (email),
    CONSTRAINT ck_users_name_min_length CHECK (char_length(trim(name)) >= 2),
    CONSTRAINT ck_users_email_normalized CHECK (email = lower(trim(email)))
);
```

- `uq_users_email` + `ck_users_email_normalized` impedem duplicidade por diferença de maiúsculas/minúsculas ou espaços extras diretamente na engine PostgreSQL.
- `plant_images` restringe `mime_type` (`image/jpeg`, `image/png`, `image/webp`) e `file_size` (`1` a `20 MiB`).
- `health_diagnostics` e `environmental_assessments` usam `UNIQUE (analysis_id)` para garantir relação `1:0..1` com `plant_analyses`.

---

## 2. SELECT — Projeção, Filtros e Ordenação

### Listar usuários (nunca projetar `password_hash`)
```sql
SELECT id, name, email, is_active, created_at, updated_at
FROM users
ORDER BY created_at DESC
LIMIT 50;
```

### Consultar análises recentes (últimos 7 dias)
```sql
SELECT id, user_id, status, botanical_species_id, confidence_score, created_at
FROM plant_analyses
WHERE created_at >= NOW() - INTERVAL '7 days'
ORDER BY created_at DESC;
```

---

## 3. INSERT — Inserção Segura com RETURNING e UPSERT

### Inserção de usuário (exatamente como executada em `user_repository.py`)
```sql
INSERT INTO users (name, email, password_hash)
VALUES (:name, :email, :password_hash)
RETURNING id, name, email, password_hash, is_active, created_at, updated_at;
```

### UPSERT idempotente no catálogo `botanical_species`
```sql
INSERT INTO botanical_species (
    scientific_name,
    common_name,
    family,
    genus,
    taxonomic_rank,
    gbif_taxon_key
)
VALUES (
    'Monstera deliciosa',
    'Costela-de-adão',
    'Araceae',
    'Monstera',
    'species',
    2868241
)
ON CONFLICT (scientific_name)
DO UPDATE SET
    common_name = COALESCE(EXCLUDED.common_name, botanical_species.common_name),
    gbif_taxon_key = COALESCE(EXCLUDED.gbif_taxon_key, botanical_species.gbif_taxon_key)
RETURNING id, scientific_name, updated_at;
```

---

## 4. UPDATE — Atualizações Controladas e Trigger `updated_at`

```sql
-- Revogar sessão específica garantindo posse pelo user_id
UPDATE user_sessions
SET revoked_at = NOW()
WHERE id = :session_id
  AND user_id = :user_id
  AND revoked_at IS NULL;
```

Nas tabelas `users`, `botanical_species` e `plant_analyses`, a trigger `public.set_updated_at()` atualiza `updated_at = NOW()` automaticamente em qualquer `UPDATE`.

---

## 5. DELETE — Exclusão e Propagação `ON DELETE`

```sql
DELETE FROM plant_analyses
WHERE id = :analysis_id
  AND user_id = :user_id
RETURNING id;
```

- Remove automaticamente registros dependentes em `plant_images`, `plant_identifications`, `health_diagnostics` e `environmental_assessments` (`ON DELETE CASCADE`).
- Preserva métricas em `ai_provider_logs` definindo `analysis_id = NULL` (`ON DELETE SET NULL`).

---

## 6. JOIN — Usuários, Análises, Espécies e Diagnósticos

### Relacionar usuários e análises (`INNER JOIN`)
```sql
SELECT
    u.id AS user_id,
    u.name AS user_name,
    u.email,
    pa.id AS analysis_id,
    pa.status,
    pa.confidence_score,
    pa.created_at
FROM users AS u
INNER JOIN plant_analyses AS pa
    ON pa.user_id = u.id
ORDER BY pa.created_at DESC
LIMIT 50;
```

### Histórico completo de um usuário (`LEFT JOIN` com isolamento por `user_id`)
```sql
SELECT
    pa.id AS analysis_id,
    pa.status,
    bs.scientific_name,
    bs.common_name,
    pa.confidence_score,
    hd.general_health,
    ea.lighting_assessment,
    ea.drainage_assessment,
    pa.created_at
FROM plant_analyses AS pa
LEFT JOIN botanical_species AS bs
    ON bs.id = pa.botanical_species_id
LEFT JOIN health_diagnostics AS hd
    ON hd.analysis_id = pa.id
LEFT JOIN environmental_assessments AS ea
    ON ea.analysis_id = pa.id
WHERE pa.user_id = :user_id
ORDER BY pa.created_at DESC
LIMIT 20;
```

---

## 7. GROUP BY e HAVING — Espécies e Diagnósticos

### Contabilizar espécies identificadas
```sql
SELECT
    bs.scientific_name,
    bs.common_name,
    bs.family,
    COUNT(pa.id) AS total_analyses,
    ROUND(AVG(pa.confidence_score), 4) AS avg_confidence
FROM botanical_species AS bs
INNER JOIN plant_analyses AS pa
    ON pa.botanical_species_id = bs.id
GROUP BY bs.id, bs.scientific_name, bs.common_name, bs.family
HAVING COUNT(pa.id) >= 1
ORDER BY total_analyses DESC;
```

### Agrupar diagnósticos por espécie
```sql
SELECT
    bs.scientific_name,
    hd.general_health,
    hd.confidence_level,
    COUNT(hd.id) AS total_diagnostics
FROM health_diagnostics AS hd
INNER JOIN plant_analyses AS pa
    ON pa.id = hd.analysis_id
INNER JOIN botanical_species AS bs
    ON bs.id = pa.botanical_species_id
GROUP BY bs.scientific_name, hd.general_health, hd.confidence_level
ORDER BY total_diagnostics DESC, bs.scientific_name ASC;
```

---

## 8. Subqueries — Consultas Aninhadas e EXISTS

```sql
-- Análises que precisaram de fallback de IA (ex.: Grok)
SELECT pa.id, pa.status, pa.created_at
FROM plant_analyses AS pa
WHERE EXISTS (
    SELECT 1
    FROM ai_provider_logs AS log
    WHERE log.analysis_id = pa.id
      AND log.status = 'fallback_success'
)
ORDER BY pa.created_at DESC;
```

---

## 9. CTEs (WITH) — Telemetria de Provedores de IA

```sql
WITH provider_stats AS (
    SELECT
        provider,
        COUNT(*) AS total_calls,
        COUNT(*) FILTER (WHERE status <> 'success') AS non_ok_calls,
        ROUND(AVG(latency_ms)::numeric, 2) AS avg_latency_ms
    FROM ai_provider_logs
    WHERE created_at >= NOW() - INTERVAL '7 days'
    GROUP BY provider
)
SELECT
    provider,
    total_calls,
    non_ok_calls,
    ROUND((non_ok_calls::numeric / NULLIF(total_calls, 0)) * 100, 2) AS non_ok_pct,
    avg_latency_ms
FROM provider_stats
ORDER BY total_calls DESC;
```

---

## 10. Window Functions — Rankings e Evolução por Usuário

```sql
-- Identificações ranqueadas por confiança dentro de cada análise
SELECT
    pi.analysis_id,
    bs.scientific_name,
    pi.provider,
    pi.confidence_score,
    ROW_NUMBER() OVER (
        PARTITION BY pi.analysis_id
        ORDER BY pi.confidence_score DESC, pi.created_at ASC
    ) AS candidate_rank
FROM plant_identifications AS pi
LEFT JOIN botanical_species AS bs
    ON bs.id = pi.botanical_species_id;
```

---

## 11. Indexes — B-Tree, Compostos, Parciais e GIN (`pg_trgm`)

Todos os índices abaixo já estão aplicados no Neon PostgreSQL (migrations `0002_core_schema` e `0003_auth_sessions`):

- **Composto ordenado:** `ix_plant_analyses_user_created_at ON plant_analyses (user_id, created_at DESC)` — acelera o histórico paginado e o isolamento por usuário.
- **Parcial de sessões ativas:** `ix_user_sessions_user_id_active ON user_sessions (user_id, expires_at DESC) WHERE revoked_at IS NULL` — ignora sessões revogadas no índice.
- **GIN com trigramas (`pg_trgm`):** `ix_botanical_species_scientific_name_trgm` e `ix_botanical_species_common_name_trgm` — acelera buscas `ILIKE '%termo%'`.
- **Parcial de erros de IA:** `ix_ai_provider_logs_errors ON ai_provider_logs (created_at DESC) WHERE status <> 'success'`.

---

## 12. Views — Relatórios Consolidados

```sql
CREATE OR REPLACE VIEW vw_user_analysis_overview AS
SELECT
    pa.id AS analysis_id,
    pa.user_id,
    pa.status,
    bs.scientific_name,
    bs.common_name,
    pa.confidence_score,
    hd.general_health,
    ea.lighting_assessment,
    pa.created_at
FROM plant_analyses AS pa
LEFT JOIN botanical_species AS bs ON bs.id = pa.botanical_species_id
LEFT JOIN health_diagnostics AS hd ON hd.analysis_id = pa.id
LEFT JOIN environmental_assessments AS ea ON ea.analysis_id = pa.id;
```

---

## 13. Transactions — Atomicidade em Cadastro e Rotação de Sessão

No endpoint `POST /api/v1/auth/register`, a inserção em `users` e a criação da sessão inicial em `user_sessions` acontecem na **mesma transação**: se qualquer passo falhar, `ROLLBACK` evita contas órfãs sem sessão ou dados inconsistentes.

Na renovação (`POST /api/v1/auth/refresh`), a rotação do `refresh_token_hash` usa `UPDATE ... WHERE id = :session_id AND refresh_token_hash = :old_hash AND revoked_at IS NULL RETURNING ...`, garantindo atomicidade contra corrida/reuso de token antigo.

---

## 14. EXPLAIN (ANALYZE, BUFFERS) Real no Neon PostgreSQL 18.7

> **Regra de segurança:** nunca execute `EXPLAIN ANALYZE` em produção sobre comandos de escrita (`INSERT`/`UPDATE`/`DELETE`), pois `ANALYZE` executa a instrução de fato. Use apenas em consultas `SELECT` de leitura.

### Plano 1 — Histórico de um usuário (`plant_analyses` + `botanical_species`)
Executado sobre o banco real `neondb` (Neon PostgreSQL 18.7):

```text
Limit  (cost=20.10..20.10 rows=2 width=536) (actual time=0.045..0.046 rows=0.00 loops=1)
  Buffers: shared hit=5
  ->  Sort  (cost=20.10..20.10 rows=2 width=536)
        ->  Hash Right Join  (cost=9.53..20.09 rows=2 width=536)
              ->  Seq Scan on botanical_species bs  (never executed)
              ->  Hash  (cost=9.50..9.50 rows=2 width=134)
                    ->  Bitmap Heap Scan on plant_analyses pa
                          ->  Bitmap Index Scan on ix_plant_analyses_user_created_at
                                Index Cond: (user_id = '00000000-0000-0000-0000-000000000001'::uuid)
                                Index Searches: 1
Planning Time: 2.100 ms
Execution Time: 0.101 ms
```

**Análise prática:**
- O planejador escolheu imediatamente o índice composto `ix_plant_analyses_user_created_at` (`Bitmap Index Scan`, `Index Searches: 1`).
- Como não houve linhas retornadas na tabela recém-criada, o lado de `botanical_species` recebeu `(never executed)`, economizando I/O.
- `Execution Time: 0.101 ms` com `Buffers: shared hit=5`.

### Plano 2 — Busca `ILIKE '%monstera%'` em `botanical_species`
```text
Sort  (cost=10.51..10.52 rows=1 width=1110) (actual time=0.016..0.016 rows=0.00 loops=1)
  ->  Seq Scan on botanical_species  (cost=0.00..10.50 rows=1 width=1110)
        Filter: ((scientific_name)::text ~~* '%monstera%'::text)
Planning Time: 0.550 ms
Execution Time: 0.042 ms
```

**Lição importante de PostgreSQL:** mesmo com o índice GIN `ix_botanical_species_scientific_name_trgm` criado, o otimizador baseado em custo escolhe `Seq Scan` quando a tabela é muito pequena (custo de ler 1 página é menor que descer o índice). À medida que o catálogo cresce e o `ANALYZE` atualiza `pg_statistic`, o PostgreSQL passa automaticamente a usar `Bitmap Index Scan` sobre o índice GIN `pg_trgm`.

---

## 15. Consultas Parametrizadas e Prevenção de SQL Injection

Todos os repositórios em `backend/app/repositories/` (`user_repository.py`, `session_repository.py`, `analysis_repository.py`) utilizam exclusivamente consultas SQL parametrizadas com `sqlalchemy.text("... :param ...")`. Nenhuma entrada de usuário é concatenada em strings SQL.
