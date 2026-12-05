import duckdb
import pytest

from ventelligence.config import Config
from ventelligence.monitoring import Metriques
from ventelligence.pipeline import executer


def _cfg(sources_dir, api_url, tmp_path):
    return Config.depuis_env({
        "API_URL": api_url,
        "MAGASINS_DIR": str(sources_dir / "magasins"),
        "SOCIAL_DB_URL": f"sqlite:///{sources_dir / 'social.db'}",
        "PRODUITS_CSV": str(sources_dir / "produits.csv"),
        "WAREHOUSE_PATH": str(tmp_path / "w.duckdb"),
    })


def test_run_complet_avec_dbt(sources_dir, api_url, tmp_path):
    cfg = _cfg(sources_dir, api_url, tmp_path)
    r1 = executer(cfg)
    r2 = executer(cfg)  # rejouer le pipeline ne duplique rien
    assert r1["chargees"] == r2["chargees"] > 0
    con = duckdb.connect(str(cfg.warehouse_path))
    assert con.execute("SELECT COUNT(*) FROM raw.ventes").fetchone()[0] == r1["chargees"]
    assert con.execute("SELECT COUNT(*) FROM marts.fct_ventes").fetchone()[0] == r1["chargees"]
    top = con.execute("SELECT rang_ca FROM marts.mart_top_produits ORDER BY rang_ca").fetchall()
    assert top[0][0] == 1
    canaux = {c for (c,) in con.execute("SELECT DISTINCT canal FROM marts.mart_tendances_mensuelles").fetchall()}
    assert canaux == {"web", "magasin", "social"}
    statuts = con.execute("SELECT statut FROM raw.runs").fetchall()
    assert statuts == [("succes",), ("succes",)]
    con.close()


def test_run_en_echec_est_journalise(sources_dir, tmp_path):
    cfg = _cfg(sources_dir, "http://127.0.0.1:9", tmp_path)  # API injoignable
    with pytest.raises(Exception):
        executer(cfg, avec_dbt=False)
    con = duckdb.connect(str(cfg.warehouse_path))
    statut, message = con.execute("SELECT statut, message FROM raw.runs").fetchone()
    assert statut == "echec" and "api/orders" in message
    con.close()


def test_metriques_chronometre_et_echecs():
    m = Metriques()
    with pytest.raises(ValueError):
        with m.chrono("extraction"):
            raise ValueError("boum")
    assert m.registry.get_sample_value("ventelligence_echecs_total", {"etape": "extraction"}) == 1
    assert m.registry.get_sample_value("ventelligence_duree_etape_secondes",
                                       {"etape": "extraction"}) >= 0


def test_pousser_sans_gateway_ne_casse_rien():
    m = Metriques()
    assert m.pousser(None) is False
    assert m.pousser("127.0.0.1:9") is False


def test_pousser_vers_un_pushgateway():
    import threading
    from http.server import BaseHTTPRequestHandler, HTTPServer

    recu = {}

    class Gateway(BaseHTTPRequestHandler):
        def do_PUT(self):  # noqa: N802
            recu["chemin"] = self.path
            recu["corps"] = self.rfile.read(int(self.headers["Content-Length"])).decode()
            self.send_response(200)
            self.end_headers()

        def log_message(self, *a):
            pass

    srv = HTTPServer(("127.0.0.1", 0), Gateway)
    threading.Thread(target=srv.handle_request, daemon=True).start()
    m = Metriques()
    m.lignes_chargees.set(42)
    assert m.pousser(f"127.0.0.1:{srv.server_address[1]}") is True
    srv.server_close()
    assert recu["chemin"] == "/metrics/job/ventelligence_etl"
    assert "ventelligence_lignes_chargees 42.0" in recu["corps"]
