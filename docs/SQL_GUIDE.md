# Guia Prático de SQL (PostgreSQL) — FolhaLab

Este guia existe porque o **FolhaLab** é, além de uma plataforma open source de inteligência botânica, um laboratório prático de engenharia de dados, SQL padrão PostgreSQL e administração de bancos relacionais (local + Neon + DBeaver Community).

> **Nota sobre a Fase 1:** Na Fase 1, a migration `0001_infra` cria a infraestrutura base (`pg_trgm` e `public.set_updated_at()`). Os exemplos abaixo utilizam o esquema relacional real do FolhaLab (as 8 entidades que serão criadas via migrations na Fase 2) e consultas de diagnóstico já executáveis na Fase 1 (`database/queries/01_health_and_diagnostics.sql`).

---

## Índice

1. [Constraints e Integridade Relacional](#1-constraints-e-integridade-relacional)
2. [SELECT — Projeção, Filtros e Ordenação](#2-select--projeção-filtros-e-ordenação)
3. [INSERT — Inserção Segura e UPSERT](#3-insert--inserção-segura-e-upsert)
4. [UPDATE — Atualizações Controladas com RETURNING](#4-update--atualizações-controladas-com-returning)
5. [DELETE — Exclusão e Integridade Referencial](#5-delete--exclusão-e-integridade-referencial)
6. [JOIN — Combinando Entidades do FolhaLab](#6-join--combinando-entidades-do-folhalab)
7. [GROUP BY e HAVING — Agregações Analíticas](#7-group-by-e-having--agregações-analíticas)
8. [Subqueries — Consultas Aninhadas e EXISTS](#8-subqueries--consultas-aninhadas-e-exists)
9. [CTEs (WITH) — Consultas Legíveis em Etapas](#9-ctes-with--consultas-legíveis-em-etapas)
10. [Window Functions — Rankings e Comparações Históricas](#10-window-functions--rankings-e-comparações-históricas)
11. [Indexes — B-Tree, Compostos, Parciais e GIN](#11-indexes--b-tree-compostos-parciais-e-gin)
12. [Views — Abstração de Relatórios Reutilizáveis](#12-views--abstração-de-relatórios-reutilizáveis)
13. [Transactions — Atomicidade e Isolamento](#13-transactions--atomicidade-e-isolamento)
14. [Otimização com EXPLAIN (ANALYZE, BUFFERS)](#14-otimização-com-explain-analyze-buffers)
15. [Consultas Parametrizadas e Prevenção de SQL Injection](#15-consultas-parametrizadas-e-prevenção-de-sql-injection)

---

## 1. Constraints e Integridade Relacional

No PostgreSQL, regras de integridade pertencem ao banco — não apenas ao código Python. Exemplo real da tabela `plant_identifications` (Fase 2):

```sql
CREATE TABLE plant_identifications (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    analysis_id UUID NOT NULL
        CONSTRAINT fk_plant_identifications_analysis_id_plant_analyses
        REFERENCES plant_analyses(id) ON DELETE CASCADE,
    species_id UUID NULL
        CONSTRAINT fk_plant_identifications_species_id_botanical_species
        REFERENCES botanical_species(id) ON DELETE RESTRICT,
    source_provider VARCHAR(32) NOT NULL
        CONSTRAINT ck_plant_identifications_provider
        CHECK (source_provider IN ('plantnet', 'gbif', 'manual')),
    confidence_score NUMERIC(5, 4) NOT NULL
        CONSTRAINT ck_plant_identifications_confidence_range
        CHECK (confidence_score >= 0.0000 AND confidence_score <= 1.0000),
    is_primary BOOLEAN NOT NULL DEFAULT FALSE,
    raw_candidates JSONB NOT NULL DEFAULT '[]'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
```

**Por que cada constraint existe?**
- `PRIMARY KEY` com `UUID` + `gen_random_uuid()`: identifica cada registro sem expor contadores sequenciais.
- `ON DELETE CASCADE` em `analysis_id`: apagar uma análise remove automaticamente suas identificações filhas.
- `ON DELETE RESTRICT` em `species_id`: impede apagar uma espécie botânica do catálogo enquanto houver análises vinculadas.
- `CHECK (confidence_score >= 0 AND confidence_score <= 1)`: impede pontuações inválidas diretamente na engine PostgreSQL.
- `NUMERIC(5, 4)` em vez de `FLOAT`: evita imprecisões de ponto flutuante binário em pontuações de confiança.

---

## 2. SELECT — Projeção, Filtros e Ordenação

Sempre evite `SELECT *` em código de produção: projete apenas as colunas necessárias para reduzir I/O e tráfego de rede (especialmente relevante no Neon PostgreSQL).

```sql
-- Diagnóstico imediato (executável já na Fase 1)
SELECT
    current_database() AS database_name,
    version() AS postgres_version,
    NOW() AS server_time;

-- Exemplo de domínio (Fase 2+): análises recentes concluídas de um usuário
SELECT
    id,
    status,
    location_context,
    created_at
FROM plant_analyses
WHERE user_id = :user_id
  AND status = 'completed'
ORDER BY created_at DESC
LIMIT 20 OFFSET 0;
```

---

## 3. INSERT — Inserção Segura e UPSERT

Use `RETURNING` para obter campos gerados pelo banco (`id`, `created_at`) sem fazer uma segunda consulta, e `ON CONFLICT` para inserções idempotentes no catálogo botânico.

```sql
-- Inserir ou atualizar espécie taxonômica vinda do GBIF sem duplicar scientific_name
INSERT INTO botanical_species (
    scientific_name,
    common_name,
    family,
    genus,
    gbif_taxon_key
)
VALUES (
    'Monstera deliciosa',
    'Costela-de-adão',
    'Araceae',
    'Monstera',
    2868241
)
ON CONFLICT (scientific_name)
DO UPDATE SET
    common_name = COALESCE(EXCLUDED.common_name, botanical_species.common_name),
    gbif_taxon_key = COALESCE(EXCLUDED.gbif_taxon_key, botanical_species.gbif_taxon_key)
RETURNING id, scientific_name, updated_at;
```

> Observe que a trigger `public.set_updated_at()` (criada na migration `0001_infra`) atualizará `updated_at` automaticamente no `DO UPDATE`.

---

## 4. UPDATE — Atualizações Controladas com RETURNING

Sempre restrinja `UPDATE` com `WHERE` específico (incluindo `user_id` quando for recurso pertencente a um usuário para evitar IDOR).

```sql
UPDATE plant_analyses
SET
    status = 'completed',
    user_notes = :notes
WHERE id = :analysis_id
  AND user_id = :user_id
  AND status = 'processing'
RETURNING id, status, updated_at;
```

---

## 5. DELETE — Exclusão e Integridade Referencial

```sql
-- Remove uma análise pertencente ao usuário autenticado.
-- plant_images, plant_identifications, health_diagnostics e environmental_assessments
-- são removidos em cascata via ON DELETE CASCADE.
-- ai_provider_logs preserva o registro técnico definindo analysis_id = NULL (ON DELETE SET NULL).
DELETE FROM plant_analyses
WHERE id = :analysis_id
  AND user_id = :user_id
RETURNING id;
```

---

## 6. JOIN — Combinando Entidades do FolhaLab

- `INNER JOIN`: exige correspondência em ambas as tabelas.
- `LEFT JOIN`: preserva o registro da esquerda mesmo quando ainda não há espécie identificada (ex.: confiança insuficiente) ou avaliação ambiental opcional.

```sql
SELECT
    pa.id AS analysis_id,
    u.full_name AS author_name,
    pa.status,
    bs.scientific_name,
    bs.common_name,
    pi.confidence_score,
    hd.overall_condition,
    hd.hydration_signal,
    ea.apparent_light_level,
    pa.created_at
FROM plant_analyses AS pa
INNER JOIN users AS u
    ON u.id = pa.user_id
LEFT JOIN plant_identifications AS pi
    ON pi.analysis_id = pa.id
   AND pi.is_primary = TRUE
LEFT JOIN botanical_species AS bs
    ON bs.id = pi.species_id
LEFT JOIN health_diagnostics AS hd
    ON hd.analysis_id = pa.id
LEFT JOIN environmental_assessments AS ea
    ON ea.analysis_id = pa.id
WHERE pa.user_id = :user_id
ORDER BY pa.created_at DESC;
```

---

## 7. GROUP BY e HAVING — Agregações Analíticas

- `WHERE` filtra **linhas antes** da agregação.
- `HAVING` filtra **grupos depois** da agregação.

```sql
-- Espécies identificadas com pelo menos 5 análises confiáveis nos últimos 30 dias
SELECT
    bs.family,
    bs.scientific_name,
    COUNT(pi.id) AS total_identifications,
    ROUND(AVG(pi.confidence_score), 4) AS avg_confidence
FROM plant_identifications AS pi
INNER JOIN botanical_species AS bs
    ON bs.id = pi.species_id
WHERE pi.is_primary = TRUE
  AND pi.created_at >= NOW() - INTERVAL '30 days'
GROUP BY bs.family, bs.scientific_name
HAVING COUNT(pi.id) >= 5
   AND AVG(pi.confidence_score) >= 0.70
ORDER BY total_identifications DESC;
```

---

## 8. Subqueries — Consultas Aninhadas e EXISTS

Use `EXISTS` quando você só precisa saber se existe ao menos um registro relacionado — o otimizador do PostgreSQL interrompe a varredura na primeira correspondência (Semi Join).

```sql
-- Análises que tiveram fallback de IA (Gemini falhou e Grok assumiu)
SELECT
    pa.id,
    pa.status,
    pa.created_at
FROM plant_analyses AS pa
WHERE EXISTS (
    SELECT 1
    FROM ai_provider_logs AS log
    WHERE log.analysis_id = pa.id
      AND log.used_fallback = TRUE
)
ORDER BY pa.created_at DESC;
```

---

## 9. CTEs (WITH) — Consultas Legíveis em Etapas

Common Table Expressions dividem consultas complexas em blocos nomeados e fáceis de auditar.

```sql
WITH provider_stats AS (
    SELECT
        provider_name,
        COUNT(*) AS total_calls,
        COUNT(*) FILTER (WHERE status = 'error') AS failed_calls,
        ROUND(AVG(latency_ms)::numeric, 2) AS avg_latency_ms,
        PERCENTILE_CONT(0.95) WITHIN GROUP (ORDER BY latency_ms) AS p95_latency_ms
    FROM ai_provider_logs
    WHERE created_at >= NOW() - INTERVAL '7 days'
    GROUP BY provider_name
)
SELECT
    provider_name,
    total_calls,
    failed_calls,
    ROUND((failed_calls::numeric / NULLIF(total_calls, 0)) * 100, 2) AS error_rate_pct,
    avg_latency_ms,
    ROUND(p95_latency_ms::numeric, 2) AS p95_latency_ms
FROM provider_stats
ORDER BY total_calls DESC;
```

---

## 10. Window Functions — Rankings e Comparações Históricas

Ao contrário de `GROUP BY`, Window Functions **não colapsam linhas**: permitem ranquear candidatos ou comparar uma análise com a anterior do mesmo usuário.

```sql
-- Top 3 espécies candidatas por análise usando ROW_NUMBER()
WITH ranked_candidates AS (
    SELECT
        pi.analysis_id,
        bs.scientific_name,
        pi.confidence_score,
        ROW_NUMBER() OVER (
            PARTITION BY pi.analysis_id
            ORDER BY pi.confidence_score DESC, pi.created_at ASC
        ) AS candidate_rank,
        AVG(pi.confidence_score) OVER (
            PARTITION BY pi.analysis_id
        ) AS analysis_avg_confidence
    FROM plant_identifications AS pi
    INNER JOIN botanical_species AS bs
        ON bs.id = pi.species_id
)
SELECT
    analysis_id,
    candidate_rank,
    scientific_name,
    confidence_score,
    ROUND(analysis_avg_confidence, 4) AS analysis_avg_confidence
FROM ranked_candidates
WHERE candidate_rank <= 3
ORDER BY analysis_id, candidate_rank;
```

```sql
-- Comparar intervalo entre análises consecutivas de cada usuário usando LAG()
SELECT
    user_id,
    id AS analysis_id,
    created_at,
    LAG(created_at) OVER (
        PARTITION BY user_id
        ORDER BY created_at
    ) AS previous_analysis_at,
    created_at - LAG(created_at) OVER (
        PARTITION BY user_id
        ORDER BY created_at
    ) AS time_since_previous
FROM plant_analyses
ORDER BY user_id, created_at;
```

---

## 11. Indexes — B-Tree, Compostos, Parciais e GIN

Índices aceleram leituras, mas têm custo em `INSERT`/`UPDATE` e armazenamento. Sempre crie índices justificados por padrões reais de consulta:

```sql
-- 1. Índice B-Tree composto para histórico paginado por usuário (mais recente primeiro)
CREATE INDEX ix_plant_analyses_user_created_at
    ON plant_analyses (user_id, created_at DESC);

-- 2. Índice único parcial: garante no máximo UMA identificação primária por análise
CREATE UNIQUE INDEX uq_plant_identifications_primary_per_analysis
    ON plant_identifications (analysis_id)
    WHERE is_primary = TRUE;

-- 3. Índice GIN com pg_trgm (extensão habilitada na migration 0001_infra)
--    Acelera buscas parciais: WHERE scientific_name ILIKE '%monstera%'
CREATE INDEX ix_botanical_species_scientific_name_trgm
    ON botanical_species USING GIN (scientific_name gin_trgm_ops);

-- 4. Índice parcial para monitorar apenas erros recentes de provedores de IA
CREATE INDEX ix_ai_provider_logs_errors_created_at
    ON ai_provider_logs (created_at DESC)
    WHERE status = 'error';
```

---

## 12. Views — Abstração de Relatórios Reutilizáveis

Views encapsulam `JOIN`s recorrentes mantendo o SQL centralizado e auditável no banco.

```sql
CREATE OR REPLACE VIEW vw_analysis_summary AS
SELECT
    pa.id AS analysis_id,
    pa.user_id,
    pa.status,
    bs.scientific_name,
    bs.common_name,
    bs.family,
    pi.confidence_score AS identification_confidence,
    hd.overall_condition,
    hd.hydration_signal,
    ea.apparent_light_level,
    ea.physical_measurement_recommended,
    pa.created_at
FROM plant_analyses AS pa
LEFT JOIN plant_identifications AS pi
    ON pi.analysis_id = pa.id
   AND pi.is_primary = TRUE
LEFT JOIN botanical_species AS bs
    ON bs.id = pi.species_id
LEFT JOIN health_diagnostics AS hd
    ON hd.analysis_id = pa.id
LEFT JOIN environmental_assessments AS ea
    ON ea.analysis_id = pa.id;
```

---

## 13. Transactions — Atomicidade e Isolamento

Operações que gravam em múltiplas tabelas (ex.: criar uma análise e registrar os metadados das imagens enviadas) devem ocorrer dentro de uma única transação (`ACID`): ou tudo persiste, ou nada persiste.

```sql
BEGIN;

-- 1. Cria a análise
INSERT INTO plant_analyses (id, user_id, status, location_context)
VALUES (
    '11111111-1111-4111-8111-111111111111',
    '22222222-2222-4222-8222-222222222222',
    'pending',
    'varanda com sol indireto'
);

SAVEPOINT before_images;

-- 2. Registra metadados da imagem vinculada
INSERT INTO plant_images (
    analysis_id,
    image_role,
    storage_key,
    mime_type,
    file_size_bytes,
    width_px,
    height_px,
    sha256_hash
)
VALUES (
    '11111111-1111-4111-8111-111111111111',
    'leaf',
    'uploads/2026/12/leaf-01.webp',
    'image/webp',
    245120,
    1280,
    960,
    'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855'
);

-- Em caso de erro parcial recuperável: ROLLBACK TO SAVEPOINT before_images;
-- Em caso de erro fatal: ROLLBACK;
COMMIT;
```

---

## 14. Otimização com EXPLAIN (ANALYZE, BUFFERS)

Nunca adivinhe performance de consultas: meça com `EXPLAIN (ANALYZE, BUFFERS)`.

> **Atenção:** `EXPLAIN ANALYZE` **executa** a consulta de verdade. Para testar `UPDATE` ou `DELETE` sem alterar dados, envolva em `BEGIN; EXPLAIN (ANALYZE, BUFFERS) ...; ROLLBACK;`.

### Exemplo: Antes e Depois do Índice Composto

```sql
EXPLAIN (ANALYZE, BUFFERS)
SELECT id, status, created_at
FROM plant_analyses
WHERE user_id = '22222222-2222-4222-8222-222222222222'
ORDER BY created_at DESC
LIMIT 20;
```

**O que observar no plano de execução:**
1. **Sem índice composto (`user_id, created_at DESC`):**
   - Aparecerá `Seq Scan on plant_analyses` + `Sort (top-N heapsort)`, lendo todas as páginas da tabela (`Buffers: shared hit=... read=...`).
2. **Com `ix_plant_analyses_user_created_at`:**
   - Aparecerá `Index Scan using ix_plant_analyses_user_created_at on plant_analyses` **sem etapa de `Sort`**, pois as tuplas já saem na ordem exata de `created_at DESC`.
3. **Verifique sempre:**
   - `actual time` vs `cost` estimado (se houver grande divergência, execute `ANALYZE plant_analyses;` para atualizar estatísticas do planner).
   - `Rows Removed by Filter`: número alto indica que o índice não está seletivo o suficiente.
   - `Buffers: shared read`: páginas buscadas do disco; reduzir leituras melhora drasticamente a latência no Neon.

### Exemplo: Busca Textual com `pg_trgm`

```sql
EXPLAIN (ANALYZE, BUFFERS)
SELECT id, scientific_name, common_name
FROM botanical_species
WHERE scientific_name ILIKE '%monstera%';
```

- Um índice B-Tree comum **não** ajuda em `ILIKE '%termo%'` (wildcard no início).
- Com o índice `GIN (scientific_name gin_trgm_ops)` habilitado pela extensão `pg_trgm` (já instalada na migration `0001_infra`), o PostgreSQL usa `Bitmap Index Scan` em vez de `Seq Scan`.

---

## 15. Consultas Parametrizadas e Prevenção de SQL Injection

**NUNCA** concatene strings de usuário em consultas SQL (`f"SELECT ... WHERE email = '{email}'"`).

No FolhaLab, toda consulta SQL explícita via SQLAlchemy 2.0 usa **parâmetros vinculados (`:param`)**, enviados separadamente ao driver `psycopg`:

```python
from sqlalchemy import text
from sqlalchemy.orm import Session

SQL_FIND_SPECIES = text(
    """
    SELECT id, scientific_name, common_name
    FROM botanical_species
    WHERE scientific_name ILIKE :pattern
    ORDER BY scientific_name
    LIMIT :limit
    """
)


def search_species(session: Session, query: str, limit: int = 10):
    return session.execute(
        SQL_FIND_SPECIES,
        {"pattern": f"%{query.strip()}%", "limit": limit},
    ).mappings().all()
```

Dessa forma, mesmo que `query` contenha `'; DROP TABLE users; --`, o PostgreSQL trata o valor estritamente como dado literal, nunca como código SQL executável.
