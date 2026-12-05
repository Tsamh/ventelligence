"""API REST minimale qui simule la plateforme e-commerce (boutique en ligne).

GET /health                       -> {"status": "ok"}
GET /api/orders?page=1&per_page=100 -> {"data": [...], "page": 1, "per_page": 100, "total_pages": N}
"""
from __future__ import annotations

import json
import math
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse


def creer_serveur(fichier: Path, hote: str = "0.0.0.0", port: int = 8000) -> ThreadingHTTPServer:
    commandes = json.loads(Path(fichier).read_text(encoding="utf-8"))

    class Handler(BaseHTTPRequestHandler):
        def _json(self, code: int, corps: dict) -> None:
            donnees = json.dumps(corps, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(donnees)))
            self.end_headers()
            self.wfile.write(donnees)

        def do_GET(self):  # noqa: N802
            url = urlparse(self.path)
            if url.path == "/health":
                return self._json(200, {"status": "ok"})
            if url.path != "/api/orders":
                return self._json(404, {"error": "not found"})
            qs = parse_qs(url.query)
            try:
                page = int(qs.get("page", ["1"])[0])
                per_page = min(int(qs.get("per_page", ["100"])[0]), 500)
            except ValueError:
                return self._json(400, {"error": "paramètres invalides"})
            if page < 1 or per_page < 1:
                return self._json(400, {"error": "paramètres invalides"})
            total_pages = max(1, math.ceil(len(commandes) / per_page))
            debut = (page - 1) * per_page
            return self._json(200, {
                "data": commandes[debut:debut + per_page],
                "page": page,
                "per_page": per_page,
                "total_pages": total_pages,
            })

        def log_message(self, fmt, *args):  # logs HTTP silencieux
            pass

    return ThreadingHTTPServer((hote, port), Handler)


if __name__ == "__main__":
    fichier = Path(os.getenv("ORDERS_FILE", "data/sources/boutique_en_ligne.json"))
    port = int(os.getenv("PORT", "8000"))
    print(f"API boutique en ligne sur le port {port}")
    creer_serveur(fichier, port=port).serve_forever()
