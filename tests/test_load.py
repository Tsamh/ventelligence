import pandas as pd
import pytest

from ventelligence.load import charger, connecter, debut_run, fin_run

PRODUITS = pd.DataFrame([{"produit_id": "P001", "nom": "A", "categorie": "X", "prix_catalogue": 10}])


def _ventes(montant=20.0, ids=("V1", "V2")):
    return pd.DataFrame([{
        "vente_id": i, "commande_id": i, "canal": "web", "point_de_vente": "boutique_sn",
        "date_vente": pd.Timestamp("2026-05-01 10:00"), "produit_id": "P001", "quantite": 2,
        "prix_unitaire": 10.0, "montant": montant} for i in ids])


REJETS = pd.DataFrame([{"vente_id": "V9", "canal": "web", "motif": "doublon"}])


def test_chargement_idempotent(tmp_path):
    con = connecter(tmp_path / "w.duckdb")
    assert charger(con, _ventes(), REJETS, PRODUITS, "run1") == 2
    charger(con, _ventes(montant=30.0), REJETS, PRODUITS, "run2")
    lignes = con.execute("SELECT vente_id, montant, run_id FROM raw.ventes ORDER BY 1").fetchall()
    assert lignes == [("V1", 30.0, "run2"), ("V2", 30.0, "run2")]
    assert con.execute("SELECT COUNT(*) FROM raw.produits").fetchone()[0] == 1
    assert con.execute("SELECT COUNT(*) FROM raw.rejets").fetchone()[0] == 2


def test_chargement_annule_en_cas_d_erreur(tmp_path):
    con = connecter(tmp_path / "w.duckdb")
    charger(con, _ventes(ids=("V1",)), REJETS.iloc[0:0], PRODUITS, "run1")
    mauvais = _ventes(ids=("V2",)).assign(date_vente=None)  # viole NOT NULL
    with pytest.raises(Exception):
        charger(con, mauvais, REJETS, PRODUITS, "run2")
    assert con.execute("SELECT COUNT(*) FROM raw.ventes").fetchone()[0] == 1
    assert con.execute("SELECT COUNT(*) FROM raw.rejets").fetchone()[0] == 0


def test_suivi_des_runs(tmp_path):
    con = connecter(tmp_path / "w.duckdb")
    debut_run(con, "r1")
    fin_run(con, "r1", "succes", 10, 8, 2)
    assert con.execute("SELECT statut, lignes_chargees, fin IS NOT NULL FROM raw.runs").fetchone() \
        == ("succes", 8, True)
