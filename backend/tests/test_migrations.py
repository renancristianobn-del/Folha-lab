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
    assert heads == ["0001_infra"]


def test_alembic_offline_upgrade_generates_expected_postgres_sql(
    capsys: pytest.CaptureFixture[str],
) -> None:
    alembic_cfg = Config(str(ALEMBIC_INI_PATH))
    command.upgrade(alembic_cfg, "head", sql=True)

    generated_sql = capsys.readouterr().out
    assert "CREATE EXTENSION IF NOT EXISTS pg_trgm;" in generated_sql
    assert "CREATE OR REPLACE FUNCTION public.set_updated_at()" in generated_sql
    assert "INSERT INTO alembic_version" in generated_sql
    assert ";;" not in generated_sql
