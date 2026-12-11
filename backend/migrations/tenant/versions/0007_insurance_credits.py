"""Avoirs assureur (retours après règlement)

Revision ID: 0007_insurance_credits
Revises: 0006_insurance
"""
from alembic import op
from sqlalchemy import text

revision = "0007_insurance_credits"
down_revision = "0006_insurance"
branch_labels = None
depends_on = None

STATEMENTS = [
    """CREATE TABLE IF NOT EXISTS insurance_credits (
        id UUID PRIMARY KEY, insurer_id UUID NOT NULL REFERENCES insurers(id),
        member_id UUID REFERENCES insured_members(id), claim_id UUID REFERENCES insurance_claims(id),
        sale_id UUID REFERENCES sales(id), sale_number VARCHAR(50), return_id UUID, return_number VARCHAR(50),
        beneficiary_name VARCHAR(255), amount DOUBLE PRECISION NOT NULL, reason TEXT,
        status VARCHAR(20) NOT NULL DEFAULT 'pending', statement_id UUID REFERENCES insurance_statements(id),
        applied_at TIMESTAMPTZ, created_by VARCHAR(50),
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(), updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW())""",
    "CREATE INDEX IF NOT EXISTS ix_insurance_credits_insurer_id ON insurance_credits (insurer_id)",
    "CREATE INDEX IF NOT EXISTS ix_insurance_credits_member_id ON insurance_credits (member_id)",
    "CREATE INDEX IF NOT EXISTS ix_insurance_credits_statement_id ON insurance_credits (statement_id)",
]


def upgrade():
    bind = op.get_bind()
    for stmt in STATEMENTS:
        bind.execute(text(stmt))


def downgrade():
    op.get_bind().execute(text("DROP TABLE IF EXISTS insurance_credits"))
