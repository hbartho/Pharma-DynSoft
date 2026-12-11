"""Remboursement direct d'un avoir assureur

Revision ID: 0008_insurance_credit_refund
Revises: 0007_insurance_credits
"""
from alembic import op
from sqlalchemy import text

revision = "0008_insurance_credit_refund"
down_revision = "0007_insurance_credits"
branch_labels = None
depends_on = None


def upgrade():
    op.get_bind().execute(text("ALTER TABLE insurance_credits ADD COLUMN IF NOT EXISTS refund JSON"))


def downgrade():
    op.get_bind().execute(text("ALTER TABLE insurance_credits DROP COLUMN IF EXISTS refund"))
