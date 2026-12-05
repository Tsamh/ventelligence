from unittest.mock import MagicMock

import pytest
import requests

from ventelligence.extract import (ExtractionError, extraire_api, extraire_csv_magasins,
                                   extraire_produits, extraire_sql_social)


def test_extraire_api_toutes_les_pages(api_url, sources_dir):
    import json
    commandes = json.loads((sources_dir / "boutique_en_ligne.json").read_text(encoding="utf-8"))
    attendu = sum(len(c["items"]) for c in commandes)
    df = extraire_api(api_url, per_page=40)
    assert len(df) == attendu
    assert set(df.columns) >= {"order_id", "sku", "quantity", "unit_price", "status"}


def _reponse(code, corps=None):
    r = MagicMock(status_code=code)
    r.json.return_value = corps or {}
    if code >= 400:
        r.raise_for_status.side_effect = requests.HTTPError(f"HTTP {code}", response=r)
    return r


def test_extraire_api_reessaie_sur_erreur_serveur():
    session = MagicMock()
    session.get.side_effect = [
        _reponse(503),
        requests.ConnectionError("coupure"),
        _reponse(200, {"data": [{"order_id": "W1", "items": [{"sku": "P001", "quantity": 1,
                                                               "unit_price": 10}]}],
                       "total_pages": 1}),
    ]
    df = extraire_api("http://x", session=session, backoff=0)
    assert len(df) == 1 and session.get.call_count == 3


def test_extraire_api_abandonne_apres_max_retries():
    session = MagicMock()
    session.get.return_value = _reponse(500)
    with pytest.raises(ExtractionError):
        extraire_api("http://x", session=session, backoff=0, max_retries=2)
    assert session.get.call_count == 2


def test_extraire_api_ne_reessaie_pas_une_erreur_client():
    session = MagicMock()
    session.get.return_value = _reponse(404)
    with pytest.raises(ExtractionError):
        extraire_api("http://x", session=session, backoff=0)
    assert session.get.call_count == 1


def test_extraire_csv_magasins(sources_dir):
    df = extraire_csv_magasins(sources_dir / "magasins")
    assert set(df["magasin"]) == {"dakar_plateau", "thies_centre", "saint_louis"}
    assert df["qte"].dtype == object


def test_extraire_csv_dossier_vide(tmp_path):
    with pytest.raises(ExtractionError):
        extraire_csv_magasins(tmp_path)


def test_extraire_sql_social(sources_dir):
    df = extraire_sql_social(f"sqlite:///{sources_dir / 'social.db'}")
    assert len(df) == 100 and "montant_total" in df.columns


def test_extraire_sql_erreur(tmp_path):
    with pytest.raises(ExtractionError):
        extraire_sql_social(f"sqlite:///{tmp_path / 'vide.db'}")


def test_extraire_produits(sources_dir):
    assert len(extraire_produits(sources_dir / "produits.csv")) == 12
