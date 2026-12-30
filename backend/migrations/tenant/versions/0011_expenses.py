"""Dépenses courantes du commerce (électricité, loyer, salaires…)

Revision ID: 0011_expenses
Revises: 0010_shift_closing_details
"""
from alembic import op
from sqlalchemy import text

revision = "0011_expenses"
down_revision = "0010_shift_closing_details"
branch_labels = None
depends_on = None

STATEMENTS = [
    """CREATE TABLE IF NOT EXISTS expenses (
        id UUID PRIMARY KEY, expense_date DATE NOT NULL, category VARCHAR(40) NOT NULL,
        description VARCHAR(255), beneficiary VARCHAR(255), amount DOUBLE PRECISION NOT NULL,
        payment_method VARCHAR(50) NOT NULL, reference VARCHAR(100),
        shift_id UUID REFERENCES shifts(id) ON DELETE SET NULL,
        created_by VARCHAR(50), cancelled_at TIMESTAMPTZ, cancelled_by VARCHAR(50),
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(), updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW())""",
    "CREATE INDEX IF NOT EXISTS idx_expense_date ON expenses (expense_date)",
    "CREATE INDEX IF NOT EXISTS idx_expense_shift ON expenses (shift_id)",
    # Administrateurs dont les accès ont été cochés un par un : la nouvelle page suit « Solde Fournisseurs »
    """UPDATE users SET permissions = CAST(CAST(permissions AS jsonb) || '["/expenses"]' AS json), updated_at = NOW()
        WHERE UPPER(CAST(role AS text)) = 'ADMIN' AND json_typeof(permissions) = 'array'
          AND CAST(permissions AS jsonb) @> '["/supplier-debts"]' AND NOT CAST(permissions AS jsonb) @> '["/expenses"]'""",
]


def upgrade():
    bind = op.get_bind()
    for stmt in STATEMENTS:
        bind.execute(text(stmt))


def downgrade():
    op.get_bind().execute(text("DROP TABLE IF EXISTS expenses"))
