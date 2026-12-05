"""Orchestration Prefect du pipeline ETL des ventes.

python -m ventelligence.flows --once   # un run immédiat
python -m ventelligence.flows          # déploiement planifié (cron SCHEDULE_CRON)
"""
from __future__ import annotations

import argparse

from prefect import flow, get_run_logger, task

from . import pipeline
from .config import Config
from .monitoring import Metriques


@task(name="extraction", retries=2, retry_delay_seconds=30)
def t_extraire(cfg: Config, m: Metriques) -> pipeline.Extraction:
    return pipeline.extraire(cfg, m)


@task(name="transformation")
def t_transformer(ext: pipeline.Extraction, m: Metriques):
    return pipeline.transformer_lot(ext, m)


@task(name="chargement", retries=1, retry_delay_seconds=10)
def t_charger(cfg: Config, ext, res, run_id: str, m: Metriques) -> int:
    return pipeline.charger_lot(cfg, ext, res, run_id, m)


@task(name="dbt build")
def t_dbt(cfg: Config, m: Metriques) -> None:
    pipeline.construire_modeles(cfg, m)


@flow(name="etl-ventes", log_prints=True)
def etl_ventes(avec_dbt: bool = True) -> dict:
    cfg = Config.depuis_env()
    log = get_run_logger()
    m = Metriques()
    run_id = pipeline.nouvel_id_run()
    pipeline.journaliser_run(cfg, run_id, "en_cours")
    ext = res = None
    try:
        ext = t_extraire(cfg, m)
        res = t_transformer(ext, m)
        n = t_charger(cfg, ext, res, run_id, m)
        if avec_dbt:
            t_dbt(cfg, m)
    except Exception as exc:
        pipeline.journaliser_run(cfg, run_id, "echec", extraites=ext.total if ext else 0,
                                 rejetees=len(res.rejets) if res else 0, message=str(exc)[:500])
        m.dernier_run_ok.set(0)
        m.pousser(cfg.pushgateway_url)
        raise
    m.dernier_succes.set_to_current_time()
    m.dernier_run_ok.set(1)
    pipeline.journaliser_run(cfg, run_id, "succes", extraites=ext.total, chargees=n,
                             rejetees=len(res.rejets))
    m.pousser(cfg.pushgateway_url)
    resume = {"run_id": run_id, "extraites": ext.total, "chargees": n, "rejetees": len(res.rejets)}
    log.info("run terminé : %s", resume)
    return resume


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--once", action="store_true", help="exécuter un seul run puis quitter")
    a = p.parse_args()
    if a.once:
        etl_ventes()
    else:
        etl_ventes.serve(name="ventes-quotidien", cron=Config.depuis_env().schedule_cron)
