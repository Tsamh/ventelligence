import duckdb
import pytest
from prefect.testing.utilities import prefect_test_harness

from ventelligence.flows import etl_ventes


@pytest.fixture(scope="module", autouse=True)
def harness():
    with prefect_test_harness(server_startup_timeout=120):
        yield


def test_flow_prefect_charge_les_ventes(sources_dir, api_url, tmp_path, monkeypatch):
    entrepot = tmp_path / "w.duckdb"
    for cle, val in {"API_URL": api_url, "MAGASINS_DIR": str(sources_dir / "magasins"),
                     "SOCIAL_DB_URL": f"sqlite:///{sources_dir / 'social.db'}",
                     "PRODUITS_CSV": str(sources_dir / "produits.csv"),
                     "WAREHOUSE_PATH": str(entrepot)}.items():
        monkeypatch.setenv(cle, val)
    resume = etl_ventes(avec_dbt=False)
    assert resume["chargees"] > 0
    con = duckdb.connect(str(entrepot))
    assert con.execute("SELECT COUNT(*) FROM raw.ventes").fetchone()[0] == resume["chargees"]
    assert con.execute("SELECT statut FROM raw.runs").fetchone()[0] == "succes"
    con.close()
