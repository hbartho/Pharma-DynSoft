"""Répond à la place de l'application quand la base n'a pas pu être mise à jour (voir docker-entrypoint.sh).

Toutes les adresses rendent 503 avec un message clair : l'écran l'affiche et les caisses gardent leurs ventes hors ligne.
Ni synchronisation cloud ni écriture en base tant que le serveur n'a pas redémarré avec une mise à jour réussie.
"""
import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

MESSAGE = ("La mise à jour de la base de données a échoué : le serveur est arrêté pour protéger les données, qui n'ont pas été modifiées. "
           "Contactez DynSoft avec le journal du serveur.")
BODY = json.dumps({"detail": MESSAGE, "maintenance": True}, ensure_ascii=False).encode()


class Handler(BaseHTTPRequestHandler):
    def reply(self):
        self.rfile.read(int(self.headers.get("Content-Length") or 0))
        self.send_response(503)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(BODY)))
        self.send_header("Retry-After", "60")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(BODY)

    do_GET = do_HEAD = do_POST = do_PUT = do_PATCH = do_DELETE = do_OPTIONS = reply

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8001
    print("=" * 80, MESSAGE, "Détail : ligne « MISE À JOUR DE LA BASE EN ÉCHEC » ci-dessus.", "=" * 80, sep="\n", flush=True)
    ThreadingHTTPServer(("0.0.0.0", port), Handler).serve_forever()
