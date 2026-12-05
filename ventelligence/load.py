"""Chargement des données nettoyées dans l'entrepôt (schéma raw).

L'entrepôt local est un fichier DuckDB ; les modèles dbt construisent ensuite
les tables analytiques à partir de ce schéma. Le chargement est idempotent :
une vente déjà présente est remplacée par sa nouvelle version.
"""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import duckdb
import pandas as pd

DDL = """
CREATE SCHEMA IF NOT EXISTS raw;
CREATE TABLE IF NOT EXISTS raw.ventes (
    vente_id VARCHAR PRIMARY KEY,
    commande_id VARCHAR NOT NULL,
    canal VARCHAR NOT NULL,
    point_de_vente VARCHAR,
    date_vente TIMESTAMP NOT NULL,
    produit_id VARCHAR NOT NULL,
    quantite INTEGER NOT NULL,
    prix_unitaire DOUBLE NOT NULL,
    montant DOUBLE NOT NULL,
    run_id VARCHAR NOT NULL,
    charge_le TIMESTAMP NOT NULL
);
CREATE TABLE IF NOT EXISTS raw.produits (
    produit_id VARCHAR PRIMARY KEY,
    nom VARCHAR,
    categorie VARCHAR,
    prix_catalogue DOUBLE
);
CREATE TABLE IF NOT EXISTS raw.rejets (
    vente_id VARCHAR,
    canal VARCHAR,
    motif VARCHAR,
    run_id VARCHAR NOT NULL,
    rejete_le TIMESTAMP NOT NULL
);
CREATE TABLE IF NOT EXISTS raw.runs (
    run_id VARCHAR PRIMARY KEY,
    debut TIMESTAMP NOT NULL,
    fin TIMESTAMP,
    statut VARCHAR NOT NULL,
    lignes_extraites INTEGER,
    lignes_chargees INTEGER,
    lignes_rejetees INTEGER,
    message VARCHAR
);
"""


def connecter(chemin: Path) -> duckdb.DuckDBPyConnection:
    chemin = Path(chemin)
    chemin.parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(chemin))
    con.execute(DDL)
    return con


def _maintenant() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def charger(con: duckdb.DuckDBPyConnection, ventes: pd.DataFrame, rejets: pd.DataFrame,
            produits: pd.DataFrame, run_id: str) -> int:
    """Charge un lot dans une transaction ; renvoie le nombre de ventes chargées."""
    maintenant = _maintenant()
    v = ventes.copy()
    v["run_id"], v["charge_le"] = run_id, maintenant
    r = rejets.copy()
    r["run_id"], r["rejete_le"] = run_id, maintenant
    p = produits[["produit_id", "nom", "categorie", "prix_catalogue"]].copy()
    con.execute("BEGIN TRANSACTION")
    try:
        con.register("lot_produits", p)
        con.execute("INSERT OR REPLACE INTO raw.produits SELECT * FROM lot_produits")
        if not v.empty:
            con.register("lot_ventes", v)
            con.execute("DELETE FROM raw.ventes WHERE vente_id IN (SELECT vente_id FROM lot_ventes)")
            con.execute("""
                INSERT INTO raw.ventes
                SELECT vente_id, commande_id, canal, point_de_vente, date_vente, produit_id,
                       quantite, prix_unitaire, montant, run_id, charge_le
                FROM lot_ventes""")
        if not r.empty:
            con.register("lot_rejets", r)
            con.execute("INSERT INTO raw.rejets SELECT vente_id, canal, motif, run_id, rejete_le "
                        "FROM lot_rejets")
        con.execute("COMMIT")
    except Exception:
        con.execute("ROLLBACK")
        raise
    finally:
        for nom in ("lot_produits", "lot_ventes", "lot_rejets"):
            try:
                con.unregister(nom)
            except Exception:  # noqa: BLE001
                pass
    return len(v)


def debut_run(con: duckdb.DuckDBPyConnection, run_id: str) -> None:
    con.execute("INSERT INTO raw.runs (run_id, debut, statut) VALUES (?, ?, 'en_cours')",
                [run_id, _maintenant()])


def fin_run(con: duckdb.DuckDBPyConnection, run_id: str, statut: str, extraites: int = 0,
            chargees: int = 0, rejetees: int = 0, message: str | None = None) -> None:
    con.execute(
        "UPDATE raw.runs SET fin = ?, statut = ?, lignes_extraites = ?, lignes_chargees = ?, "
        "lignes_rejetees = ?, message = ? WHERE run_id = ?",
        [_maintenant(), statut, extraites, chargees, rejetees, message, run_id])
