# Modèle de données

Livrable semaine 2 : modèle conceptuel et logique. DDL de référence : [`sql/schema.sql`](../sql/schema.sql).
Périmètre : compteur électrique (`meter = 0`) d'un sous-ensemble de bâtiments ASHRAE.

## 1. Modèle conceptuel

- Un **site** regroupe plusieurs **bâtiments** et possède une série d'**observations météo** horaires.
- Un **bâtiment** possède une série de **mesures de consommation** horaires.

## 2. Modèle logique (diagramme entité-association)

```mermaid
erDiagram
    buildings ||--o{ electricity_consumption : "mesure"
    buildings }o..o{ weather : "même site_id (lien logique)"

    buildings {
        int building_id PK
        smallint site_id
        varchar primary_use
        int square_feet
        smallint year_built "nullable"
        smallint floor_count "nullable"
    }
    electricity_consumption {
        int building_id PK, FK
        timestamp timestamp PK
        double meter_reading "kWh, >= 0"
        boolean is_imputed
    }
    weather {
        smallint site_id PK
        timestamp timestamp PK
        double air_temperature
        double cloud_coverage
        double dew_temperature
        double precip_depth_1_hr
        double sea_level_pressure
        double wind_direction
        double wind_speed
    }
```

## 3. Dictionnaire des tables

### `buildings` (source : `building_metadata.csv`)

| Colonne | Type | Null | Description |
|---|---|---|---|
| `building_id` | INTEGER, PK | non | Identifiant du bâtiment |
| `site_id` | SMALLINT | non | Site (campus) auquel appartient le bâtiment |
| `primary_use` | VARCHAR(50) | non | Usage principal (Education, Office, ...) |
| `square_feet` | INTEGER, > 0 | non | Surface en pieds carrés |
| `year_built` | SMALLINT | oui | Année de construction (très incomplète, non imputée) |
| `floor_count` | SMALLINT | oui | Nombre d'étages (très incomplet, non imputé) |

### `electricity_consumption` (source : `train.csv`, `meter = 0`)

| Colonne | Type | Null | Description |
|---|---|---|---|
| `building_id` | INTEGER, PK, FK | non | Référence `buildings` |
| `timestamp` | TIMESTAMP, PK | non | Heure de la mesure (heure locale, sans fuseau) |
| `meter_reading` | DOUBLE, >= 0 | non | Consommation sur l'heure, en **kWh** |
| `is_imputed` | BOOLEAN | non | `TRUE` si la valeur a été comblée par interpolation |

### `weather` (source : `weather_train.csv`)

| Colonne | Type | Null | Description |
|---|---|---|---|
| `site_id` | SMALLINT, PK | non | Site |
| `timestamp` | TIMESTAMP, PK | non | Heure de l'observation |
| `air_temperature` | DOUBLE | oui | Température de l'air (°C) |
| `cloud_coverage` | DOUBLE | oui | Couverture nuageuse (octas) |
| `dew_temperature` | DOUBLE | oui | Point de rosée (°C) |
| `precip_depth_1_hr` | DOUBLE | oui | Précipitations sur 1 h (mm) |
| `sea_level_pressure` | DOUBLE | oui | Pression au niveau de la mer (mbar) |
| `wind_direction` | DOUBLE | oui | Direction du vent (degrés) |
| `wind_speed` | DOUBLE | oui | Vitesse du vent (m/s) |

## 4. Choix de conception

| Choix | Raison |
|---|---|
| Pas de table `sites` | Le jeu de données ne fournit aucun attribut de site hormis son identifiant ; une table à une seule colonne n'apporterait rien. À ajouter si l'on enrichit les sites (fuseau, localisation). |
| Pas de colonne `meter` | Le périmètre est limité à l'électricité. Étendre à d'autres compteurs demandera d'ajouter cette colonne à la clé primaire. |
| Clé primaire `(building_id, timestamp)` | Garantit l'unicité des mesures et sert d'index pour les requêtes « un bâtiment sur une période ». |
| Index sur `timestamp`, `site_id`, `primary_use` | Filtres fréquents de l'API. |
| Heures manquantes **non stockées** | Une ligne absente = donnée manquante (trou trop long pour être interpolé). `is_imputed` distingue les valeurs comblées des valeurs mesurées. |
| `TIMESTAMP` sans fuseau | Le jeu de données ne précise pas de fuseau ; on conserve les heures locales telles que fournies. |
| `NOT NULL` + `CHECK (meter_reading >= 0)` | La base refuse les mesures négatives : les contrôles de qualité sont aussi appliqués côté base. |
| Rechargement par `TRUNCATE` + `COPY` en une transaction | Pipeline idempotent : tout ou rien. |

## 5. Tables prévues (semaines 4-5)

À créer quand les modules correspondants existeront (non présentes dans `schema.sql` pour l'instant) :

- `forecasts(building_id, timestamp, model_name, predicted_kwh)` : prévisions des modèles ;
- `anomalies(building_id, timestamp, score, method, severity)` : consommations inhabituelles ;
- `model_metrics(model_name, building_scope, mae, rmse, mape, trained_at)` : évaluation des modèles.
