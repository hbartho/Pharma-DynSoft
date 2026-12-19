"""Actions de l'admin relayées du cloud vers le serveur local

Revision ID: 0003_remote_commands
Revises: 0002_business_type
"""
from alembic import op
from sqlalchemy import text

revision = "0003_remote_commands"
down_revision = "0002_business_type"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    bind.execute(text("ALTER TABLE sync_state ADD COLUMN IF NOT EXISTS last_poll_at TIMESTAMPTZ"))
    bind.execute(text("""
        CREATE TABLE IF NOT EXISTS remote_commands (
            id UUID PRIMARY KEY,
            tenant_slug VARCHAR(100) NOT NULL,
            method VARCHAR(10) NOT NULL,
            path VARCHAR(500) NOT NULL,
            query TEXT NOT NULL DEFAULT '',
            body TEXT NOT NULL DEFAULT '',
            content_type VARCHAR(200) NOT NULL DEFAULT '',
            "user" JSON NOT NULL DEFAULT '{}',
            status VARCHAR(20) NOT NULL DEFAULT 'pending',
            claimed_at TIMESTAMPTZ,
            executed_at TIMESTAMPTZ,
            synced_at TIMESTAMPTZ,
            response_status INTEGER,
            response_body TEXT,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
    """))
    bind.execute(text("CREATE INDEX IF NOT EXISTS ix_remote_commands_slug_status ON remote_commands (tenant_slug, status)"))


def downgrade():
    op.get_bind().execute(text("DROP TABLE IF EXISTS remote_commands"))
    op.get_bind().execute(text("ALTER TABLE sync_state DROP COLUMN IF EXISTS last_poll_at"))
