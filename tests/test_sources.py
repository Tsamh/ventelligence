import csv
import json
import sqlite3

import requests

from sources.generate import generer


def test_generation_deterministe(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    generer(a, seed=1, n=60, jours=30)
    generer(b, seed=1, n=60, jours=30)
    assert (a / "boutique_en_ligne.json").read_text() == (b / "boutique_en_ligne.json").read_text()


def test_sources_contiennent_des_defauts(sources_dir):
    commandes = json.loads((sources_dir / "boutique_en_ligne.json").read_text(encoding="utf-8"))
    ids = [c["order_id"] for c in commandes]
    assert len(ids) > len(set(ids)), "des doublons sont attendus"
    with (sources_dir / "magasins" / "dakar_plateau.csv").open(encoding="utf-8") as f:
        lignes = list(csv.DictReader(f, delimiter=";"))
    assert any("," in l["prix_unitaire"] for l in lignes)
    con = sqlite3.connect(sources_dir / "social.db")
    assert con.execute("SELECT COUNT(*) FROM ventes_sociales").fetchone()[0] == 100
    con.close()


def test_api_pagination(api_url):
    r = requests.get(f"{api_url}/api/orders", params={"page": 1, "per_page": 50}, timeout=5)
    corps = r.json()
    assert r.status_code == 200 and len(corps["data"]) == 50
    assert corps["total_pages"] == 7  # 306 commandes (300 + 6 doublons)
    assert requests.get(f"{api_url}/health", timeout=5).json() == {"status": "ok"}
    assert requests.get(f"{api_url}/api/orders?page=0", timeout=5).status_code == 400
