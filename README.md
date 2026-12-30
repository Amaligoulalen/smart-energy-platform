# Énergie Pilotage · Smart Energy Platform

Projet de fin d’année en Génie informatique, filière IA & Data (5e année). La plateforme suit la consommation électrique des bâtiments, génère des prévisions horaires et signale les écarts inhabituels.

**Équipe** · Amal Igoulalen et Kholoud Benomar

**Responsabilité technique** · Amal Igoulalen (données, backend, apprentissage automatique, interface et visualisations)

**Travaux communs** · Tests d’intégration, rapport et présentation

**Encadrant** · Pr Adil Chergui

## Périmètre

Le prototype exploite les relevés horaires de 2016 du jeu de données [ASHRAE Great Energy Predictor III](https://www.kaggle.com/competitions/ashrae-energy-prediction). Le pipeline a préparé **605 567 relevés électriques pour 69 bâtiments répartis sur 10 sites**. Il conserve un indicateur pour les **244 valeurs interpolées** et laisse **529 heures manquantes**. La sélection des bâtiments repose sur la couverture des relevés, la qualité des séries et la diversité des usages.

## Technologies et architecture

| Couche | Technologies | Rôle |
| --- | --- | --- |
| Données et ETL | Python, pandas, NumPy, PyArrow, Parquet | Sélection, nettoyage, interpolation des lacunes courtes et préparation des séries horaires |
| Stockage | PostgreSQL, SQL, Docker Compose | Bâtiments, météo, consommation, résultats de validation et événements |
| API | FastAPI, Pydantic, SQLAlchemy, Uvicorn | Lecture des données, agrégations, KPI, recommandations et calcul des prévisions |
| Modélisation | scikit-learn, Joblib | Entraînement, comparaison temporelle, sauvegarde et exécution du modèle |
| Interface | Next.js, React, TypeScript, Recharts | Tableaux de bord en français et graphiques interactifs |
| Vérification | pytest, HTTPX, TypeScript | Tests d’ETL, de modèle et d’API, vérification des types de l’interface |

![Architecture technique de la plateforme](docs/diagrams/04-architecture.svg)

[Cas d’utilisation](docs/diagrams/01-cas-utilisation.svg) · [Séquence de prévision](docs/diagrams/02-sequence.svg) · [Schéma relationnel](docs/diagrams/03-schema.svg)

Le modèle et les mesures récentes sont utilisés par l’API au moment où l’utilisateur demande une nouvelle prévision. Les courbes historiques et les alertes reposent sur les résultats de validation déjà chargés en base.

## Tableaux de bord

### Vue d’ensemble

Les filtres sélectionnent le bâtiment, la période et le regroupement. Les cartes affichent le total électrique, la pointe horaire, l’intensité par m² et la couverture des relevés. L’anneau répartit les kWh de la période entre les quatre trimestres. Pour le bâtiment 127, le premier trimestre représente 26,8 % du total annuel. En limitant les dates à janvier–mars, cette part passe à 100 %.

![Vue d’ensemble, indicateurs et courbe de consommation](docs/screenshots/dashboard.jpg)

Sous la courbe, la température du site aide à situer les variations saisonnières. Le panneau de recommandations signale les épisodes à examiner. Un excédent calculé par rapport au modèle ne constitue pas une économie garantie.

![Température extérieure et actions recommandées](docs/screenshots/weather.jpg)

### Parc de bâtiments

L’inventaire se filtre par site et usage. Le classement par volume repère les bâtiments les plus consommateurs et l’intensité en kWh/m² permet de comparer des surfaces différentes.

![Parc de bâtiments et classement par consommation](docs/screenshots/buildings.jpg)

### Prévisions

Le bouton **Générer la prévision** calcule 24 valeurs horaires en kWh après le dernier relevé mesuré du bâtiment. L’écran affiche la date du relevé, l’heure de calcul, la courbe, le total et les valeurs horaires. Pour le bâtiment 127, le dernier relevé date du 31 décembre 2016 à 23 h et la prévision calculée pour le 1er janvier 2017 totalise **391,3 kWh**, avec une pointe de **18,3 kWh à 14 h**.

![Prévision générée à la demande pour le bâtiment 127](docs/screenshots/forecast-24h.jpg)

Le bilan rétrospectif compare les mesures aux prévisions historiques et affiche les erreurs du modèle. Les dates et le regroupement sous **Évaluation historique** modifient la courbe de comparaison. La prévision à la demande reste ancrée au dernier relevé mesuré.

![Comparaison historique entre consommation observée et prévue](docs/screenshots/forecast.jpg)

### Anomalies

Le journal filtre les événements par bâtiment, dates, gravité et sens de l’écart. Chaque entrée présente la durée, l’écart d’énergie et une explication. Une alerte s’appuie sur l’écart entre un relevé disponible et la prévision correspondante.

![Indicateurs et journal filtrable des anomalies électriques](docs/screenshots/anomalies.jpg)

## Modèle et résultats

La **forêt aléatoire** estime la consommation électrique horaire. Elle utilise le calendrier, la météo du site, les caractéristiques du bâtiment et les consommations décalées de 24, 48 et 168 heures. Les références saisonnières utilisent notamment la consommation de la même heure la veille ou la semaine précédente.

Pour l’[audit chronologique](docs/forecast_audit.md), les modèles sont entraînés sur janvier à juin et comparés sur juillet à septembre. La forêt est retenue selon la médiane du CV(RMSE) par bâtiment, puis réentraînée jusqu’à septembre. Le test d’octobre à décembre 2016 compare les scénarios sur les mêmes **151 660 heures mesurées**.

| Scénario de test | MAE | RMSE | WAPE |
| --- | ---: | ---: | ---: |
| Référence · même heure la veille | 10,85 kWh | 39,01 kWh | 12,80 % |
| Forêt · météo observée | 9,37 kWh | 30,37 kWh | 11,06 % |
| Forêt réentraînée · météo de la veille | 9,53 kWh | 31,43 kWh | 11,24 % |

- **MAE** · moyenne de l’erreur absolue en kWh.
- **RMSE** · racine de la moyenne des erreurs au carré, sensible aux écarts importants.
- **WAPE** · somme des erreurs absolues rapportée à la consommation mesurée totale.
- **CV(RMSE)** · RMSE rapportée à la consommation moyenne, utilisée pour comparer les bâtiments.

La RMSE baisse de **22,1 %** avec la météo observée et de **19,4 %** dans l’essai réentraîné avec la météo de la veille. La validation glissante du parc affiche une WAPE de **12,25 %** sur **454 156 heures**, sur une autre période que ce test final. Le calcul à la demande utilise le modèle sauvegardé et prend la météo de la veille comme approximation. Les scores du scénario réentraîné caractérisent cet essai distinct. Le projet exploite actuellement les relevés historiques disponibles en base.

## Installation

Prérequis · Python 3.11 recommandé, Node.js 20+, Git, PostgreSQL (Docker Compose ou installation locale) et accès au jeu de données Kaggle.

Depuis la racine du dépôt, sous PowerShell :

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
docker compose up -d
```

Sous macOS ou Linux, activer l’environnement avec `source .venv/bin/activate` et copier la configuration avec `cp .env.example .env`. Pour une instance PostgreSQL locale, adapter `DATABASE_URL` dans `.env`. En cas de changement de port Docker, modifier aussi `POSTGRES_PORT`. Garder les identifiants réels dans la configuration locale.

### Données, entraînement et API

Accepter les règles de la compétition sur Kaggle. Télécharger et extraire `train.csv`, `building_metadata.csv` et `weather_train.csv` dans `data/raw/`. La sélection des bâtiments est versionnée. Le pipeline et l’entraînement recréent les fichiers Parquet et le modèle local à partir des CSV.

```sh
python -m pipeline.init_db
python -m pipeline.run_etl
python -m ml.features
python -m ml.train
python -m ml.anomaly_detection
python -m pytest -q
python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

L’[API interactive](http://127.0.0.1:8000/docs) expose notamment `GET /api/v1/forecast/{building_id}/next-24h`, les métriques et les anomalies. Pour reproduire l’audit sans remplacer le modèle ou les résultats en base, lancer `python -m ml.audit` après la préparation des variables.

### Interface web

Dans un deuxième terminal, depuis la racine :

```sh
cd frontend
npm ci
npm run dev
```

Ouvrir [Énergie Pilotage](http://localhost:3000). Si l’API écoute sur une autre adresse, définir `ENERGY_API_ORIGIN` dans `frontend/.env.local`. Pour vérifier la compilation, lancer `npm run typecheck` et `npm run build` dans `frontend/`.

## Références pour le rapport

- Données et pipeline · [Exploration](docs/eda_report.md), [préparation](docs/preparation_strategy.md) et [modèle de données](docs/data_model.md).
- Indicateurs · [Dictionnaire des KPI](docs/kpi_dictionary.md).
- Modèle et validation · [Méthodologie](docs/ml_methodology.md), [audit](docs/forecast_audit.md) et [fiche du modèle](ml/models/model_card.json).
- Collaboration · [Convention Git](CONTRIBUTING.md).
