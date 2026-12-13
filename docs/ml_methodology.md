# Méthodologie Machine Learning

Livrables des semaines 4 et 5 : jeu de données préparé, modèle de référence, comparaison de modèles évalués
(MAE, RMSE et autres métriques), détection d'anomalies, seuils d'alerte. Les paramètres sont dans
[`ml/params.py`](../ml/params.py). **Les résultats chiffrés de votre exécution** sont dans
`data/processed/ml/` (`baseline_results.csv`, `model_comparison.csv`, `metrics.csv`) et via
`GET /api/v1/forecast/metrics` : les reporter dans le rapport technique.

## 1. Problème posé

Prévoir la consommation électrique **horaire** de chaque bâtiment **un jour à l'avance** (horizon 24 h) :
une prévision émise à minuit estime les 24 heures suivantes. Cette prévision sert de « consommation attendue » :
l'écart entre le réel et l'attendu alimente la détection d'anomalies.

Hypothèse assumée : la météo de l'heure prévue est connue (on utilise la météo observée comme si c'était une
prévision météo parfaite). En exploitation réelle, il faudrait la prévision météo.

## 2. Variables (`ml/features.py`)

Cible : `y` en kWh ; les modèles apprennent `y_log = log1p(y)`, de sorte que les erreurs sont **relatives**
et que des bâtiments de tailles très différentes sont comparables.

| Famille | Variables |
|---|---|
| Calendrier | heure, jour de semaine, mois, week-end, heure et jour en sinus/cosinus |
| Météo | température, point de rosée, nébulosité, précipitations, pression, vent, température moyenne des dernières 24 h |
| Degrés | degrés de chauffage `max(18 - T, 0)` et de refroidissement `max(T - 18, 0)` (température d'équilibre de 18 °C : hypothèse) |
| Historique | consommation d'il y a 24 h, 48 h, 168 h ; moyenne et écart-type glissants (24 h, 168 h) |
| Bâtiment | usage principal, log de la surface, année de construction, nombre d'étages |

**Pas de fuite d'information du futur.** Toutes les variables d'historique ont au moins 24 h d'âge (`HORIZON_HOURS`)
et sont calculées sur la grille horaire complète (un trou ne décale donc pas les retards). Deux tests le vérifient
(`tests/test_ml.py`) : les retards valent exactement ce qu'ils annoncent, et réécrire le futur ne change aucune
variable d'historique des 24 heures suivantes.

Les valeurs manquantes (année, étages, nébulosité…) ne sont pas imputées pour les arbres (gérées nativement) ;
Ridge utilise la médiane.

## 3. Modèles de référence (semaine 4, `ml/baseline.py`)

| Baseline | Prévision |
|---|---|
| `seasonal_naive_24h` | consommation de la même heure la veille |
| `seasonal_naive_168h` | consommation de la même heure la semaine précédente |
| `hour_of_week_profile` | moyenne du bâtiment pour ce jour de semaine et cette heure, apprise sur la période d'entraînement |

Tout modèle appris doit les battre ; sinon sa complexité n'est pas justifiée.

## 4. Modèles comparés (semaine 5, `ml/train.py`)

| Modèle | Rôle |
|---|---|
| Ridge | référence linéaire |
| Random Forest | arbres, non linéaire |
| HistGradientBoosting (scikit-learn) | boosting ; équivalent de XGBoost dans scikit-learn, sans dépendance supplémentaire |

XGBoost et Prophet, cités dans le cahier des charges comme « éventuels », ne sont pas utilisés : le boosting de
scikit-learn couvre le besoin, et Prophet prévoit des séries isolées alors que nous entraînons un modèle global.
`xgboost` s'ajoute facilement dans `make_model` si l'encadrant le demande.

## 5. Protocole d'évaluation

1. **Hold-out temporel** : entraînement avant le 1er octobre (`HOLDOUT_START`), test à partir de cette date.
   Jamais de découpage aléatoire sur une série temporelle (il ferait fuiter le futur).
2. Tous les modèles, baselines comprises, sont jugés **sur les mêmes lignes** (valeur réellement mesurée, retards disponibles).
3. **Sélection** : modèle appris avec le plus petit CV(RMSE) **médian par bâtiment** (`--select-by` pour changer).
   Les métriques globales sont dominées par les plus gros bâtiments ; la médiane par bâtiment traite chacun également.
4. **Validation glissante (walk-forward)** du modèle retenu : pour chaque mois à partir du 4e, il est ré-entraîné sur
   tout le passé et prévoit le mois. On obtient des prévisions **hors échantillon** pour la majeure partie de l'année,
   stockées dans `forecasts`, et une évaluation mois par mois.
5. Le modèle final est ré-entraîné sur toutes les données (`ml/models/forecast_model.joblib`, fiche `model_card.json`).

### Métriques (`ml/evaluate.py`)

| Métrique | Formule | Remarque |
|---|---|---|
| MAE | moyenne des \|erreurs\| | kWh |
| RMSE | racine de la moyenne des erreurs au carré | kWh ; pénalise les grosses erreurs |
| MAPE | moyenne de \|erreur\|/réel | exclut les heures sous 1 kWh (division par ~0) |
| WAPE | somme des \|erreurs\| / somme du réel | MAPE robuste |
| CV(RMSE) | RMSE / moyenne du réel × 100 | critère ASHRAE Guideline 14 |
| NMBE | somme(réel - prévu) / (n × moyenne du réel) × 100 | biais ; > 0 : le modèle sous-estime |

Repères de l'ASHRAE Guideline 14 (calibration de modèles énergétiques) pour des données **horaires** :
CV(RMSE) ≤ 30 % et |NMBE| ≤ 10 % (mensuel : 15 % et 5 %). Ce sont des repères de qualité, pas des preuves ;
d'autres protocoles (IPMVP) sont plus stricts. **Ces seuils s'appliquent bâtiment par bâtiment** : `ml/train.py` affiche la
part de bâtiments qui les respectent, et non un verdict sur la moyenne de tous les bâtiments mélangés.

### Lire les résultats sur données réelles

- **N'utilisez jamais les chiffres d'un `--fast`** : ce mode utilise des modèles volontairement petits, uniquement pour
  vérifier que la chaîne tourne. Seul un `python -m ml.train` complet fait foi.
- **CV(RMSE) global vs par bâtiment.** Le CV(RMSE) « global » (tous les bâtiments mélangés) est dominé par les
  bâtiments les plus gros et les plus irréguliers ; il peut dépasser 30 % alors que la plupart des bâtiments
  respectent le seuil. Le test de la Guideline 14 est la **part de bâtiments conformes** et le CV(RMSE) **médian par
  bâtiment**. Rapportez les deux, en précisant lequel est lequel.
- **RMSE / MAE.** Pour des erreurs « bien élevées » ce rapport vaut environ 1,3. Un rapport de 3 à 4 signifie que
  quelques erreurs énormes (pannes, pics, jours exceptionnels) dominent le RMSE alors que l'heure typique est bien
  prévue : le WAPE (erreur absolue totale / consommation totale) décrit alors mieux l'erreur ordinaire.
  Ces grosses erreurs sont aussi, en partie, les anomalies que le système doit repérer.
- **`python -m ml.diagnose`** (sans ré-entraînement) montre : la concentration de l'erreur, les bâtiments qui la
  dominent, les résultats par usage et par mois, et le volume d'alertes obtenu pour plusieurs seuils.
  Lisez d'abord les 10 bâtiments qui pèsent le plus : défaut de compteur, fonctionnement irrégulier ou calendrier
  non modélisé (vacances universitaires, jours fériés) s'y cachent souvent.

## 6. Détection d'anomalies (`ml/anomaly_detection.py`)

Pas d'anomalies étiquetées dans le jeu de données : la détection est donc non supervisée et **explicable**.

1. Résidu = `log1p(réel) - log1p(prévu)`, uniquement sur les prévisions hors échantillon.
2. **Score z robuste par bâtiment** : `(résidu - médiane) / (1,4826 × MAD)`, avec un plancher sur l'échelle
   (`MIN_RESIDUAL_SCALE` = 0,03, soit environ 10 % d'écart à 3,5) pour ne pas signaler des écarts négligeables
   chez les bâtiments très réguliers.
3. Une heure est anormale si |z| ≥ 3,5 (`Z_THRESHOLD`, seuil usuel du z-score modifié d'Iglewicz et Hoaglin).
4. Les heures anormales voisines (écart ≤ 2 h) sont fusionnées en **événements**. Un événement de moins de 2 h
   est écarté sauf s'il est extrême (|z| ≥ 7) : cela supprime les valeurs aberrantes isolées dues au hasard.
5. **Gravité** : low (|z| < 5), medium (5 à 7), high (≥ 7). **Sens** : `high` = consommation supérieure à la
   prévision (gaspillage possible), `low` = inférieure (panne, fermeture, défaut de compteur).
6. **Second avis non supervisé** : une Isolation Forest (variables : z, heure, week-end, température, niveau relatif)
   confirme ou non chaque événement (`iforest_confirmed`).
7. Chaque événement reçoit une **explication en français** (écart en %, durée, heure du pic, kWh en excès).

### Deux pièges connus, traités

- **Écho** : le modèle réutilise la consommation de la veille et de la semaine précédente ; après une vraie
  anomalie, il « s'attend » à ce qu'elle se répète et signale à tort le jour normal suivant, avec le **signe opposé**.
  Ces événements sont marqués `likely_echo` (conservés en base, masqués par défaut dans l'API : `include_echoes=true`
  pour les voir).
- **Contamination de l'entraînement** : si les anomalies restent dans les données d'entraînement, le modèle les
  apprend. Dans la validation glissante, les heures jugées anormales par les mois précédents sont exclues de
  l'entraînement des mois suivants, ainsi que du modèle final.

### Calibrer le volume d'alertes

Une alerte n'a de valeur que si elle reste rare : au-delà de quelques événements par bâtiment et par mois, plus personne
ne les lit. Le volume dépend de la qualité des prévisions : plus les résidus sont grands et irréguliers, plus le même
seuil produit d'alertes. La section G de `python -m ml.diagnose` donne le nombre d'événements pour plusieurs seuils ;
choisissez avec l'encadrant un **budget d'alertes** puis réglez :

```bash
python -m ml.anomaly_detection --z-threshold 6 --min-duration 4
```

`--z-threshold` fixe la sensibilité, `--min-duration` écarte les événements courts (sauf s'ils dépassent `--bypass-z`).
Si vous modifiez `Z_THRESHOLD` dans `ml/params.py`, relancez aussi `python -m ml.train` : les heures jugées anormales
sont exclues de l'entraînement des mois suivants avec ce seuil.

## 7. Validation de la détection

`tests/test_ml.py` injecte des anomalies connues (surconsommation, panne, pic d'une heure, écho) dans des résidus
synthétiques et vérifie qu'elles sont retrouvées sans fausse alerte. **Sur vos données réelles, personne ne connaît
la vérité** : relisez à la main les plus gros événements (`GET /api/v1/anomalies`) et réglez `Z_THRESHOLD` en
conséquence avant de présenter des taux de détection.

## 8. Limites à mentionner dans le rapport

- Une seule année de données : l'apprentissage des saisons est limité, et les premiers mois (entraînement minimal)
  ne sont pas prévus.
- Les jours fériés et fermetures exceptionnelles ne sont pas modélisés : ils peuvent être signalés comme anomalies.
- Un changement durable de comportement n'est signalé qu'à son début : le modèle s'y adapte ensuite via l'historique.
- La météo utilisée est la météo observée (prévision parfaite) ; les prévisions réelles seraient moins précises.
- Les prévisions stockées sont des **rétro-prévisions** (backtest) : le jeu de données s'arrête fin 2016.
- Les économies sont des estimations sous hypothèses (cf. `docs/kpi_dictionary.md`), jamais des mesures.
