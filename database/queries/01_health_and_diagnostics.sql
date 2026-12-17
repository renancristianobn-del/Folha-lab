-- =============================================================================
-- FolhaLab - Consultas de Diagnostico e Inspecao do PostgreSQL (Fase 1)
-- Pode ser executado diretamente no DBeaver Community ou via psql.
-- =============================================================================

-- 1. Verificar versao, banco ativo, usuario e horario UTC do servidor
SELECT
    current_database() AS database_name,
    current_user AS connected_user,
    version() AS postgres_version,
    NOW() AS server_time;

-- 2. Listar extensoes instaladas no banco atual
SELECT
    extname AS extension_name,
    extversion AS version
FROM pg_extension
ORDER BY extname;

-- 3. Conferir versao atual registrada pelo Alembic
SELECT version_num
FROM alembic_version;

-- 4. Verificar funcoes criadas no schema public (ex.: set_updated_at)
SELECT
    routine_schema,
    routine_name,
    data_type AS return_type
FROM information_schema.routines
WHERE routine_schema = 'public'
ORDER BY routine_name;
