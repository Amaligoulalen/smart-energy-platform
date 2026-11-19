# Rapport d'exploration initiale : ASHRAE Great Energy Predictor III (électricité)

*Généré automatiquement le 2026-11-19 10:21 par `python -m exploration.explore`.*


## 1. Inventaire des données

**train.csv : répartition des lignes par type de compteur** (justifie le périmètre `meter = 0`).

| compteur     |   code |     lignes |   part (%) |
|:-------------|-------:|-----------:|-----------:|
| electricity  |      0 | 12,060,910 |      59.66 |
| chilledwater |      1 |  4,182,440 |      20.69 |
| steam        |      2 |  2,708,713 |      13.40 |
| hotwater     |      3 |  1,264,037 |       6.25 |

| fichier               |     lignes |   colonnes |
|:----------------------|-----------:|-----------:|
| building_metadata.csv |      1,449 |          6 |
| weather_train.csv     |    139,773 |          9 |
| train.csv (meter = 0) | 12,060,910 |          3 |

Période couverte (électricité) : **2016-01-01 00:00:00 → 2016-12-31 23:00:00**, **1413 bâtiments** avec compteur électrique, **16 sites**, **16 types d'usage**.


## 2. Qualité des données


### 2.1 Valeurs manquantes

**building_metadata.csv**

|             |   manquant (%) |
|:------------|---------------:|
| year_built  |          53.42 |
| floor_count |          75.50 |

**weather_train.csv**

|                    |   manquant (%) |
|:-------------------|---------------:|
| air_temperature    |           0.04 |
| cloud_coverage     |          49.49 |
| dew_temperature    |           0.08 |
| precip_depth_1_hr  |          35.98 |
| sea_level_pressure |           7.60 |
| wind_direction     |           4.48 |
| wind_speed         |           0.22 |

![Pourcentage de valeurs manquantes](figures/fig_missing_values.png)

*Pourcentage de valeurs manquantes*


### 2.2 Doublons

| contrôle                                        |   doublons |
|:------------------------------------------------|-----------:|
| building_metadata : building_id dupliqué        |          0 |
| weather : (site_id, timestamp) dupliqué         |          0 |
| electricity : (building_id, timestamp) dupliqué |          0 |


### 2.3 Couverture temporelle (électricité)

Grille horaire attendue : 8784 heures × 1413 bâtiments = 12,411,792 lignes ; observées : 12,060,910 ; heures manquantes : **2.83 %**.

|       |   couverture par bâtiment |
|:------|--------------------------:|
| count |                   1413.00 |
| mean  |                      0.97 |
| std   |                      0.09 |
| min   |                      0.05 |
| 25%   |                      1.00 |
| 50%   |                      1.00 |
| 75%   |                      1.00 |
| max   |                      1.00 |


### 2.4 Zéros, valeurs négatives et séries nulles

Lectures égales à 0 : **530,169** (4.40 %) ; lectures négatives : **0**.

Bâtiments avec une série de zéros de plus de 24 h : **357 / 1413**.

![Part de lectures nulles par site et par mois](figures/fig_zero_share_site_month.png)

*Part de lectures nulles par site et par mois*


### 2.5 Qualité par site

| site_id   |   batiments |   couverture_mediane |   part_zeros_moyenne |   batiments_serie_zeros |
|:----------|------------:|---------------------:|---------------------:|------------------------:|
| 0         |         105 |                1.000 |                0.384 |                     105 |
| 1         |          51 |                1.000 |                0.000 |                       0 |
| 2         |         135 |                1.000 |                0.008 |                      10 |
| 3         |         274 |                1.000 |                0.001 |                       5 |
| 4         |          91 |                1.000 |                0.008 |                       2 |
| 5         |          89 |                1.000 |                0.010 |                       6 |
| 6         |          36 |                0.999 |                0.000 |                       0 |
| 7         |          12 |                1.000 |                0.121 |                       3 |
| 8         |          70 |                0.930 |                0.046 |                      10 |
| 9         |         122 |                0.998 |                0.042 |                     120 |
| 10        |          30 |                0.985 |                0.002 |                       1 |
| 11        |           5 |                0.990 |                0.000 |                       0 |
| 12        |          36 |                1.000 |                0.004 |                       2 |
| 13        |         141 |                1.000 |                0.016 |                      16 |
| 14        |         102 |                1.000 |                0.045 |                      74 |
| 15        |         114 |                0.851 |                0.015 |                       3 |

![Couverture et séries de zéros par bâtiment](figures/fig_coverage_zero_runs.png)

*Couverture et séries de zéros par bâtiment*


## 3. Distributions


### 3.1 Consommation électrique (kWh)

|       |   meter_reading (kWh) |
|:------|----------------------:|
| count |         12,060,910.00 |
| mean  |                170.83 |
| std   |                380.83 |
| min   |                  0.00 |
| 1%    |                  0.00 |
| 5%    |                  0.24 |
| 25%   |                 19.50 |
| 50%   |                 62.83 |
| 75%   |                170.07 |
| 95%   |                647.41 |
| 99%   |              1,629.61 |
| max   |             79,769.00 |

La distribution est très asymétrique (queue à droite) : une échelle logarithmique est nécessaire pour la visualiser. Les unités du site 0 (kBTU) faussent les comparaisons entre sites tant qu'elles ne sont pas converties.

![Distribution des consommations](figures/fig_reading_distribution.png)

*Distribution des consommations*


### 3.2 Caractéristiques des bâtiments

![Vue d'ensemble des bâtiments](figures/fig_buildings_overview.png)

*Vue d'ensemble des bâtiments*

| primary_use                   |   bâtiments |
|:------------------------------|------------:|
| Education                     |         549 |
| Office                        |         279 |
| Entertainment/public assembly |         184 |
| Public services               |         156 |
| Lodging/residential           |         147 |
| Other                         |          25 |
| Healthcare                    |          23 |
| Parking                       |          22 |
| Warehouse/storage             |          13 |
| Manufacturing/industrial      |          12 |
| Retail                        |          11 |
| Services                      |          10 |
| Technology/science            |           6 |
| Food sales and service        |           5 |
| Utility                       |           4 |
| Religious worship             |           3 |


### 3.3 Variables météorologiques

|                    |     count |    mean |    std |    min |     25% |     50% |     75% |     max |
|:-------------------|----------:|--------:|-------:|-------:|--------:|--------:|--------:|--------:|
| air_temperature    | 139718.00 |   14.42 |  10.63 | -28.90 |    7.20 |   15.00 |   22.20 |   47.20 |
| cloud_coverage     |  70600.00 |    2.15 |   2.60 |   0.00 |    0.00 |    2.00 |    4.00 |    9.00 |
| dew_temperature    | 139660.00 |    7.35 |   9.79 | -35.00 |    0.60 |    8.30 |   14.40 |   26.10 |
| precip_depth_1_hr  |  89484.00 |    0.98 |   8.46 |  -1.00 |    0.00 |    0.00 |    0.00 |  343.00 |
| sea_level_pressure | 129155.00 | 1016.16 |   7.63 | 968.20 | 1011.80 | 1016.40 | 1020.80 | 1045.50 |
| wind_direction     | 133505.00 |  180.53 | 111.52 |   0.00 |   80.00 |  190.00 |  280.00 |  360.00 |
| wind_speed         | 139469.00 |    3.56 |   2.34 |   0.00 |    2.10 |    3.10 |    5.00 |   19.00 |

![Distributions des variables météo](figures/fig_weather_distributions.png)

*Distributions des variables météo*


## 4. Profils temporels

Les profils sont calculés sur la consommation **relative** (lecture ÷ moyenne du bâtiment, lectures > 0) pour comparer des bâtiments de tailles différentes. 1,0 = consommation moyenne du bâtiment.

![Profils horaire, hebdomadaire et mensuel par type d'usage](figures/fig_temporal_profiles.png)

*Profils horaire, hebdomadaire et mensuel par type d'usage*

![Exemples de séries horaires (3 semaines)](figures/fig_example_series.png)

*Exemples de séries horaires (3 semaines)*


## 5. Lien entre météo et consommation

Pour chaque site : consommation relative moyenne journalière vs température de l'air moyenne journalière.

|   site_id |   jours |   pearson |   spearman |
|----------:|--------:|----------:|-----------:|
|         0 |     366 |     0.042 |      0.284 |
|         1 |     366 |    -0.491 |     -0.496 |
|         2 |     366 |     0.246 |      0.269 |
|         3 |     366 |     0.524 |      0.501 |
|         4 |     366 |     0.124 |      0.040 |
|         5 |     366 |    -0.323 |     -0.374 |
|         6 |     366 |    -0.431 |     -0.433 |
|         7 |     366 |    -0.352 |     -0.367 |
|         8 |     366 |     0.225 |      0.303 |
|         9 |     366 |     0.117 |      0.214 |
|        10 |     366 |    -0.089 |     -0.061 |
|        11 |     366 |     0.759 |      0.722 |
|        12 |     366 |    -0.151 |     -0.212 |
|        13 |     366 |     0.260 |      0.298 |
|        14 |     366 |    -0.088 |     -0.116 |
|        15 |     315 |    -0.272 |     -0.251 |

![Consommation relative vs température, par site](figures/fig_temp_vs_consumption.png)

*Consommation relative vs température, par site*


## 6. Alignement des timestamps météo

Les timestamps météo ne sont pas forcément exprimés dans le même fuseau que ceux des compteurs. Diagnostic : l'heure à laquelle la température moyenne est maximale doit se situer en début d'après-midi (≈ 14 h locale). Un pic très éloigné suggère un décalage UTC / heure locale. C'est une heuristique, à confirmer par l'équipe.

|   site_id |   heure_pic_temperature |   decalage_suggere_h | a_corriger   |
|----------:|------------------------:|---------------------:|:-------------|
|         0 |                      19 |                    5 | True         |
|         1 |                      14 |                    0 | False        |
|         2 |                      23 |                    9 | True         |
|         3 |                      20 |                    6 | True         |
|         4 |                      22 |                    8 | True         |
|         5 |                      14 |                    0 | False        |
|         6 |                      20 |                    6 | True         |
|         7 |                      20 |                    6 | True         |
|         8 |                      19 |                    5 | True         |
|         9 |                      21 |                    7 | True         |
|        10 |                      22 |                    8 | True         |
|        11 |                      20 |                    6 | True         |
|        12 |                      14 |                    0 | False        |
|        13 |                      21 |                    7 | True         |
|        14 |                      20 |                    6 | True         |
|        15 |                      20 |                    6 | True         |

Sites dont le pic est hors de 12 h – 17 h. Dictionnaire à coller dans `pipeline/params.py` :

```python
WEATHER_TIME_OFFSETS = {0: 5, 2: 9, 3: 6, 4: 8, 6: 6, 7: 6, 8: 5, 9: 7, 10: 8, 11: 6, 13: 7, 14: 6, 15: 6}
```


## 7. Constats clés

- Le compteur électrique représente 59.7 % des lignes de `train.csv` (1413 bâtiments).
- Bâtiments : `year_built` manquant à 53 % et `floor_count` à 76 %. Météo : la variable la plus incomplète est `cloud_coverage` (49 % manquant).
- Couverture électrique : 2.83 % d'heures manquantes au total ; couverture médiane par bâtiment 100.0 %.
- 357 bâtiments ont une série de zéros > 24 h, concentrés sur : site 9 (120 bât.), site 0 (105 bât.), site 14 (74 bât.).
- Les profils horaires et hebdomadaires montrent une saisonnalité marquée (cycle jour/nuit, écart semaine/week-end) ; pic horaire moyen à 14 h tous usages confondus.
- Corrélation température/consommation (Pearson) variable selon les sites : de -0.49 à 0.76. Les nuages de points sont rarement linéaires (chauffage et climatisation) : un modèle non linéaire est à privilégier.
- Timestamps météo : 13 site(s) avec un pic de température hors 12 h–17 h (0, 2, 3, 4, 6, 7, 8, 9, 10, 11, 13, 14, 15) : décalage probable à corriger via `WEATHER_TIME_OFFSETS`.


## 8. Décisions de préparation (proposées)

Détail et justification dans `docs/preparation_strategy.md`. Paramètres dans `pipeline/params.py`.

- Périmètre : compteur électrique uniquement (`meter = 0`).
- Bâtiments éligibles : couverture ≥ 95%, zéros ≤ 5%, aucune série de zéros > 24 h, aucune valeur négative, série non constante.
- Échantillon stratifié par type d'usage (`python -m exploration.select_buildings`), graine fixe.
- Trous ≤ 6 h : interpolation linéaire marquée `is_imputed` ; trous plus longs conservés manquants.
- Valeurs aberrantes non supprimées (elles alimenteront la détection d'anomalies, semaine 5).
- Site 0 : conversion kBTU → kWh (d'après la documentation du Building Data Genome Project 2).
- `year_built` et `floor_count` : conservés NULL, non imputés.


## 9. À compléter par l'équipe

*Interprétation des figures, anomalies repérées, questions pour l'encadrant…*


