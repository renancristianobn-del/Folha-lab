"""Create user_sessions table for revocable authentication and refresh token rotation.

Revision ID: 0003_auth_sessions
Revises: 0002_core_schema
Create Date: 2026-12-17 15:36:00+00:00

Security Notes:
- Never stores plaintext refresh tokens; only their 64-char SHA-256 hex digest.
- Supports immediate server-side revocation on logout and token rotation on refresh.
- Uses a partial B-Tree index (`WHERE revoked_at IS NULL`) to keep active session lookups lean.
"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0003_auth_sessions"
down_revision: str | Sequence[str] | None = "0002_core_schema"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE user_sessions (
            id UUID NOT NULL DEFAULT gen_random_uuid(),
            user_id UUID NOT NULL,
            refresh_token_hash CHAR(64) NOT NULL,
            user_agent VARCHAR(255) NULL,
            ip_address VARCHAR(64) NULL,
            expires_at TIMESTAMPTZ NOT NULL,
            revoked_at TIMESTAMPTZ NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            last_used_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            CONSTRAINT pk_user_sessions PRIMARY KEY (id),
            CONSTRAINT uq_user_sessions_refresh_token_hash UNIQUE (refresh_token_hash),
            CONSTRAINT fk_user_sessions_user_id_users
                FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE,
            CONSTRAINT ck_user_sessions_expires_after_creation
                CHECK (expires_at > created_at)
        )
        """
    )
    op.execute(
        """
        CREATE INDEX ix_user_sessions_user_id_active
            ON user_sessions (user_id, expires_at DESC)
            WHERE revoked_at IS NULL
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS user_sessions")
