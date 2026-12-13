# Architecture de la plateforme

Livrable semaine 2 : schéma d'architecture. Les diagrammes sont en [Mermaid](https://mermaid.js.org/)
(affichés directement par GitHub).

## 1. Vue d'ensemble

```mermaid
flowchart LR
    subgraph SRC["Sources (données publiques)"]
        K["ASHRAE GEPIII (Kaggle)<br/>train.csv, building_metadata.csv,<br/>weather_train.csv"]
    end

    subgraph ETL["Pipeline ETL (Python / Pandas)"]
        E1["Extract"] --> E2["Clean"] --> E3["Transform + Validate"] --> E4["Load (COPY)"]
    end

    DB[("PostgreSQL<br/>buildings · weather ·<br/>electricity_consumption")]

    subgraph ML["Machine Learning (semaines 4-5)"]
        M1["Features + baseline"] --> M2["Modèles de prévision"]
        M1 --> M3["Détection d'anomalies"]
    end

    API["API REST (FastAPI)<br/>/api/v1/..."]
    WEB["Interface web (React / Next.js)<br/>+ graphiques Plotly"]

    K --> E1
    E4 --> DB
    DB --> M1
    M2 --> API
    M3 --> API
    DB --> API
    API --> WEB
```

## 2. Couches et responsabilités

| Couche | Rôle | Dossier | Responsable |
|---|---|---|---|
| Exploration | Qualité des données, sélection des bâtiments, rapport EDA | `exploration/` | Amal |
| Pipeline ETL | Importation, nettoyage, transformation, chargement reproductibles | `pipeline/` | Amal |
| Base de données | Schéma PostgreSQL et script d'initialisation | `sql/`, `pipeline/init_db.py` | Amal |
| API backend | Accès en lecture aux données, prévisions et alertes | `backend/` | Amal |
| Machine Learning | Baseline, prévision (MAE/RMSE/MAPE/CV(RMSE)), anomalies ; méthode : `docs/ml_methodology.md` | `ml/` | Amal |
| Interface web | Tableaux de bord, comparaison, prévisions, alertes | `frontend/` | Kholoud |
| Visualisation | Graphiques Plotly / Power BI | `dashboards/` | Kholoud |

## 3. Choix techniques

| Besoin | Choix | Justification |
|---|---|---|
| Traitement | Python, Pandas, NumPy | Cités dans le cahier des charges ; écosystème ML |
| Stockage | PostgreSQL 16 | Exigé par le cahier des charges ; `date_trunc` pour agréger par heure/jour/semaine/mois directement en SQL |
| Accès base | SQLAlchemy 2 + psycopg2 | ORM pour l'API ; `COPY` natif pour le chargement massif |
| Backend | FastAPI | Documentation OpenAPI automatique (`/docs`), validation Pydantic |
| ML | scikit-learn (Ridge, Random Forest, HistGradientBoosting, Isolation Forest) | Pas de dépendance supplémentaire ; voir `docs/ml_methodology.md` |
| Frontend | React / Next.js | Cahier des charges |
| Environnement | Docker Compose (PostgreSQL), venv Python | Installation reproductible |

## 4. Flux de données

1. Les CSV bruts sont déposés dans `data/raw/` (non versionnés : trop volumineux).
2. `python -m exploration.select_buildings` produit `data/interim/selected_buildings.csv`
   (versionné : il fige l'échantillon, donc la reproductibilité).
3. `python -m pipeline.run_etl` lit uniquement ces bâtiments, applique les règles de
   `docs/preparation_strategy.md`, écrit des copies Parquet dans `data/processed/` puis recharge
   PostgreSQL en **une seule transaction** (TRUNCATE + COPY : relancer donne toujours la même base).
4. `python -m ml.train` construit les variables (`data/processed/ml/features.parquet`), compare les modèles,
   produit des prévisions hors échantillon et les charge dans `forecasts` / `model_metrics`.
5. `python -m ml.anomaly_detection` détecte les événements inhabituels et remplit `anomalies`.
6. L'API FastAPI lit PostgreSQL et expose du JSON ; le frontend ne lit **jamais** la base directement.

## 5. Contrat d'interface API (Amal → Kholoud)

Préfixe : `/api/v1`. Documentation interactive : `http://127.0.0.1:8000/docs`.
Les dates sont des timestamps locaux sans fuseau (ex. `2016-03-01T00:00:00`).

| Méthode | Route | Paramètres | Statut |
|---|---|---|---|
| GET | `/health`, `/health/db` | | disponible |
| GET | `/sites` | | disponible |
| GET | `/primary-uses` | | disponible |
| GET | `/buildings` | `site_id`, `primary_use`, `limit`, `offset` | disponible |
| GET | `/buildings/{building_id}` | | disponible |
| GET | `/consumption/{building_id}` | `start`, `end`, `resolution` = hour/day/week/month, `limit` | disponible |
| GET | `/consumption/{building_id}/range` | | disponible |
| GET | `/weather/{site_id}` | `start`, `end`, `resolution`, `limit` | disponible |
| GET | `/kpi` | `building_id` (répétable), `site_id`, `primary_use`, `start`, `end`, `tariff_per_kwh` | disponible |
| GET | `/kpi/{building_id}` | `start`, `end`, `tariff_per_kwh` | disponible |
| GET | `/forecast/{building_id}` | `start`, `end`, `resolution`, `limit` | disponible |
| GET | `/forecast/metrics` | `split`, `building_id`, `selected_only` | disponible |
| GET | `/anomalies` | `building_id`, `site_id`, `severity`, `direction`, `start`, `end`, `include_echoes`, `limit`, `offset` | disponible |
| GET | `/anomalies/summary` | `building_id`, `site_id`, `start`, `end`, `include_echoes` | disponible |
| GET | `/recommendations/{building_id}` | `start`, `end`, `tariff_per_kwh` | disponible |

Les prévisions sont des **rétro-prévisions** (le jeu de données s'arrête fin 2016) : elles existent à partir du
4e mois. Les définitions des KPI et des règles de recommandation sont dans [`kpi_dictionary.md`](kpi_dictionary.md).

Le frontend (Next.js sur `localhost:3000`) est autorisé par CORS ; la liste des origines se règle
dans `.env` (`CORS_ORIGINS`).

## 6. Sécurité et limites

- Prototype local, sans authentification : à ne pas exposer sur Internet.
- Le fichier `.env` (mots de passe) n'est jamais versionné ; `.env.example` sert de modèle.
- Les données sont historiques (2016) : il n'y a pas de connexion à des compteurs en temps réel.
