"""Clients assurés : assureurs, entreprises, cartes d'assuré, ayants droit, créances et bordereaux.

Revision ID: 0006_insurance
Revises: 0005_perf_indexes
Create Date: 2026-07-01
"""
from alembic import op
from sqlalchemy import text

revision = "0006_insurance"
down_revision = "0005_perf_indexes"
branch_labels = None
depends_on = None

STATEMENTS = [
    "ALTER TABLE products ADD COLUMN IF NOT EXISTS non_refundable BOOLEAN NOT NULL DEFAULT FALSE",
    "ALTER TABLE sales ADD COLUMN IF NOT EXISTS insurance_amount DOUBLE PRECISION NOT NULL DEFAULT 0",
    """CREATE TABLE IF NOT EXISTS insurers (
        id UUID PRIMARY KEY, name VARCHAR(255) NOT NULL, code VARCHAR(50), phone VARCHAR(50), email VARCHAR(255),
        address TEXT, contact_name VARCHAR(255), notes TEXT, is_active BOOLEAN NOT NULL DEFAULT TRUE,
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(), updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW())""",
    "CREATE INDEX IF NOT EXISTS ix_insurers_name ON insurers (name)",
    """CREATE TABLE IF NOT EXISTS employers (
        id UUID PRIMARY KEY, name VARCHAR(255) NOT NULL, insurer_id UUID REFERENCES insurers(id), phone VARCHAR(50),
        email VARCHAR(255), address TEXT, contact_name VARCHAR(255), notes TEXT, is_active BOOLEAN NOT NULL DEFAULT TRUE,
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(), updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW())""",
    "CREATE INDEX IF NOT EXISTS ix_employers_name ON employers (name)",
    """CREATE TABLE IF NOT EXISTS insured_members (
        id UUID PRIMARY KEY, customer_id UUID NOT NULL UNIQUE REFERENCES customers(id),
        insurer_id UUID NOT NULL REFERENCES insurers(id), employer_id UUID REFERENCES employers(id),
        card_number VARCHAR(100) NOT NULL, coverage_rate DOUBLE PRECISION NOT NULL DEFAULT 80,
        ceiling_amount DOUBLE PRECISION, ceiling_period VARCHAR(10), valid_from DATE, valid_until DATE, notes TEXT,
        is_active BOOLEAN NOT NULL DEFAULT TRUE,
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(), updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW())""",
    "CREATE INDEX IF NOT EXISTS ix_insured_members_card_number ON insured_members (card_number)",
    "CREATE INDEX IF NOT EXISTS idx_insured_member_insurer ON insured_members (insurer_id)",
    "CREATE INDEX IF NOT EXISTS idx_insured_member_employer ON insured_members (employer_id)",
    """CREATE TABLE IF NOT EXISTS insured_dependents (
        id UUID PRIMARY KEY, member_id UUID NOT NULL REFERENCES insured_members(id) ON DELETE CASCADE,
        name VARCHAR(255) NOT NULL, relationship_type VARCHAR(30) NOT NULL DEFAULT 'enfant', birth_date DATE,
        is_active BOOLEAN NOT NULL DEFAULT TRUE,
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(), updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW())""",
    "CREATE INDEX IF NOT EXISTS ix_insured_dependents_member_id ON insured_dependents (member_id)",
    """CREATE TABLE IF NOT EXISTS insurance_statements (
        id UUID PRIMARY KEY, insurer_id UUID NOT NULL REFERENCES insurers(id), statement_number VARCHAR(50) NOT NULL UNIQUE,
        period_start DATE NOT NULL, period_end DATE NOT NULL, total_amount DOUBLE PRECISION NOT NULL DEFAULT 0,
        paid_amount DOUBLE PRECISION NOT NULL DEFAULT 0, status VARCHAR(20) NOT NULL DEFAULT 'draft',
        payments JSON NOT NULL DEFAULT '[]'::json, sent_at TIMESTAMPTZ, notes TEXT, created_by VARCHAR(50),
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(), updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW())""",
    "CREATE INDEX IF NOT EXISTS ix_insurance_statements_insurer_id ON insurance_statements (insurer_id)",
    """CREATE TABLE IF NOT EXISTS insurance_claims (
        id UUID PRIMARY KEY, sale_id UUID NOT NULL UNIQUE REFERENCES sales(id), sale_number VARCHAR(50),
        insurer_id UUID NOT NULL REFERENCES insurers(id), member_id UUID NOT NULL REFERENCES insured_members(id),
        dependent_id UUID REFERENCES insured_dependents(id), employer_id UUID REFERENCES employers(id),
        statement_id UUID REFERENCES insurance_statements(id), beneficiary_name VARCHAR(255), card_number VARCHAR(100),
        coverage_rate DOUBLE PRECISION NOT NULL, eligible_amount DOUBLE PRECISION NOT NULL,
        covered_amount DOUBLE PRECISION NOT NULL, patient_amount DOUBLE PRECISION NOT NULL,
        rejected_amount DOUBLE PRECISION NOT NULL DEFAULT 0, rejection_reason TEXT,
        status VARCHAR(20) NOT NULL DEFAULT 'pending', notes TEXT,
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(), updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW())""",
    "CREATE INDEX IF NOT EXISTS idx_claim_insurer_status ON insurance_claims (insurer_id, status)",
    "CREATE INDEX IF NOT EXISTS idx_claim_member_date ON insurance_claims (member_id, created_at)",
    "CREATE INDEX IF NOT EXISTS ix_insurance_claims_statement_id ON insurance_claims (statement_id)",
]


def upgrade():
    bind = op.get_bind()
    for stmt in STATEMENTS:
        bind.execute(text(stmt))


def downgrade():
    bind = op.get_bind()
    for table in ("insurance_claims", "insurance_statements", "insured_dependents", "insured_members", "employers", "insurers"):
        bind.execute(text(f"DROP TABLE IF EXISTS {table}"))
    bind.execute(text("ALTER TABLE sales DROP COLUMN IF EXISTS insurance_amount"))
    bind.execute(text("ALTER TABLE products DROP COLUMN IF EXISTS non_refundable"))
