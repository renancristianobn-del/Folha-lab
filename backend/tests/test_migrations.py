"""Tests validating Alembic migration graph and offline PostgreSQL DDL output."""

from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory

BACKEND_DIR = Path(__file__).resolve().parents[1]
ALEMBIC_INI_PATH = BACKEND_DIR / "alembic.ini"


def test_alembic_has_single_head_revision() -> None:
    alembic_cfg = Config(str(ALEMBIC_INI_PATH))
    script_dir = ScriptDirectory.from_config(alembic_cfg)
    heads = script_dir.get_heads()
    assert len(heads) == 1
    assert heads[0] in {"0003_auth_sessions", "0004_phase7_multimodal_rag"}


def test_alembic_offline_upgrade_generates_expected_postgres_sql(
    capsys: pytest.CaptureFixture[str],
) -> None:
    alembic_cfg = Config(str(ALEMBIC_INI_PATH))
    script_dir = ScriptDirectory.from_config(alembic_cfg)
    heads = script_dir.get_heads()
    command.upgrade(alembic_cfg, "head", sql=True)

    generated_sql = capsys.readouterr().out
    expected_snippets = [
        "CREATE EXTENSION IF NOT EXISTS pg_trgm;",
        "CREATE OR REPLACE FUNCTION public.set_updated_at()",
        "CREATE TABLE users",
        "CREATE TABLE botanical_species",
        "CREATE TABLE plant_analyses",
        "CREATE TABLE plant_images",
        "CREATE TABLE plant_identifications",
        "CREATE TABLE health_diagnostics",
        "CREATE TABLE environmental_assessments",
        "CREATE TABLE ai_provider_logs",
        "CREATE TABLE user_sessions",
        "ix_plant_analyses_user_created_at",
        "ix_botanical_species_scientific_name_trgm",
        "ix_user_sessions_user_id_active",
        "0003_auth_sessions",
    ]
    if heads == ["0004_phase7_multimodal_rag"]:
        expected_snippets.extend(
            [
                "CREATE TABLE IF NOT EXISTS botanical_knowledge_cache",
                "taxonomic_divergence_detected",
                "reconciliation_report",
                "nutritional_hypotheses",
                "scientific_references",
                "ix_botanical_knowledge_species_topic",
                "0004_phase7_multimodal_rag",
            ]
        )
    for snippet in expected_snippets:
        assert snippet in generated_sql
    assert ";;" not in generated_sql
