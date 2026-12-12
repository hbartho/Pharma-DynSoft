"""Code CIP du produit (commandes fournisseur), distinct du code-barres

Revision ID: 0009_product_cip
Revises: 0008_insurance_credit_refund
"""
from alembic import op
from sqlalchemy import text

revision = "0009_product_cip"
down_revision = "0008_insurance_credit_refund"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    bind.execute(text("ALTER TABLE products ADD COLUMN IF NOT EXISTS cip VARCHAR(50)"))
    bind.execute(text("CREATE INDEX IF NOT EXISTS ix_products_cip ON products (cip)"))


def downgrade():
    op.get_bind().execute(text("ALTER TABLE products DROP COLUMN IF EXISTS cip"))
