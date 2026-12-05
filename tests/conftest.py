import threading
from pathlib import Path

import pytest

from sources.api_boutique import creer_serveur
from sources.generate import generer


@pytest.fixture(scope="session")
def sources_dir(tmp_path_factory) -> Path:
    dossier = tmp_path_factory.mktemp("sources")
    generer(dossier, seed=7, n=300, jours=120)
    return dossier


@pytest.fixture(scope="session")
def api_url(sources_dir):
    serveur = creer_serveur(sources_dir / "boutique_en_ligne.json", hote="127.0.0.1", port=0)
    t = threading.Thread(target=serveur.serve_forever, daemon=True)
    t.start()
    yield f"http://127.0.0.1:{serveur.server_address[1]}"
    serveur.shutdown()
