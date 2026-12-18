-- =============================================================================
-- FolhaLab - Consultas Demonstrativas e de Estudo SQL (PostgreSQL 16/18 - Fase 2)
-- Todas as consultas abaixo sao SOMENTE LEITURA e executaveis diretamente no
-- DBeaver Community conectado ao Neon PostgreSQL ou ao PostgreSQL local.
-- =============================================================================

-- 1. Listar usuarios (sem expor password_hash)
SELECT
    id,
    name,
    email,
    is_active,
    created_at,
    updated_at
FROM users
ORDER BY created_at DESC
LIMIT 50;

-- 2. Consultar analises com sua especie consolidada (se houver)
SELECT
    pa.id AS analysis_id,
    pa.status,
    bs.scientific_name,
    bs.common_name,
    pa.confidence_score,
    pa.created_at
FROM plant_analyses AS pa
LEFT JOIN botanical_species AS bs
    ON bs.id = pa.botanical_species_id
ORDER BY pa.created_at DESC
LIMIT 50;

-- 3. Relacionar usuarios e analises com JOIN
SELECT
    u.id AS user_id,
    u.name AS user_name,
    u.email,
    pa.id AS analysis_id,
    pa.status,
    pa.confidence_score,
    pa.created_at AS analysis_created_at
FROM users AS u
INNER JOIN plant_analyses AS pa
    ON pa.user_id = u.id
ORDER BY pa.created_at DESC
LIMIT 50;

-- 4. Contabilizar especies identificadas (GROUP BY + COUNT + AVG)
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
ORDER BY total_analyses DESC, bs.scientific_name ASC;

-- 5. Agrupar diagnosticos visuais de saude por especie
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

-- 6. Identificar analises recentes (ultimos 7 dias) com contagem de imagens
SELECT
    pa.id AS analysis_id,
    u.name AS author_name,
    pa.status,
    COUNT(img.id) AS total_images,
    pa.created_at
FROM plant_analyses AS pa
INNER JOIN users AS u
    ON u.id = pa.user_id
LEFT JOIN plant_images AS img
    ON img.analysis_id = pa.id
WHERE pa.created_at >= NOW() - INTERVAL '7 days'
GROUP BY pa.id, u.name, pa.status, pa.created_at
ORDER BY pa.created_at DESC;

-- 7. Consultar o historico completo de um usuario especifico (isolamento por user_id)
-- Substitua o UUID abaixo pelo id real de um usuario ao testar no DBeaver.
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
WHERE pa.user_id = '00000000-0000-0000-0000-000000000001'::uuid
ORDER BY pa.created_at DESC
LIMIT 20;

-- 8. EXPLAIN (ANALYZE, BUFFERS) somente leitura - historico paginado por usuario
EXPLAIN (ANALYZE, BUFFERS)
SELECT
    pa.id,
    pa.status,
    bs.scientific_name,
    pa.confidence_score,
    pa.created_at
FROM plant_analyses AS pa
LEFT JOIN botanical_species AS bs
    ON bs.id = pa.botanical_species_id
WHERE pa.user_id = '00000000-0000-0000-0000-000000000001'::uuid
ORDER BY pa.created_at DESC
LIMIT 20;

-- 9. EXPLAIN (ANALYZE, BUFFERS) somente leitura - busca por nome cientifico (pg_trgm)
EXPLAIN (ANALYZE, BUFFERS)
SELECT
    id,
    scientific_name,
    common_name,
    family
FROM botanical_species
WHERE scientific_name ILIKE '%monstera%'
ORDER BY scientific_name;
