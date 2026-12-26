"""Dépannage sur le serveur : donne un numéro de téléphone à un administrateur bloqué par la connexion par code SMS.

Usage, depuis deploy/local :
  docker compose exec backend python scripts/telephone_admin.py adresse@email 620000000
"""
import os
import sys
import uuid

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))


def main():
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    from scripts.env_conteneur import preparer
    preparer()
    from database.directory import get_directory_entry
    from database.repositories import UserRepository
    from database.tenant_context import DEFAULT_TENANT
    from services import local_settings
    from services.sms_orange import normalize_phone

    email = sys.argv[1].strip().lower()
    try:
        phone = normalize_phone(sys.argv[2])
    except ValueError as e:
        raise SystemExit(f"Numéro refusé : {e}")
    entry = get_directory_entry(email)
    if entry and entry.get("is_super_admin"):
        local_settings.set_value("SUPER_ADMIN_PHONE", phone)
        print(f"Numéro du super administrateur enregistré ({phone[-2:]} à la fin)")
        return
    repo = UserRepository((entry or {}).get("tenant_slug") or DEFAULT_TENANT)
    user = repo.get_by_email(email)
    if not user:
        raise SystemExit("Aucun compte avec cette adresse")
    repo.update(uuid.UUID(user["id"]), {"phone": phone})
    print(f"Numéro enregistré pour {email} ({phone[-2:]} à la fin)")


if __name__ == "__main__":
    main()
