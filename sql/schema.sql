-- =====================================================================
-- Smart Energy Platform - PostgreSQL schema (reference DDL)
-- Scope: electricity meter (meter = 0) of a subset of ASHRAE buildings.
-- Timestamps are naive local timestamps (TIMESTAMP WITHOUT TIME ZONE).
-- Applied by:  python -m pipeline.init_db   (add --reset to recreate)
-- =====================================================================

CREATE TABLE IF NOT EXISTS buildings (
    building_id  INTEGER      PRIMARY KEY,
    site_id      SMALLINT     NOT NULL,
    primary_use  VARCHAR(50)  NOT NULL,
    square_feet  INTEGER      NOT NULL CHECK (square_feet > 0),
    year_built   SMALLINT,                 -- many missing values in the source
    floor_count  SMALLINT                  -- many missing values in the source
);
CREATE INDEX IF NOT EXISTS idx_buildings_site        ON buildings (site_id);
CREATE INDEX IF NOT EXISTS idx_buildings_primary_use ON buildings (primary_use);

CREATE TABLE IF NOT EXISTS weather (
    site_id             SMALLINT   NOT NULL,
    "timestamp"         TIMESTAMP  NOT NULL,
    air_temperature     DOUBLE PRECISION,  -- degrees Celsius
    cloud_coverage      DOUBLE PRECISION,  -- oktas
    dew_temperature     DOUBLE PRECISION,  -- degrees Celsius
    precip_depth_1_hr   DOUBLE PRECISION,  -- mm
    sea_level_pressure  DOUBLE PRECISION,  -- millibar
    wind_direction      DOUBLE PRECISION,  -- degrees
    wind_speed          DOUBLE PRECISION,  -- m/s
    PRIMARY KEY (site_id, "timestamp")
);

CREATE TABLE IF NOT EXISTS electricity_consumption (
    building_id    INTEGER           NOT NULL
                   REFERENCES buildings (building_id) ON DELETE CASCADE,
    "timestamp"    TIMESTAMP         NOT NULL,
    meter_reading  DOUBLE PRECISION  NOT NULL CHECK (meter_reading >= 0),  -- kWh
    is_imputed     BOOLEAN           NOT NULL DEFAULT FALSE,  -- TRUE = filled by interpolation
    PRIMARY KEY (building_id, "timestamp")
);
CREATE INDEX IF NOT EXISTS idx_consumption_timestamp ON electricity_consumption ("timestamp");

-- =====================================================================
-- Machine Learning outputs (weeks 4-5). Derived data: emptied whenever
-- the ETL reloads the buildings (see pipeline/load.py).
-- Filled by:  python -m ml.train   and   python -m ml.anomaly_detection
-- =====================================================================

-- Out-of-sample hourly forecasts (walk-forward backtest) next to the real consumption.
CREATE TABLE IF NOT EXISTS forecasts (
    building_id    INTEGER           NOT NULL
                   REFERENCES buildings (building_id) ON DELETE CASCADE,
    "timestamp"    TIMESTAMP         NOT NULL,
    model_name     VARCHAR(50)       NOT NULL,
    actual_kwh     DOUBLE PRECISION  NOT NULL,
    predicted_kwh  DOUBLE PRECISION  NOT NULL,
    z_score        DOUBLE PRECISION,           -- robust z-score of the log-residual (> 0: above forecast)
    PRIMARY KEY (building_id, "timestamp")
);

-- One row per unusual-consumption EVENT (consecutive abnormal hours merged).
CREATE TABLE IF NOT EXISTS anomalies (
    anomaly_id         SERIAL            PRIMARY KEY,
    building_id        INTEGER           NOT NULL
                       REFERENCES buildings (building_id) ON DELETE CASCADE,
    start_time         TIMESTAMP         NOT NULL,
    end_time           TIMESTAMP         NOT NULL,
    peak_time          TIMESTAMP         NOT NULL,
    duration_hours     INTEGER           NOT NULL,
    direction          VARCHAR(4)        NOT NULL CHECK (direction IN ('high', 'low')),
    severity           VARCHAR(6)        NOT NULL CHECK (severity IN ('low', 'medium', 'high')),
    peak_z             DOUBLE PRECISION  NOT NULL,   -- largest |z-score| of the event
    deviation_pct      DOUBLE PRECISION  NOT NULL,   -- actual vs forecast over the event
    excess_kwh         DOUBLE PRECISION  NOT NULL,   -- actual - forecast (negative if below)
    iforest_confirmed  BOOLEAN           NOT NULL,   -- second opinion of Isolation Forest
    likely_echo        BOOLEAN           NOT NULL DEFAULT FALSE,  -- shadow of an earlier event (lagged features)
    method             VARCHAR(50)       NOT NULL,
    explanation        TEXT              NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_anomalies_building_start ON anomalies (building_id, start_time);
CREATE INDEX IF NOT EXISTS idx_anomalies_severity       ON anomalies (severity);

-- Evaluation of the models: model comparison, monthly backtest, per-building accuracy.
CREATE TABLE IF NOT EXISTS model_metrics (
    metric_id    SERIAL            PRIMARY KEY,
    run_at       TIMESTAMP         NOT NULL,
    model_name   VARCHAR(50)       NOT NULL,
    split        VARCHAR(20)       NOT NULL CHECK (split IN ('holdout', 'walk_forward', 'building')),
    period       VARCHAR(20),                        -- e.g. '2016-10' (monthly rows), NULL otherwise
    building_id  INTEGER           REFERENCES buildings (building_id) ON DELETE CASCADE,
    n_obs        INTEGER           NOT NULL,
    mae          DOUBLE PRECISION,                   -- kWh
    rmse         DOUBLE PRECISION,                   -- kWh
    mape         DOUBLE PRECISION,                   -- %
    wape         DOUBLE PRECISION,                   -- %
    cv_rmse      DOUBLE PRECISION,                   -- % (ASHRAE Guideline 14: hourly <= 30)
    nmbe         DOUBLE PRECISION,                   -- % (ASHRAE Guideline 14: hourly +/- 10)
    is_selected  BOOLEAN           NOT NULL DEFAULT FALSE
);
