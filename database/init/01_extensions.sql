-- =============================================================================
-- FolhaLab - Script de inicializacao do PostgreSQL local (Docker Compose)
-- Executado automaticamente na primeira criacao do volume PostgreSQL.
-- Mantem 100% de compatibilidade com PostgreSQL padrao e Neon PostgreSQL.
-- =============================================================================

-- Extensao padrao para busca textual aproximada (trigramas) de nomes cientificos/populares
CREATE EXTENSION IF NOT EXISTS pg_trgm;
