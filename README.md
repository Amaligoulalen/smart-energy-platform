# Smart Energy Consumption Management Platform

Projet de fin d'année : Génie Informatique, filière IA & Data (5e année).
Plateforme web de suivi, d'analyse et de prédiction de la consommation énergétique de bâtiments,
à partir du jeu de données **ASHRAE Great Energy Predictor III** (Kaggle).

**Équipe** : Amal Igoulalen (backend, données, ML) · Kholoud Benomar (visualisation, interface web)
**Encadrant** : Pr Adil Chergui

## Structure du dépôt

```
smart-energy-platform/
├── backend/        API FastAPI                                  (Amal)
│   └── app/        main.py, config.py, database.py, models.py, schemas.py, routers/
├── pipeline/       ETL : extract, clean, transform, load, init_db, run_etl     (Amal)
├── exploration/    Exploration des données, sélection des bâtiments            (Amal)
├── ml/             Prévision et détection d'anomalies (semaines 4-5)           (Amal)
├── sql/            schema.sql (DDL de référence)                               (Amal)
├── docs/           Architecture, modèle de données, stratégie, rapport EDA     (Amal)
├── tests/          Tests unitaires et tests d'API
├── frontend/       Interface web React / Next.js                               (Kholoud)
├── dashboards/     Graphiques Plotly / Power BI                                (Kholoud)
└── data/           raw/ interim/ processed/  (contenu non versionné)
```

## Installation (à faire une fois)

Prérequis : Python 3.10+, Git, Docker Desktop (ou PostgreSQL installé localement), compte Kaggle.

```bash
python -m venv .venv
# Windows (PowerShell) :   .venv\Scripts\Activate.ps1      Windows (cmd) :  .venv\Scripts\activate.bat
# macOS / Linux / Git Bash : source .venv/bin/activate
pip install -r requirements.txt

# Fichier de configuration locale
# Windows : copy .env.example .env        macOS / Linux : cp .env.example .env

docker compose up -d                       # démarre PostgreSQL
```

## Télécharger les données

1. Se connecter à Kaggle, **accepter les règles** de la compétition sur
   <https://www.kaggle.com/c/ashrae-energy-prediction/rules>.
2. Créer un jeton API (Kaggle → Settings → *Create New Token*) et placer `kaggle.json` dans
   `~/.kaggle/` (Windows : `C:\Users\<nom>\.kaggle\`).
3. Télécharger **seulement** les 3 fichiers utiles :

```bash
kaggle competitions download ashrae-energy-prediction -f train.csv -p data/raw
kaggle competitions download ashrae-energy-prediction -f building_metadata.csv -p data/raw
kaggle competitions download ashrae-energy-prediction -f weather_train.csv -p data/raw
```

Si des fichiers `.zip` apparaissent dans `data/raw/`, les extraire :

```bash
python -c "import zipfile, glob; [zipfile.ZipFile(z).extractall('data/raw') for z in glob.glob('data/raw/*.zip')]"
```

Alternative : télécharger les fichiers à la main depuis la page *Data* de la compétition et les déposer dans `data/raw/`.

## Semaine 2 : exploration

```bash
python -m exploration.explore             # écrit docs/eda_report.md et docs/figures/*.png
python -m exploration.select_buildings    # écrit data/interim/selected_buildings.csv
```

## Semaine 3 : pipeline, base de données, API

```bash
python -m pipeline.init_db --reset        # crée les tables PostgreSQL
python -m pipeline.run_etl                # extrait, nettoie, transforme, charge
pytest                                    # tests unitaires + tests d'API
uvicorn backend.app.main:app --reload     # API sur http://127.0.0.1:8000  (docs : /docs)
```

Exemples : `http://127.0.0.1:8000/api/v1/buildings`, `.../api/v1/consumption/16?resolution=day`,
`.../api/v1/weather/1?resolution=day`.

## Travailler à deux avec Git

Voir [CONTRIBUTING.md](CONTRIBUTING.md). Règle d'or : chacune travaille dans ses dossiers, sur sa branche, et on fusionne par Pull Request.

## Dépannage

| Symptôme | Cause / solution |
|---|---|
| `connection refused` sur le port 5432 | PostgreSQL n'est pas démarré : `docker compose up -d` (Docker Desktop doit être lancé) |
| Port 5432 déjà utilisé | Un PostgreSQL local tourne déjà : changer `POSTGRES_PORT` **et** le port dans `DATABASE_URL` (`.env`), puis `docker compose up -d` |
| `ModuleNotFoundError: backend` | Lancer les commandes **depuis la racine du dépôt** avec `python -m ...` |
| `ModuleNotFoundError: six` en lançant `kaggle` | `pip install six` |
| Kaggle répond 403 | Règles de la compétition non acceptées (étape 1) |
| `FileNotFoundError ... selected_buildings.csv` | Lancer d'abord `python -m exploration.select_buildings` |
| `python` introuvable sous Windows | Essayer `py` à la place de `python` |
| Mémoire insuffisante pendant l'exploration | Fermer les autres applications ; le 1er passage lit `train.csv` (~20 M de lignes) par morceaux, les suivants utilisent le cache Parquet |
