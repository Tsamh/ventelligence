"""Configuration lue dans les variables d'environnement."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Config:
    api_url: str
    magasins_dir: Path
    social_db_url: str
    produits_csv: Path
    warehouse_path: Path
    dbt_project_dir: Path
    pushgateway_url: str | None
    schedule_cron: str

    @classmethod
    def depuis_env(cls, env: dict[str, str] | None = None) -> "Config":
        env = dict(os.environ if env is None else env)
        racine = Path(__file__).resolve().parent.parent
        return cls(
            api_url=env.get("API_URL", "http://localhost:8000").rstrip("/"),
            magasins_dir=Path(env.get("MAGASINS_DIR", "data/sources/magasins")),
            social_db_url=env.get("SOCIAL_DB_URL", "sqlite:///data/sources/social.db"),
            produits_csv=Path(env.get("PRODUITS_CSV", "data/sources/produits.csv")),
            warehouse_path=Path(env.get("WAREHOUSE_PATH", "data/warehouse/ventelligence.duckdb")),
            dbt_project_dir=Path(env.get("DBT_PROJECT_DIR", str(racine / "warehouse"))),
            pushgateway_url=env.get("PUSHGATEWAY_URL") or None,
            schedule_cron=env.get("SCHEDULE_CRON", "0 2 * * *"),
        )
