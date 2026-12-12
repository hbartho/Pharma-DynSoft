"""Support des boutiques : champs nullable + quantités décimales + sold_by_weight

Revision ID: 0009_shop_support
Revises: 0008_insurance_credit_refund
"""
from alembic import op
from sqlalchemy import text

revision = "0009_shop_support"
down_revision = "0008_insurance_credit_refund"
branch_labels = None
depends_on = None


def upgrade():
    conn = op.get_bind()
    
    # 1. Product : rendre min_stock nullable (boutiques n'ont pas forcément de seuil)
    conn.execute(text("""
        ALTER TABLE products 
        ALTER COLUMN min_stock DROP NOT NULL,
        ALTER COLUMN min_stock SET DEFAULT NULL
    """))
    
    # 2. Product : ajouter sold_by_weight pour vente au poids
    conn.execute(text("""
        ALTER TABLE products 
        ADD COLUMN IF NOT EXISTS sold_by_weight BOOLEAN DEFAULT FALSE
    """))
    
    # 3. Product : stock passe de Integer à Float pour les quantités décimales
    conn.execute(text("""
        ALTER TABLE products 
        ALTER COLUMN stock TYPE DOUBLE PRECISION USING stock::double precision
    """))
    
    # 4. SaleItem : quantity passe de Integer à Float
    conn.execute(text("""
        ALTER TABLE sale_items 
        ALTER COLUMN quantity TYPE DOUBLE PRECISION USING quantity::double precision
    """))
    
    # 5. SupplyItem : quantity passe de Integer à Float
    conn.execute(text("""
        ALTER TABLE supply_items 
        ALTER COLUMN quantity TYPE DOUBLE PRECISION USING quantity::double precision
    """))
    
    # 6. StockMovement : quantity passe de Integer à Float
    conn.execute(text("""
        ALTER TABLE stock_movements 
        ALTER COLUMN quantity TYPE DOUBLE PRECISION USING quantity::double precision
    """))
    
    # 7. StockMovement : stock_after passe de Integer à Float
    conn.execute(text("""
        ALTER TABLE stock_movements 
        ALTER COLUMN stock_after TYPE DOUBLE PRECISION USING stock_after::double precision
    """))
    
    # 8. InventoryItem : quantités décimales pour l'inventaire
    conn.execute(text("""
        ALTER TABLE inventory_items 
        ALTER COLUMN theoretical_quantity TYPE DOUBLE PRECISION USING theoretical_quantity::double precision
    """))
    conn.execute(text("""
        ALTER TABLE inventory_items 
        ALTER COLUMN original_theoretical_quantity TYPE DOUBLE PRECISION USING original_theoretical_quantity::double precision
    """))
    conn.execute(text("""
        ALTER TABLE inventory_items 
        ALTER COLUMN actual_quantity TYPE DOUBLE PRECISION USING actual_quantity::double precision
    """))
    conn.execute(text("""
        ALTER TABLE inventory_items 
        ALTER COLUMN discrepancy TYPE DOUBLE PRECISION USING discrepancy::double precision
    """))
    
    # 9. Category : ajouter department pour les rayons
    conn.execute(text("""
        ALTER TABLE categories 
        ADD COLUMN IF NOT EXISTS department VARCHAR(100)
    """))


def downgrade():
    conn = op.get_bind()
    
    # Inverse des opérations (attention: conversion Float→Int peut perdre des données)
    conn.execute(text("ALTER TABLE products DROP COLUMN IF EXISTS sold_by_weight"))
    conn.execute(text("ALTER TABLE categories DROP COLUMN IF EXISTS department"))
    
    # Retour aux Integer (troncature des décimales)
    conn.execute(text("ALTER TABLE products ALTER COLUMN stock TYPE INTEGER USING stock::integer"))
    conn.execute(text("ALTER TABLE sale_items ALTER COLUMN quantity TYPE INTEGER USING quantity::integer"))
    conn.execute(text("ALTER TABLE supply_items ALTER COLUMN quantity TYPE INTEGER USING quantity::integer"))
    conn.execute(text("ALTER TABLE stock_movements ALTER COLUMN quantity TYPE INTEGER USING quantity::integer"))
    conn.execute(text("ALTER TABLE stock_movements ALTER COLUMN stock_after TYPE INTEGER USING stock_after::integer"))
    conn.execute(text("ALTER TABLE inventory_items ALTER COLUMN theoretical_quantity TYPE INTEGER USING theoretical_quantity::integer"))
    conn.execute(text("ALTER TABLE inventory_items ALTER COLUMN original_theoretical_quantity TYPE INTEGER USING original_theoretical_quantity::integer"))
    conn.execute(text("ALTER TABLE inventory_items ALTER COLUMN actual_quantity TYPE INTEGER USING actual_quantity::integer"))
    conn.execute(text("ALTER TABLE inventory_items ALTER COLUMN discrepancy TYPE INTEGER USING discrepancy::integer"))
    
    conn.execute(text("ALTER TABLE products ALTER COLUMN min_stock SET NOT NULL, ALTER COLUMN min_stock SET DEFAULT 10"))
