"""Clôture de caisse : attendu et constaté pour chaque moyen de paiement

Revision ID: 0010_shift_closing_details
Revises: 0009_shop_support
"""
from alembic import op
from sqlalchemy import text

revision = "0010_shift_closing_details"
down_revision = "0009_shop_support"
branch_labels = None
depends_on = None


def upgrade():
    op.get_bind().execute(text("ALTER TABLE shifts ADD COLUMN IF NOT EXISTS closing_details JSON"))


def downgrade():
    op.get_bind().execute(text("ALTER TABLE shifts DROP COLUMN IF EXISTS closing_details"))
