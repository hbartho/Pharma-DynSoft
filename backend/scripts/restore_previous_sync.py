"""Cloud DynSoft : remet les données d'un commerce telles qu'elles étaient avant sa dernière synchro complète.
La version actuelle est échangée avec la précédente : relancer la commande annule l'opération.
Usage : python scripts/restore_previous_sync.py <slug> --yes
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from dotenv import load_dotenv
load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if len(args) != 1 or "--yes" not in sys.argv:
        print(__doc__)
        sys.exit(1)
    from database.tenant_context import tenant_schema_name
    from services.cloud_sync import cloud_restore_previous
    try:
        counts = cloud_restore_previous(args[0], tenant_schema_name(args[0]))
    except RuntimeError as e:
        print(f"ECHEC : {e}")
        sys.exit(1)
    print("Version précédente remise en place : " + ", ".join(f"{t} {n}" for t, n in counts.items()))


if __name__ == "__main__":
    main()
