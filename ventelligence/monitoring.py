"""Métriques Prometheus du pipeline, poussées vers un Pushgateway.

Prometheus récupère ensuite les métriques du Pushgateway et Grafana les affiche
(tableau de bord fourni dans monitoring/grafana).
"""
from __future__ import annotations

import logging
import time

from prometheus_client import CollectorRegistry, Counter, Gauge, push_to_gateway

log = logging.getLogger(__name__)
JOB = "ventelligence_etl"


class Metriques:
    def __init__(self) -> None:
        self.registry = CollectorRegistry()
        self.lignes_extraites = Gauge("ventelligence_lignes_extraites", "Lignes extraites par source",
                                      ["source"], registry=self.registry)
        self.lignes_chargees = Gauge("ventelligence_lignes_chargees",
                                     "Ventes chargées lors du dernier run", registry=self.registry)
        self.lignes_rejetees = Gauge("ventelligence_lignes_rejetees", "Lignes rejetées par motif",
                                     ["motif"], registry=self.registry)
        self.duree_etape = Gauge("ventelligence_duree_etape_secondes", "Durée de chaque étape",
                                 ["etape"], registry=self.registry)
        self.dernier_succes = Gauge("ventelligence_dernier_succes_timestamp",
                                    "Horodatage du dernier run réussi", registry=self.registry)
        self.dernier_run_ok = Gauge("ventelligence_dernier_run_ok",
                                    "1 si le dernier run a réussi, 0 sinon", registry=self.registry)
        self.echecs = Counter("ventelligence_echecs", "Runs en échec", ["etape"],
                              registry=self.registry)
        self.tests_dbt_en_echec = Gauge("ventelligence_tests_dbt_en_echec",
                                        "Tests dbt en échec au dernier run", registry=self.registry)

    def chrono(self, etape: str) -> "_Chrono":
        return _Chrono(self, etape)

    def pousser(self, url: str | None) -> bool:
        """Pousse les métriques ; une panne du monitoring ne doit jamais casser le pipeline."""
        if not url:
            return False
        try:
            push_to_gateway(url, job=JOB, registry=self.registry, timeout=5)
            return True
        except Exception as exc:  # noqa: BLE001
            log.warning("impossible de pousser les métriques vers %s : %s", url, exc)
            return False


class _Chrono:
    def __init__(self, m: Metriques, etape: str) -> None:
        self.m, self.etape = m, etape

    def __enter__(self):
        self.t0 = time.perf_counter()
        return self

    def __exit__(self, exc_type, exc, tb):
        self.m.duree_etape.labels(self.etape).set(time.perf_counter() - self.t0)
        if exc_type is not None:
            self.m.echecs.labels(self.etape).inc()
        return False
