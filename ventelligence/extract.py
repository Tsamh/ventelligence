"""Extraction des ventes depuis les trois canaux."""
from __future__ import annotations

import logging
import time
from pathlib import Path

import pandas as pd
import requests
from sqlalchemy import create_engine, text

log = logging.getLogger(__name__)


class ExtractionError(RuntimeError):
    """Erreur d'extraction d'une source."""


def _get_avec_retries(session: requests.Session, url: str, params: dict, max_retries: int,
                      backoff: float, timeout: float) -> dict:
    for tentative in range(1, max_retries + 1):
        try:
            r = session.get(url, params=params, timeout=timeout)
            if r.status_code >= 500 or r.status_code == 429:
                raise requests.HTTPError(f"HTTP {r.status_code}", response=r)
            r.raise_for_status()
            return r.json()
        except (requests.ConnectionError, requests.Timeout, requests.HTTPError, ValueError) as exc:
            reessayable = not (isinstance(exc, requests.HTTPError) and exc.response is not None
                               and 400 <= exc.response.status_code < 500
                               and exc.response.status_code != 429)
            if not reessayable or tentative == max_retries:
                raise ExtractionError(f"échec de {url} {params} : {exc}") from exc
            attente = backoff * 2 ** (tentative - 1)
            log.warning("tentative %s/%s échouée pour %s (%s), nouvel essai dans %.1fs",
                        tentative, max_retries, url, exc, attente)
            time.sleep(attente)
    raise AssertionError("inaccessible")


def extraire_api(base_url: str, per_page: int = 200, max_retries: int = 3, backoff: float = 0.5,
                 timeout: float = 10.0, session: requests.Session | None = None) -> pd.DataFrame:
    """Parcourt toutes les pages de l'API et renvoie une ligne par article commandé."""
    session = session or requests.Session()
    url = f"{base_url.rstrip('/')}/api/orders"
    lignes: list[dict] = []
    page, total = 1, 1
    while page <= total:
        corps = _get_avec_retries(session, url, {"page": page, "per_page": per_page},
                                  max_retries, backoff, timeout)
        total = int(corps.get("total_pages", 1))
        for commande in corps.get("data", []):
            for position, item in enumerate(commande.get("items") or [], start=1):
                lignes.append({
                    "order_id": commande.get("order_id"),
                    "ligne": position,
                    "created_at": commande.get("created_at"),
                    "status": commande.get("status"),
                    "customer_country": commande.get("customer_country"),
                    "sku": item.get("sku"),
                    "quantity": item.get("quantity"),
                    "unit_price": item.get("unit_price"),
                })
        page += 1
    log.info("API boutique : %s lignes extraites sur %s pages", len(lignes), total)
    return pd.DataFrame(lignes, columns=["order_id", "ligne", "created_at", "status", "customer_country",
                                         "sku", "quantity", "unit_price"])


def extraire_csv_magasins(dossier: Path) -> pd.DataFrame:
    """Lit tous les exports CSV des magasins (colonnes conservées en texte brut)."""
    fichiers = sorted(Path(dossier).glob("*.csv"))
    if not fichiers:
        raise ExtractionError(f"aucun fichier CSV dans {dossier}")
    morceaux = []
    for f in fichiers:
        df = pd.read_csv(f, sep=";", dtype=str, keep_default_na=False)
        df["magasin"] = f.stem
        morceaux.append(df)
    df = pd.concat(morceaux, ignore_index=True)
    log.info("magasins : %s lignes extraites de %s fichiers", len(df), len(fichiers))
    return df


def extraire_sql_social(url: str, requete: str = "SELECT * FROM ventes_sociales") -> pd.DataFrame:
    """Extrait les ventes des réseaux sociaux depuis la base relationnelle."""
    moteur = create_engine(url)
    try:
        with moteur.connect() as con:
            df = pd.read_sql(text(requete), con)
    except Exception as exc:  # noqa: BLE001 - toute erreur SQL devient une ExtractionError
        raise ExtractionError(f"échec de la lecture SQL : {exc}") from exc
    finally:
        moteur.dispose()
    log.info("réseaux sociaux : %s lignes extraites", len(df))
    return df


def extraire_produits(chemin: Path) -> pd.DataFrame:
    return pd.read_csv(chemin, dtype={"produit_id": str})
