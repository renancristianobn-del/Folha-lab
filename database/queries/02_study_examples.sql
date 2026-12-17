-- =============================================================================
-- FolhaLab - Script de Estudo SQL (Referencia para DBeaver / psql)
-- As consultas abaixo correspondem aos exemplos documentados em docs/SQL_GUIDE.md
-- e se tornam executaveis apos a criacao das tabelas de dominio na Fase 2.
-- =============================================================================

-- Exemplo 1: Resumo de analises com JOINs explicitos
/*
SELECT
    pa.id AS analysis_id,
    u.full_name AS author_name,
    pa.status,
    bs.scientific_name,
    pi.confidence_score,
    hd.overall_condition,
    ea.apparent_light_level,
    pa.created_at
FROM plant_analyses AS pa
INNER JOIN users AS u ON u.id = pa.user_id
LEFT JOIN plant_identifications AS pi
    ON pi.analysis_id = pa.id AND pi.is_primary = TRUE
LEFT JOIN botanical_species AS bs ON bs.id = pi.species_id
LEFT JOIN health_diagnostics AS hd ON hd.analysis_id = pa.id
LEFT JOIN environmental_assessments AS ea ON ea.analysis_id = pa.id
ORDER BY pa.created_at DESC
LIMIT 20;
*/

-- Exemplo 2: CTE para taxa de erro e latencia p95 dos provedores de IA
/*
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
*/

-- Exemplo 3: Inspecao de plano de execucao com EXPLAIN (ANALYZE, BUFFERS)
/*
EXPLAIN (ANALYZE, BUFFERS)
SELECT id, scientific_name, common_name
FROM botanical_species
WHERE scientific_name ILIKE '%monstera%';
*/
