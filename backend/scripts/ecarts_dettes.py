"""Liste les dettes dont l'historique des paiements ne correspond pas au montant réellement réglé. Ne modifie rien.

Avant la correction, un paiement ajouté à une dette qui en avait déjà un diminuait bien le reste à payer,
mais n'apparaissait pas dans l'historique. Ce script retrouve le montant manquant de chaque dette concernée.

Utilisation (dans le conteneur backend) : python scripts/ecarts_dettes.py [schema]
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from dotenv import load_dotenv
load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))

QUERY = """
SELECT c.name, s.sale_number, d.created_at::date AS opened, d.original_amount, d.remaining_amount,
       (SELECT COALESCE(SUM((p->>'amount')::numeric), 0) FROM jsonb_array_elements(
            CASE WHEN jsonb_typeof(d.payments::jsonb) = 'array' THEN d.payments::jsonb ELSE '[]'::jsonb END) p) AS recorded
FROM "{schema}".debts d
LEFT JOIN "{schema}".customers c ON c.id = d.customer_id
LEFT JOIN "{schema}".sales s ON s.id = d.sale_id
ORDER BY d.created_at
"""


def find_gaps(conn, schema):
    """Dettes du commerce avec un écart : (client, vente, date, réglé, dans l'historique, écart)."""
    from sqlalchemy import text
    gaps = []
    for row in conn.execute(text(QUERY.format(schema=schema))):
        settled = float(row.original_amount or 0) - float(row.remaining_amount or 0)
        gap = round(settled - float(row.recorded), 2)
        if abs(gap) >= 1:
            gaps.append((row.name or "?", row.sale_number or "-", row.opened, settled, float(row.recorded), gap))
    return gaps


def main():
    from sqlalchemy import text
    from database.config import db_manager
    with db_manager.schema_engine("public").connect() as conn:
        conn.execute(text("SET TRANSACTION READ ONLY"))
        schemas = [name for (name,) in conn.execute(text(
            "SELECT table_schema FROM information_schema.tables WHERE table_name = 'debts' "
            "AND table_schema LIKE 't\\_%' AND table_schema NOT LIKE '%\\_\\_%' ORDER BY 1"))]
        if len(sys.argv) > 1:
            schemas = [s for s in schemas if s == sys.argv[1]]
        if not schemas:
            raise SystemExit("Aucun commerce trouvé")
        for schema in schemas:
            gaps = find_gaps(conn, schema)
            print(f"\n{schema} : {len(gaps)} dette(s) avec un écart, total {sum(g[5] for g in gaps):,.0f}")
            for name, sale, opened, settled, recorded, gap in gaps:
                print(f"  {opened} | {name} | vente {sale} | réglé {settled:,.0f} | dans l'historique {recorded:,.0f} | manque {gap:,.0f}")


if __name__ == "__main__":
    main()
