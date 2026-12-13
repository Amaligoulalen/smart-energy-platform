# Énergie Pilotage

Interface Next.js en français, reliée à l’API FastAPI et aux données PostgreSQL du projet.

## Démarrer

Prérequis : Node.js 20+, environnement Python du projet et base PostgreSQL peuplée (voir le [guide du projet](../README.md)).

Depuis la racine du dépôt, démarrer l’API dans un terminal où l’environnement Python est activé.

```sh
python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

Dans un second terminal :

```sh
cd frontend
npm ci
npm run dev
```

Ouvrir [Énergie Pilotage](http://localhost:3000). Les appels passent par le serveur Next.js. Si l’API écoute ailleurs, définir `ENERGY_API_ORIGIN` dans `frontend/.env.local` avant de démarrer ou de compiler l’interface.

## Tableaux de bord

| Écran | Contenu |
| --- | --- |
| Vue d’ensemble | Consommation, pointe, intensité énergétique, couverture des relevés, météo et recommandations par bâtiment |
| Parc de bâtiments | Recherche, filtres par site et usage, classement et inventaire des bâtiments |
| Prévisions | Consommation observée et prévue, indicateurs par bâtiment et comparaison des modèles |
| Anomalies | Synthèse, filtres et journal paginé avec explications |

Dans **Prévisions**, sélectionner un bâtiment puis cliquer sur **Générer la prévision**.
L’API charge le modèle `ml/models/forecast_model.joblib` et calcule les 24 heures qui suivent le
dernier relevé mesuré dans PostgreSQL. Le résultat est daté selon l’historique disponible
pour le bâtiment. La météo observée de la veille sert d’estimation pour les heures prévues.
Si le fichier du modèle manque, le générer avec `python -m ml.train --no-load` depuis la racine du dépôt.

Les graphiques d’évaluation historique agrègent les heures qui disposent à la fois d’une observation et d’une prévision.

Commandes de vérification : `npm run typecheck` et `npm run build`.
