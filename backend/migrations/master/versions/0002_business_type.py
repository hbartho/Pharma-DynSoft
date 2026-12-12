"""Ajout business_type aux tenants pour distinguer pharmacies et boutiques

Revision ID: 0002_business_type
Revises: 0001_baseline
"""
from alembic import op
from sqlalchemy import text

revision = "0002_business_type"
down_revision = "0001_baseline"
branch_labels = None
depends_on = None


def upgrade():
    # Ajouter la colonne business_type avec 'pharmacy' comme défaut
    # Les pharmacies existantes gardent leur type automatiquement
    op.get_bind().execute(text("""
        ALTER TABLE tenants 
        ADD COLUMN IF NOT EXISTS business_type VARCHAR(20) DEFAULT 'pharmacy' NOT NULL
    """))


def downgrade():
    op.get_bind().execute(text("ALTER TABLE tenants DROP COLUMN IF EXISTS business_type"))
