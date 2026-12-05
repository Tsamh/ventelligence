import pandas as pd

from ventelligence.extract import (extraire_api, extraire_csv_magasins, extraire_produits,
                                   extraire_sql_social)
from ventelligence.transform import (COLONNES, nettoyer, normaliser_magasins, normaliser_social,
                                     normaliser_web, transformer)

PRODUITS = {"P001", "P002"}


def test_normaliser_web_exclut_les_annulations():
    df = pd.DataFrame([
        {"order_id": "W1", "ligne": 1, "created_at": "2026-03-01T10:00:00+00:00", "status": "paid",
         "customer_country": "SN", "sku": "p001", "quantity": 2, "unit_price": 2500},
        {"order_id": "W2", "ligne": 1, "created_at": "2026-03-01T11:00:00+00:00",
         "status": "cancelled", "customer_country": "SN", "sku": "P002", "quantity": 1,
         "unit_price": 1500},
    ])
    ok, rejets = normaliser_web(df)
    assert list(ok["vente_id"]) == ["W1-1"]
    assert ok.iloc[0]["produit_id"] == "P001"
    assert ok.iloc[0]["point_de_vente"] == "boutique_sn"
    assert list(rejets["motif"]) == ["commande annulée"]


def test_normaliser_magasins_formats_francais():
    df = pd.DataFrame([{"ticket": "DAK-1", "date": "25/12/2026 18:30", "code_produit": " p002 ",
                        "qte": "3", "prix_unitaire": "1500,50", "magasin": "dakar_plateau"}])
    out = normaliser_magasins(df)
    assert out.iloc[0]["date_vente"] == pd.Timestamp("2026-12-25 18:30")
    assert out.iloc[0]["prix_unitaire"] == 1500.5
    assert out.iloc[0]["produit_id"] == "P002"


def test_normaliser_social_calcule_le_prix_unitaire():
    df = pd.DataFrame([{"id": 9, "plateforme": "Instagram", "horodatage": 1767225600,
                        "produit": "p001", "quantite": 2, "montant_total": 4500.0}])
    out = normaliser_social(df)
    assert out.iloc[0]["prix_unitaire"] == 2250.0
    assert out.iloc[0]["montant"] == 4500.0
    assert out.iloc[0]["date_vente"] == pd.Timestamp("2026-01-01")


def _ligne(**kw):
    base = {"vente_id": "V1", "commande_id": "C1", "canal": "magasin", "point_de_vente": "x",
            "date_vente": pd.Timestamp("2026-02-01"), "produit_id": "P001", "quantite": 2,
            "prix_unitaire": 100.0}
    base.update(kw)
    return base


def test_nettoyer_regles_de_qualite():
    df = pd.DataFrame([
        _ligne(),
        _ligne(),  # doublon
        _ligne(vente_id="V2", quantite=None),
        _ligne(vente_id="V3", quantite=0),
        _ligne(vente_id="V4", produit_id="P999"),
        _ligne(vente_id="V5", prix_unitaire=None),
        _ligne(vente_id="V6", date_vente=pd.NaT),
    ])
    res = nettoyer(df, PRODUITS)
    assert list(res.ventes["vente_id"]) == ["V1"]
    assert res.ventes.iloc[0]["montant"] == 200.0
    assert list(res.ventes.columns) == COLONNES
    assert dict(zip(res.rejets["vente_id"], res.rejets["motif"])) == {
        "V2": "quantité manquante", "V3": "quantité nulle ou négative",
        "V4": "produit inconnu", "V5": "prix invalide", "V6": "date invalide", "V1": "doublon"}


def test_transformer_sur_les_sources_generees(api_url, sources_dir):
    res = transformer(extraire_api(api_url), extraire_csv_magasins(sources_dir / "magasins"),
                      extraire_sql_social(f"sqlite:///{sources_dir / 'social.db'}"),
                      extraire_produits(sources_dir / "produits.csv"))
    v = res.ventes
    assert v["vente_id"].is_unique
    assert set(v["canal"]) == {"web", "magasin", "social"}
    assert (v["quantite"] > 0).all() and (v["montant"] > 0).all()
    assert v["date_vente"].notna().all()
    assert {"doublon", "commande annulée"} <= set(res.rejets["motif"])


def test_transformer_sources_vides():
    vide = pd.DataFrame()
    res = transformer(vide, vide, vide, pd.DataFrame({"produit_id": ["P001"]}))
    assert res.ventes.empty and res.rejets.empty
