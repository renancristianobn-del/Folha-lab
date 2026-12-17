"""Infrastructure bootstrap: standard PostgreSQL extensions and updated_at trigger function.

Revision ID: 0001_infra
Revises:
Create Date: 2026-12-17 14:30:00+00:00

SQL Design Notes:
- Uses pure standard PostgreSQL DDL compatible with both Local PostgreSQL 16+
  and remote Neon PostgreSQL (zero vendor lock-in).
- PostgreSQL 13+ provides `gen_random_uuid()` natively in core (no extra
  extension required for UUIDv4 primary keys).
- Enables `pg_trgm` to support indexed fuzzy search on scientific and common
  plant names in Phase 2+ (`GIN` trigram indexes).
- Creates `public.set_updated_at()` trigger function so every domain table with
  an `updated_at TIMESTAMPTZ` column maintains consistent timestamps at the
  database layer — even when updates occur via DBeaver or raw SQL.
"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0001_infra"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
    op.execute(
        """
        CREATE OR REPLACE FUNCTION public.set_updated_at()
        RETURNS TRIGGER AS $$
        BEGIN
            NEW.updated_at = NOW();
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql
        """
    )


def downgrade() -> None:
    op.execute("DROP FUNCTION IF EXISTS public.set_updated_at()")
    op.execute("DROP EXTENSION IF EXISTS pg_trgm")
