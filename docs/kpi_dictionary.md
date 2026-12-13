# Dictionnaire des KPI

Livrable semaine 4. Les KPI sont calculés en SQL par `backend/app/services/kpi.py` et exposés par
`GET /api/v1/kpi` (comparaison) et `GET /api/v1/kpi/{building_id}`.
Paramètres communs : `start`, `end` (période, bornes incluses), `tariff_per_kwh` (prix du kWh ; sinon
`TARIFF_PER_KWH` du fichier `.env`, sinon aucun coût n'est calculé). Sans `start`/`end`, toute la période disponible.

## 1. Indicateurs de consommation

| Champ API | Définition | Formule | Unité | Lecture |
|---|---|---|---|---|
| `total_kwh` | Consommation totale de la période | somme des `meter_reading` | kWh | Volume brut ; dépend de la durée et de la taille |
| `mean_kwh` | Consommation horaire moyenne | moyenne des `meter_reading` | kWh/h | Puissance moyenne appelée |
| `peak_kwh` | Pic horaire | maximum des `meter_reading` | kWh | Plus forte heure de la période |
| `peak_timestamp` | Heure du pic | horodatage du maximum | date | À rapprocher des événements d'occupation |
| `min_kwh` | Minimum horaire | minimum des `meter_reading` | kWh | Proche de la charge de base |
| `load_factor` | Facteur de charge | `mean_kwh / peak_kwh` | 0 à 1 | Proche de 1 : consommation régulière ; faible : pics marqués |
| `kwh_per_m2` | Intensité énergétique | `total_kwh / (square_feet × 0,092903)` | kWh/m² | Comparer des bâtiments de tailles différentes (sur une même période) |
| `estimated_cost` | Coût estimé | `total_kwh × tariff_per_kwh` | monnaie du tarif | **Estimation** : un tarif est une hypothèse, pas une facture |

## 2. Indicateurs de comportement

| Champ API | Définition | Formule | Lecture |
|---|---|---|---|
| `night_mean_kwh`, `day_mean_kwh` | Moyennes de nuit (22 h - 6 h) et de jour (8 h - 18 h) | moyennes filtrées par heure | |
| `night_day_ratio` | Rapport nuit / jour | `night_mean / day_mean` | Élevé pour un bâtiment occupé le jour : équipements laissés en marche |
| `weekend_mean_kwh`, `weekday_mean_kwh` | Moyennes du week-end (sam., dim.) et de la semaine | moyennes filtrées par jour | |
| `weekend_weekday_ratio` | Rapport week-end / semaine | `weekend_mean / weekday_mean` | Élevé pour un bâtiment fermé le week-end : même diagnostic |
| `mean_change_vs_previous_pct` | Tendance | variation de `mean_kwh` par rapport à la période précédente de même durée | Disponible si `start` **et** `end` sont fournis |

## 3. Qualité des données

| Champ API | Définition | Formule |
|---|---|---|
| `n_readings` | Nombre d'heures mesurées | nombre de lignes |
| `completeness` | Complétude | `n_readings / heures attendues` (plafonnée à 1) |
| `imputed_share` | Part de valeurs reconstituées | heures `is_imputed` / `n_readings` |

## 4. Règles de recommandation (`GET /api/v1/recommendations/{building_id}`)

Règles métier **explicables** : chaque recommandation renvoie les chiffres qui l'ont déclenchée (`evidence`) et,
lorsqu'une économie est estimée, l'hypothèse utilisée (`assumption`). Les économies ne sont **jamais présentées
comme mesurées**. Seuils dans `backend/app/services/recommendations.py` : ce sont des points de départ à calibrer
avec les gestionnaires.

| Code | Se déclenche si | Gravité | Économie estimée (hypothèse) |
|---|---|---|---|
| `HIGH_NIGHT_LOAD` | usage « de semaine » (Education, Office, Public services, Services) et `night_day_ratio` > 0,75 | warning | `(night_mean - 0,60 × day_mean) × heures × 8/24` : la charge de nuit est ramenée à 60 % de celle de jour |
| `HIGH_WEEKEND_LOAD` | mêmes usages et `weekend_weekday_ratio` > 0,85 | warning | `(weekend_mean - 0,70 × weekday_mean) × heures × 2/7` : charge de week-end ramenée à 70 % |
| `OVERCONSUMPTION_EVENTS` | au moins un événement « high » de gravité medium/high (hors échos) sur la période | critical si gravité high, sinon warning | aucune (excès observé par rapport à la prévision, non garanti d'être évitable) |
| `UNDERCONSUMPTION_EVENTS` | au moins un événement « low » de gravité medium/high | info | aucune |
| `PEAKY_LOAD` | `load_factor` < 0,30 | info | aucune |
| `RISING_TREND` | `mean_change_vs_previous_pct` > 15 | warning | aucune |
| `DATA_QUALITY` | `completeness` < 0,90 ou `imputed_share` > 0,10 | info | aucune |
