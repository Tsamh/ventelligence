# ventelligence

> **Vente + intelligence** : un pipeline ETL qui centralise les ventes d'un e-commerce multicanal
> (site web, magasins physiques, réseaux sociaux) dans un entrepôt de données pour identifier les
> produits phares, les pics d'activité et les tendances.

## Contexte

Une entreprise de e-commerce vend sur trois canaux qui ne parlent pas le même langage :

| Canal | Source | Particularités |
|---|---|---|
| Boutique en ligne | API REST paginée (JSON) | commandes multi-articles, annulations, doublons renvoyés par la plateforme |
| Magasins physiques | un export CSV par magasin | séparateur `;`, virgule décimale, dates `jj/mm/aaaa`, codes produits mal saisis, quantités manquantes |
| Réseaux sociaux | base relationnelle (SQL) | horodatage Unix, montant total avec codes promo, plateformes en casse libre |

Le pipeline extrait ces trois sources, les harmonise et les nettoie, charge le résultat dans un
entrepôt, puis construit un modèle en étoile et des tables d'analyse prêtes à l'emploi. Il tourne
chaque nuit et chaque run est surveillé.

Les données sont simulées par un générateur déterministe (`sources/generate.py`) qui injecte
volontairement des défauts réalistes pour éprouver la transformation.

## Architecture

```mermaid
flowchart LR
    API[API boutique en ligne] --> E
    CSV[CSV magasins] --> E
    SQL[(Base réseaux sociaux)] --> E
    subgraph Prefect [Flow Prefect planifié]
        E[Extraction<br/>requests - pandas - SQLAlchemy] --> T[Transformation<br/>pandas]
        T --> L[Chargement<br/>schéma raw]
        L --> D[dbt build<br/>modèles + tests]
    end
    L --> W[(Entrepôt DuckDB)]
    D --> W
    E & T & L & D -. métriques .-> PG[Pushgateway] --> P[Prometheus] --> G[Grafana]
```

## Technologies

| Étape | Choix | Pourquoi |
|---|---|---|
| Extraction | Python - requests - pandas - SQLAlchemy | API paginée avec retries et backoff exponentiel, CSV, base SQL |
| Transformation | pandas puis **dbt** | pandas pour harmoniser et nettoyer, dbt pour modéliser (étoile, marts) et tester |
| Chargement | **DuckDB** via dbt-duckdb | entrepôt analytique local et gratuit ; il suffit d'ajouter une cible `dbt-bigquery` ou `dbt-snowflake` dans `profiles.yml` pour passer sur un entrepôt cloud |
| Orchestration | **Prefect 3** | tâches avec retries, déploiement planifié par cron, interface web de suivi |
| Monitoring | **Prometheus** + Pushgateway + **Grafana** | métriques par run et par étape, alertes, tableau de bord provisionné |
| Conteneurisation | Docker Compose | toute la stack démarre en une commande |
| Tests | pytest + tests dbt | 28 tests Python et 21 tests de données dbt |

## Ce que fait le pipeline

**Extraction** (`ventelligence/extract.py`)
- parcourt toutes les pages de l'API ; retries sur erreurs réseau, 5xx et 429, pas de retry inutile sur une erreur 4xx ;
- lit tous les CSV des magasins en texte brut pour ne rien perdre avant le nettoyage ;
- interroge la base des réseaux sociaux avec SQLAlchemy (n'importe quel SGBD via l'URL de connexion).

**Transformation** (`ventelligence/transform.py`)
- ramène les trois canaux à un schéma commun : `vente_id, commande_id, canal, point_de_vente, date_vente, produit_id, quantite, prix_unitaire, montant` ;
- normalise les formats (virgule décimale, dates françaises, horodatage Unix, casse et espaces des codes produits) ;
- écarte les commandes annulées, les doublons, les quantités nulles ou manquantes, les prix invalides et les produits inconnus ;
- chaque ligne écartée est conservée dans une table de rejets **avec son motif**, rien n'est perdu silencieusement.

**Chargement** (`ventelligence/load.py`)
- transaction unique par lot (tout ou rien) ;
- idempotent : rejouer un run remplace les ventes déjà présentes au lieu de les dupliquer ;
- journal des runs (`raw.runs`) : début, fin, statut, volumes, message d'erreur.

**Modélisation dbt** (`warehouse/`)

| Modèle | Contenu |
|---|---|
| `stg_ventes`, `stg_produits` | vues de staging typées |
| `dim_produits`, `dim_dates` | dimensions (calendrier avec trimestre, mois, week-end) |
| `fct_ventes` | faits enrichis : catégorie, écart au prix catalogue |
| `mart_top_produits` | classement des produits par chiffre d'affaires |
| `mart_ventes_journalieres` | commandes, unités, CA et panier moyen par jour et par canal |
| `mart_tendances_mensuelles` | CA mensuel par canal et croissance d'un mois sur l'autre |
| `mart_qualite` | rejets par run, canal et motif |

Tests dbt : unicité, non-nullité, valeurs acceptées, intégrité référentielle, montants positifs et
cohérence du chiffre d'affaires entre la table de faits et les marts.

**Monitoring** (`ventelligence/monitoring.py`, `monitoring/`)
- métriques poussées à chaque run : lignes extraites par source, ventes chargées, rejets par motif, durée de chaque étape, tests dbt en échec, statut et horodatage du dernier succès ;
- alertes Prometheus : pas de succès depuis 26 h, dernier run en échec, taux de rejet supérieur à 10 %, tests dbt en échec ;
- une panne du monitoring ne fait jamais échouer le pipeline.

## Démarrage

### Avec Docker (stack complète)

```bash
cp .env.example .env
docker compose up -d --build
```

| Service | URL |
|---|---|
| Interface Prefect (runs, planification) | http://localhost:4200 |
| Grafana (tableau de bord « Ventelligence ») | http://localhost:3000 |
| Prometheus (métriques, alertes) | http://localhost:9090 |
| API simulée de la boutique en ligne | http://localhost:8000/api/orders |

Le flow est déployé avec la planification `SCHEDULE_CRON` (2 h du matin par défaut). Pour lancer
un run tout de suite :

```bash
docker compose run --rm pipeline python -m ventelligence.flows --once
```

### En local

```bash
python -m venv .venv && source .venv/bin/activate   # Windows : .venv\Scripts\activate
pip install -r requirements-dev.txt
python -m sources.generate --dossier data/sources
python -m sources.api_boutique &                     # API sur le port 8000
python -m ventelligence                              # un run complet (ETL + dbt build)
pytest
```

### Explorer l'entrepôt

```python
import duckdb
con = duckdb.connect("data/warehouse/ventelligence.duckdb", read_only=True)
con.sql("SELECT * FROM marts.mart_top_produits ORDER BY rang_ca LIMIT 5").show()
```

Exemple de sortie sur les données simulées :

| produit_id | nom | categorie | unites_vendues | chiffre_affaires | rang_ca |
|---|---|---|---|---|---|
| P007 | Smartphone Android | Électronique | 150 | 14 240 500 | 1 |
| P006 | Pagne wax 6 yards | Mode | 697 | 12 522 600 | 2 |
| P004 | Boubou brodé | Mode | 289 | 10 104 500 | 3 |

## Structure

```
ventelligence/
├── sources/              # générateur de données et API simulée
├── ventelligence/        # extraction, transformation, chargement, monitoring, flow Prefect
├── warehouse/            # projet dbt (staging, marts, tests)
├── monitoring/           # Prometheus (scrape + alertes) et Grafana (provisioning + dashboard)
├── tests/                # tests pytest (unitaires et de bout en bout)
├── Dockerfile
└── docker-compose.yml
```

## Pistes d'amélioration

- brancher une cible BigQuery ou Snowflake dans `profiles.yml` ;
- chargement incrémental (filtre sur la date de mise à jour côté API) ;
- envoi des alertes via Alertmanager (e-mail, Slack).

## Auteur

Samba Hama TRAORE - [GitHub](https://github.com/Tsamh)
