"""Gestion de paie : taux horaire des employés, avances sur salaire, paies du mois

Revision ID: 0012_payroll
Revises: 0011_expenses
"""
from alembic import op
from sqlalchemy import text

revision = "0012_payroll"
down_revision = "0011_expenses"
branch_labels = None
depends_on = None

STAMPS = "created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(), updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()"
STATEMENTS = [
    f"""CREATE TABLE IF NOT EXISTS payroll_profiles (
        id UUID PRIMARY KEY, user_id UUID NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE,
        hourly_rate DOUBLE PRECISION, job_title VARCHAR(100), hired_on DATE, {STAMPS})""",
    f"""CREATE TABLE IF NOT EXISTS payslips (
        id UUID PRIMARY KEY, user_id UUID NOT NULL REFERENCES users(id), month DATE NOT NULL,
        adjust_minutes INTEGER NOT NULL, adjust_note VARCHAR(255), bonuses JSON NOT NULL, deductions JSON NOT NULL, notes VARCHAR(500),
        snapshot JSON, net_amount DOUBLE PRECISION, carry_in DOUBLE PRECISION NOT NULL, carry_out DOUBLE PRECISION NOT NULL,
        expense_id UUID REFERENCES expenses(id), validated_at TIMESTAMPTZ, validated_by VARCHAR(50), {STAMPS},
        CONSTRAINT uq_payslip_user_month UNIQUE (user_id, month))""",
    f"""CREATE TABLE IF NOT EXISTS salary_advances (
        id UUID PRIMARY KEY, user_id UUID NOT NULL REFERENCES users(id), month DATE NOT NULL, note VARCHAR(200),
        expense_id UUID NOT NULL REFERENCES expenses(id), payslip_id UUID REFERENCES payslips(id), {STAMPS})""",
    "CREATE INDEX IF NOT EXISTS idx_salary_advance_user ON salary_advances (user_id, month)",
    # Administrateurs dont les accès ont été cochés un par un : la nouvelle page suit « Dépenses », où les salaires sont visibles
    """UPDATE users SET permissions = CAST(CAST(permissions AS jsonb) || '["/payroll"]' AS json), updated_at = NOW()
        WHERE UPPER(CAST(role AS text)) = 'ADMIN' AND json_typeof(permissions) = 'array'
          AND CAST(permissions AS jsonb) @> '["/expenses"]' AND NOT CAST(permissions AS jsonb) @> '["/payroll"]'""",
]


def upgrade():
    bind = op.get_bind()
    for stmt in STATEMENTS:
        bind.execute(text(stmt))


def downgrade():
    for table in ("salary_advances", "payslips", "payroll_profiles"):
        op.get_bind().execute(text(f"DROP TABLE IF EXISTS {table}"))
