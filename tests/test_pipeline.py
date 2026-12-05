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


def test_pousser_sans_gateway_ne_casse_rien():
    m = Metriques()
    assert m.pousser(None) is False
    assert m.pousser("127.0.0.1:9") is False
