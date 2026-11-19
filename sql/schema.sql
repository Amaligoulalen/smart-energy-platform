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
