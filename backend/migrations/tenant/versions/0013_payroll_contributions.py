"""Paie : informations du bulletin (matricule, CNSS, naissance…) et cotisations non appliquées à un employé

Revision ID: 0013_payroll_contributions
Revises: 0012_payroll
"""
from alembic import op
from sqlalchemy import text

revision = "0013_payroll_contributions"
down_revision = "0012_payroll"
branch_labels = None
depends_on = None

COLUMNS = {
    "registration_number": "VARCHAR(50)", "cnss_number": "VARCHAR(50)", "pension_number": "VARCHAR(50)",
    "birth_date": "DATE", "family_status": "VARCHAR(30)", "dependents": "INTEGER", "exempt": "JSON",
}


def upgrade():
    for name, kind in COLUMNS.items():
        op.get_bind().execute(text(f"ALTER TABLE payroll_profiles ADD COLUMN IF NOT EXISTS {name} {kind}"))


def downgrade():
    for name in COLUMNS:
        op.get_bind().execute(text(f"ALTER TABLE payroll_profiles DROP COLUMN IF EXISTS {name}"))
