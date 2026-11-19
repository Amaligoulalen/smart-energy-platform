# Stratégie de préparation des données

Livrable semaine 2. Tous les paramètres ci-dessous sont dans [`pipeline/params.py`](../pipeline/params.py) :
les modifier là, puis relancer le pipeline. Les valeurs par défaut sont des **propositions** à valider après
lecture du [rapport d'exploration](eda_report.md).

## 1. Périmètre

- Compteur électrique uniquement (`meter = 0`), conformément au cahier des charges.
- Sous-ensemble de bâtiments choisi par des règles de qualité puis un tirage stratifié (section 2).
- Données de 2016, horaires.

## 2. Sélection des bâtiments

`python -m exploration.select_buildings` calcule des indicateurs par bâtiment
(`data/interim/building_quality.csv`) puis applique les règles suivantes.

| Règle | Paramètre | Valeur par défaut | Pourquoi |
|---|---|---|---|
| Couverture horaire | `MIN_COVERAGE` | ≥ 95 % des heures | Éviter les séries trop lacunaires pour la prévision |
| Part de zéros | `MAX_ZERO_RATIO` | ≤ 5 % | Un bâtiment qui consomme 0 kWh souvent a un compteur défaillant |
| Série de zéros | `MAX_ZERO_RUN_HOURS` | ≤ 24 h consécutives | Écarter les périodes où le compteur est éteint ou en panne |
| Valeurs négatives | | aucune | Non physique pour un compteur de consommation |
| Série constante | | écart-type > 0 | Compteur figé |

**Échantillonnage** : parmi les bâtiments éligibles, au plus `--per-use` (5 par défaut) bâtiments tirés au hasard
par type d'usage, plafonné à `--max-buildings` (80). Pourquoi stratifier : tous les usages sont représentés
(la comparaison entre types d'usage reste possible) au lieu d'obtenir surtout des établissements d'enseignement.
La graine (`--seed 42`) est fixe, et `selected_buildings.csv` est versionné : tout le monde travaille sur le même
échantillon.

**Conséquence assumée** : écarter les bâtiments à longues séries de zéros exclut des bâtiments réellement fermés
longtemps (ex. fermeture estivale) ; l'échantillon est donc un peu biaisé vers les bâtiments en fonctionnement continu.

## 3. Règles de nettoyage (ETL)

Implémentées dans [`pipeline/clean.py`](../pipeline/clean.py) et testées dans `tests/test_clean.py`.

### Consommation

| # | Règle | Paramètre | Justification |
|---|---|---|---|
| 1 | Doublons `(building_id, timestamp)` supprimés (le premier est conservé) | | Clé primaire de la base |
| 2 | Lectures négatives → manquantes | | Non physique |
| 3 | Séries de zéros plus longues que `MAX_ZERO_RUN_HOURS` → manquantes | 24 h | Panne de compteur, pas une vraie consommation nulle |
| 4 | Trous d'au plus `MAX_GAP_HOURS` → interpolation linéaire, `is_imputed = TRUE` | 6 h | Un trou court se comble sans fausser le profil |
| 5 | Trous plus longs → laissés **entièrement** manquants (lignes non stockées) | | Ne pas inventer plusieurs heures de données |
| 6 | Pas d'extrapolation aux extrémités de la série | | |
| 7 | Site 0 : conversion kBTU → kWh (× 0,293071) | `CONVERT_SITE0_TO_KWH` | La documentation du Building Data Genome Project 2 indique que l'électricité du site 0 est en kBTU. **À valider** sur les données (comparer les niveaux de consommation du site 0 aux autres sites). |

### Météo

| # | Règle | Justification |
|---|---|---|
| 1 | Doublons `(site_id, timestamp)` supprimés | Clé primaire |
| 2 | Précipitations négatives → 0 | Valeur non physique |
| 3 | Grille horaire complète par site ; trous d'au plus 6 h interpolés linéairement ; trous plus longs conservés manquants | Même logique que la consommation |
| 4 | Lignes entièrement vides supprimées | Aucune information |
| 5 | `cloud_coverage` et `precip_depth_1_hr` souvent manquantes : **laissées NULL**, pas d'imputation lourde | Éviter d'inventer des données ; le choix éventuel d'une imputation se fait en semaine 4 selon l'utilité pour le modèle |

### Bâtiments

Doublons supprimés, espaces retirés de `primary_use`, surfaces ≤ 0 écartées. `year_built` et `floor_count` restent
NULL quand ils sont manquants : les imputer produirait des valeurs inventées.

## 4. Ce qui n'est volontairement PAS fait

- **Pas de suppression des valeurs aberrantes ni des pics** : ce sont précisément les comportements inhabituels
  que la détection d'anomalies (semaine 5) doit repérer.
- **Pas de variables dérivées** (heure, jour de semaine, lags, moyennes glissantes…) : c'est la semaine 4
  (`ml/features.py`).
- **Pas de normalisation** : dépend du modèle choisi.

## 5. Alignement des timestamps météo

Les timestamps météo peuvent ne pas être dans le même fuseau que ceux des compteurs. Le rapport d'exploration
(section 6) calcule pour chaque site l'heure du pic de température moyen (attendu vers 14 h locale) et propose,
pour les sites dont le pic tombe hors de 12 h – 17 h, un dictionnaire `WEATHER_TIME_OFFSETS = {site_id: décalage_en_heures}`.
Heuristique décrite dans des tutoriels sur ce jeu de données ; elle est **vide par défaut** :
l'équipe décide après lecture du rapport. Le pipeline décale alors les timestamps météo de `-décalage` heures.

## 6. Reproduire la préparation

```bash
python -m exploration.explore             # rapport + figures
python -m exploration.select_buildings    # échantillon
python -m pipeline.init_db --reset        # (re)crée les tables
python -m pipeline.run_etl                # nettoie et charge
```

`data/processed/etl_report.json` consigne les compteurs de chaque étape (doublons retirés, lectures négatives,
valeurs interpolées, heures manquantes restantes, lignes chargées) : à citer dans le rapport technique.

## 7. Limites

- Aucune règle n'est calibrée de façon automatique : les seuils (95 %, 5 %, 24 h, 6 h) sont des choix raisonnables
  à discuter avec l'encadrant ; ils se modifient en un endroit (`pipeline/params.py`).
- L'interpolation linéaire des directions du vent est approximative autour de 0°/360° (effet limité : trous ≤ 6 h).
- Les économies d'énergie ne sont jamais « mesurées » : elles ne pourront être qu'estimées avec des hypothèses
  explicites (cf. cahier des charges).
