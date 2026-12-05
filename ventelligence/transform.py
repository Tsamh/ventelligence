"""Harmonisation et nettoyage des ventes des trois canaux.

Toutes les sources sont ramenées au même schéma (COLONNES). Les lignes
inexploitables ne sont pas perdues : elles sont renvoyées dans un DataFrame de
rejets avec leur motif, pour le suivi de la qualité.
"""
from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

COLONNES = ["vente_id", "commande_id", "canal", "point_de_vente", "date_vente",
            "produit_id", "quantite", "prix_unitaire", "montant"]
COLONNES_REJETS = ["vente_id", "canal", "motif"]


@dataclass
class ResultatTransformation:
    ventes: pd.DataFrame
    rejets: pd.DataFrame


def _nombre(serie: pd.Series) -> pd.Series:
    """Convertit en nombre en acceptant la virgule décimale et les espaces."""
    texte = serie.astype("string").str.strip().str.replace(" ", "", regex=False)
    texte = texte.str.replace(" ", "", regex=False).str.replace(",", ".", regex=False)
    return pd.to_numeric(texte, errors="coerce")


def _code_produit(serie: pd.Series) -> pd.Series:
    return serie.astype("string").str.strip().str.upper()


def normaliser_web(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    if df.empty:
        return pd.DataFrame(columns=COLONNES), pd.DataFrame(columns=COLONNES_REJETS)
    out = pd.DataFrame({
        "vente_id": df["order_id"].astype(str) + "-" + df["ligne"].astype(str),
        "commande_id": df["order_id"].astype(str),
        "canal": "web",
        "point_de_vente": "boutique_" + df["customer_country"].fillna("NA").str.lower(),
        "date_vente": pd.to_datetime(df["created_at"], errors="coerce", utc=True)
                        .dt.tz_convert("UTC").dt.tz_localize(None),
        "produit_id": _code_produit(df["sku"]),
        "quantite": _nombre(df["quantity"]),
        "prix_unitaire": _nombre(df["unit_price"]),
    })
    annulees = df["status"].astype("string").str.lower().eq("cancelled").fillna(False)
    rejets = pd.DataFrame({"vente_id": out.loc[annulees, "vente_id"], "canal": "web",
                           "motif": "commande annulée"})
    return out.loc[~annulees], rejets


def normaliser_magasins(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        return pd.DataFrame(columns=COLONNES)
    return pd.DataFrame({
        "vente_id": df["ticket"].astype("string").str.strip(),
        "commande_id": df["ticket"].astype("string").str.strip(),
        "canal": "magasin",
        "point_de_vente": df["magasin"],
        "date_vente": pd.to_datetime(df["date"], format="%d/%m/%Y %H:%M", errors="coerce"),
        "produit_id": _code_produit(df["code_produit"]),
        "quantite": _nombre(df["qte"]),
        "prix_unitaire": _nombre(df["prix_unitaire"]),
    })


def normaliser_social(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        return pd.DataFrame(columns=COLONNES)
    quantite = _nombre(df["quantite"])
    montant = _nombre(df["montant_total"])
    prix = (montant / quantite.where(quantite > 0)).round(2)
    return pd.DataFrame({
        "vente_id": "SOC-" + df["id"].astype(str),
        "commande_id": "SOC-" + df["id"].astype(str),
        "canal": "social",
        "point_de_vente": df["plateforme"].astype("string").str.strip().str.lower(),
        "date_vente": pd.to_datetime(df["horodatage"], unit="s", errors="coerce"),
        "produit_id": _code_produit(df["produit"]),
        "quantite": quantite,
        "prix_unitaire": prix,
        "montant": montant,
    })


def nettoyer(ventes: pd.DataFrame, produits_connus: set[str]) -> ResultatTransformation:
    """Applique les règles de qualité communes et sépare ventes valides et rejets."""
    df = ventes.copy()
    for col in COLONNES:
        if col not in df.columns:
            df[col] = pd.NA
    df = df[COLONNES]

    motifs = pd.Series(pd.NA, index=df.index, dtype="string")

    def marquer(masque: pd.Series, motif: str) -> None:
        masque = masque.fillna(True).astype(bool) & motifs.isna()
        motifs[masque] = motif

    marquer(df["vente_id"].isna(), "identifiant manquant")
    marquer(df["date_vente"].isna(), "date invalide")
    marquer(df["quantite"].isna(), "quantité manquante")
    marquer(df["quantite"] <= 0, "quantité nulle ou négative")
    marquer(df["prix_unitaire"].isna() | (df["prix_unitaire"] <= 0), "prix invalide")
    marquer(~df["produit_id"].isin(produits_connus), "produit inconnu")

    rejets = pd.DataFrame({"vente_id": df["vente_id"], "canal": df["canal"], "motif": motifs})
    rejets = rejets[motifs.notna()]
    valides = df[motifs.isna()].copy()

    # Doublons : même ligne de vente reçue plusieurs fois
    doublons = valides.duplicated(subset=["vente_id"], keep="first")
    rejets = pd.concat([rejets, pd.DataFrame({"vente_id": valides.loc[doublons, "vente_id"],
                                              "canal": valides.loc[doublons, "canal"],
                                              "motif": "doublon"})], ignore_index=True)
    valides = valides[~doublons]

    valides["quantite"] = valides["quantite"].astype(int)
    valides["prix_unitaire"] = valides["prix_unitaire"].astype(float).round(2)
    valides["montant"] = valides["montant"].astype("Float64").fillna(
        (valides["quantite"] * valides["prix_unitaire"]).astype("Float64")).astype(float).round(2)
    valides["date_vente"] = pd.to_datetime(valides["date_vente"])
    return ResultatTransformation(valides.reset_index(drop=True), rejets.reset_index(drop=True))


def transformer(web: pd.DataFrame, magasins: pd.DataFrame, social: pd.DataFrame,
                produits: pd.DataFrame) -> ResultatTransformation:
    web_ok, rejets_web = normaliser_web(web)
    morceaux = [m for m in (web_ok, normaliser_magasins(magasins), normaliser_social(social))
                if not m.empty]
    toutes = pd.concat(morceaux, ignore_index=True) if morceaux else pd.DataFrame(columns=COLONNES)
    res = nettoyer(toutes, set(produits["produit_id"].astype(str)))
    res.rejets = pd.concat([rejets_web, res.rejets], ignore_index=True)[COLONNES_REJETS]
    return res
