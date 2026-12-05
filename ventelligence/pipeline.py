"""Étapes du pipeline ETL, indépendantes de l'orchestrateur."""
from __future__ import annotations

import logging
import os
import uuid
from dataclasses import dataclass

import pandas as pd

from .config import Config
from .extract import extraire_api, extraire_csv_magasins, extraire_produits, extraire_sql_social
from .load import charger, connecter, debut_run, fin_run
from .monitoring import Metriques
from .transform import ResultatTransformation, transformer

log = logging.getLogger(__name__)


@dataclass
class Extraction:
    web: pd.DataFrame
    magasins: pd.DataFrame
    social: pd.DataFrame
    produits: pd.DataFrame

    @property
    def total(self) -> int:
        return len(self.web) + len(self.magasins) + len(self.social)


def nouvel_id_run() -> str:
    return pd.Timestamp.now(tz="UTC").strftime("%Y%m%dT%H%M%S") + "-" + uuid.uuid4().hex[:6]


def extraire(cfg: Config, m: Metriques) -> Extraction:
    with m.chrono("extraction"):
        ext = Extraction(
            web=extraire_api(cfg.api_url),
            magasins=extraire_csv_magasins(cfg.magasins_dir),
            social=extraire_sql_social(cfg.social_db_url),
            produits=extraire_produits(cfg.produits_csv),
        )
    for source, df in (("web", ext.web), ("magasin", ext.magasins), ("social", ext.social)):
        m.lignes_extraites.labels(source).set(len(df))
    return ext


def transformer_lot(ext: Extraction, m: Metriques) -> ResultatTransformation:
    with m.chrono("transformation"):
        res = transformer(ext.web, ext.magasins, ext.social, ext.produits)
    for motif, n in res.rejets["motif"].value_counts().items():
        m.lignes_rejetees.labels(motif).set(int(n))
    log.info("%s ventes valides, %s rejets", len(res.ventes), len(res.rejets))
    return res


def charger_lot(cfg: Config, ext: Extraction, res: ResultatTransformation, run_id: str,
                m: Metriques) -> int:
    with m.chrono("chargement"):
        con = connecter(cfg.warehouse_path)
        try:
            n = charger(con, res.ventes, res.rejets, ext.produits, run_id)
        finally:
            con.close()
    m.lignes_chargees.set(n)
    return n


def construire_modeles(cfg: Config, m: Metriques) -> None:
    """Lance `dbt build` (modèles + tests) sur l'entrepôt."""
    from dbt.cli.main import dbtRunner

    os.environ["WAREHOUSE_PATH"] = str(cfg.warehouse_path.resolve())
    projet = str(cfg.dbt_project_dir.resolve())
    with m.chrono("dbt"):
        res = dbtRunner().invoke(["build", "--project-dir", projet, "--profiles-dir", projet,
                                  "--log-path", os.path.join(projet, "logs"), "--quiet"])
        echecs = 0
        if res.result is not None:
            echecs = sum(1 for r in res.result if str(getattr(r, "status", "")) in
                         ("fail", "error", "RunStatus.Error", "TestStatus.Fail"))
        m.tests_dbt_en_echec.set(echecs)
        if not res.success:
            raise RuntimeError(f"dbt build en échec ({echecs} noeud(s) en erreur) : {res.exception}")


def journaliser_run(cfg: Config, run_id: str, statut: str, **kw) -> None:
    con = connecter(cfg.warehouse_path)
    try:
        if statut == "en_cours":
            debut_run(con, run_id)
        else:
            fin_run(con, run_id, statut, **kw)
    finally:
        con.close()


def executer(cfg: Config, avec_dbt: bool = True) -> dict:
    """Exécute un run complet sans orchestrateur (utile en local et dans les tests)."""
    m = Metriques()
    run_id = nouvel_id_run()
    journaliser_run(cfg, run_id, "en_cours")
    ext = res = None
    try:
        ext = extraire(cfg, m)
        res = transformer_lot(ext, m)
        n = charger_lot(cfg, ext, res, run_id, m)
        if avec_dbt:
            construire_modeles(cfg, m)
    except Exception as exc:
        journaliser_run(cfg, run_id, "echec", extraites=ext.total if ext else 0,
                        rejetees=len(res.rejets) if res else 0, message=str(exc)[:500])
        m.dernier_run_ok.set(0)
        m.pousser(cfg.pushgateway_url)
        raise
    m.dernier_succes.set_to_current_time()
    m.dernier_run_ok.set(1)
    journaliser_run(cfg, run_id, "succes", extraites=ext.total, chargees=n,
                    rejetees=len(res.rejets))
    m.pousser(cfg.pushgateway_url)
    return {"run_id": run_id, "extraites": ext.total, "chargees": n, "rejetees": len(res.rejets)}
