"""Crée ou renouvelle le certificat HTTPS du serveur local (appelé au démarrage du conteneur backend)."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from services import local_https  # noqa: E402

if __name__ == "__main__":
    try:
        r = local_https.ensure()
    except Exception as e:     # jamais bloquant : le serveur démarre en HTTP
        print(f"HTTPS local : certificat non créé ({e.__class__.__name__}: {e})")
        raise SystemExit(0)
    print({
        "absent": "HTTPS local : pas encore activé (lancez activer-https.bat / ./activer-https.sh)",
        "ok": "HTTPS local : certificat valide",
        "renewed": "HTTPS local : certificat renouvelé, rien à refaire sur les postes",
        "new_ca": "HTTPS local : nouveau certificat à installer sur les postes (dossier deploy/local/certificat)",
    }[r["state"]] + (f" - {', '.join(r['names'] + r['ips'])}" if r["names"] else ""))
