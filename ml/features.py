"""Week 4 - build the modelling table: one row per (building, hour).

    python -m ml.features            # builds data/processed/ml/features.parquet

Target       y (kWh) and y_log = log1p(y). All models learn on the log scale, so errors
             are relative and buildings of very different sizes are comparable.
Lag features lag_24/48/168, roll_mean_24/168, roll_std_168 (all on log1p(kWh)) are computed
             on the COMPLETE hourly grid and are at least HORIZON_HOURS old: no leakage.
Weather      the weather of the forecast hour is used as if it were a weather forecast.
"""
import json
import logging

import numpy as np
import pandas as pd

from backend.app.config import PROCESSED_DIR
from ml import params

log = logging.getLogger(__name__)

ML_DIR = PROCESSED_DIR / "ml"
FEATURES_FILE = ML_DIR / "features.parquet"
FEATURES_META = ML_DIR / "features_meta.json"

WEATHER_FEATURES = [
    "air_temperature", "dew_temperature", "cloud_coverage", "precip_depth_1_hr",
    "sea_level_pressure", "wind_speed", "temp_roll_24",
]
NUMERIC_FEATURES = [
    "hour", "day_of_week", "month", "is_weekend", "hour_sin", "hour_cos", "dow_sin", "dow_cos",
    *WEATHER_FEATURES, "cooling_degree", "heating_degree",
    "lag_24", "lag_48", "lag_168", "roll_mean_24", "roll_mean_168", "roll_std_168",
    "log_square_feet", "year_built", "floor_count",
]
CATEGORICAL_FEATURES = ["primary_use"]
FEATURE_COLUMNS = NUMERIC_FEATURES + CATEGORICAL_FEATURES
TARGET = "y_log"


def load_processed(processed_dir=PROCESSED_DIR):
    """Prepared tables written by the ETL (pipeline.run_etl)."""
    needed = ["buildings", "weather", "electricity_consumption"]
    for name in needed:
        if not (processed_dir / f"{name}.parquet").exists():
            raise FileNotFoundError(
                f"{processed_dir / (name + '.parquet')} not found. Run `python -m pipeline.run_etl` first."
            )
    return tuple(pd.read_parquet(processed_dir / f"{n}.parquet") for n in needed)


def _flatten(frame: pd.DataFrame) -> np.ndarray:
    """Wide (time x building) -> 1-D, building after building (column-major)."""
    return frame.to_numpy(dtype="float64").ravel(order="F")


def build_features(
    buildings: pd.DataFrame, weather: pd.DataFrame, consumption: pd.DataFrame,
    future_hours: int = 0,
) -> pd.DataFrame:
    last_reading = consumption["timestamp"].max().floor("h")
    grid = pd.date_range(
        consumption["timestamp"].min().floor("h"), last_reading + pd.Timedelta(hours=future_hours), freq="h",
    )

    wide = consumption.pivot(index="timestamp", columns="building_id", values="meter_reading").reindex(grid)
    imputed = (
        consumption.assign(flag=consumption["is_imputed"].astype(float))
        .pivot(index="timestamp", columns="building_id", values="flag")
        .reindex(grid)
        .fillna(0.0)
    )
    log_wide = np.log1p(wide)

    # ---- lag and rolling features, computed on the complete hourly grid
    h = params.HORIZON_HOURS
    feats = {f"lag_{lag}": log_wide.shift(lag) for lag in params.LAGS_HOURS}
    shifted = log_wide.shift(h)
    for win in params.ROLLING_WINDOWS_HOURS:
        feats[f"roll_mean_{win}"] = shifted.rolling(win, min_periods=win // 2).mean()
    feats["roll_std_168"] = shifted.rolling(168, min_periods=84).std()

    n_t, n_b = wide.shape
    long = pd.DataFrame(
        {
            "building_id": np.repeat(wide.columns.to_numpy(), n_t).astype("int32"),
            "timestamp": np.tile(grid.to_numpy(), n_b),
            "y": _flatten(wide),
            "y_is_imputed": _flatten(imputed) > 0.5,
        }
    )
    for name, frame in feats.items():
        long[name] = _flatten(frame)
    long = long[long["y"].notna() | (long["timestamp"] > last_reading)].copy()
    long["y_log"] = np.log1p(long["y"])

    # ---- static building attributes
    static = buildings[["building_id", "site_id", "primary_use", "square_feet", "year_built", "floor_count"]].copy()
    static["log_square_feet"] = np.log(static["square_feet"].astype(float))
    for col in ("year_built", "floor_count"):
        static[col] = static[col].astype("float64")
    long = long.merge(static.drop(columns="square_feet"), on="building_id", how="left")

    # ---- weather of the same site and hour (+ 24 h rolling mean of the temperature)
    parts = []
    for site_id, g in weather.groupby("site_id"):
        g = g.set_index("timestamp").sort_index().reindex(grid)
        g["temp_roll_24"] = g["air_temperature"].rolling(24, min_periods=12).mean()
        g["site_id"] = int(site_id)
        parts.append(g.reset_index(names="timestamp")[["site_id", "timestamp", *WEATHER_FEATURES]])
    if parts:
        long = long.merge(pd.concat(parts, ignore_index=True), on=["site_id", "timestamp"], how="left")
    else:
        long = long.assign(**dict.fromkeys(WEATHER_FEATURES, np.nan))

    # ---- calendar and degree features
    ts = long["timestamp"]
    long["hour"] = ts.dt.hour
    long["day_of_week"] = ts.dt.day_of_week
    long["month"] = ts.dt.month
    long["is_weekend"] = (long["day_of_week"] >= 5).astype(int)
    long["hour_sin"] = np.sin(2 * np.pi * long["hour"] / 24)
    long["hour_cos"] = np.cos(2 * np.pi * long["hour"] / 24)
    long["dow_sin"] = np.sin(2 * np.pi * long["day_of_week"] / 7)
    long["dow_cos"] = np.cos(2 * np.pi * long["day_of_week"] / 7)
    t = long["air_temperature"]
    long["cooling_degree"] = (t - params.BALANCE_TEMPERATURE_C).clip(lower=0)
    long["heating_degree"] = (params.BALANCE_TEMPERATURE_C - t).clip(lower=0)

    long["primary_use"] = pd.Categorical(long["primary_use"], categories=sorted(buildings["primary_use"].unique()))
    for col in NUMERIC_FEATURES:
        long[col] = long[col].astype("float32")

    cols = ["building_id", "timestamp", "site_id", "y", "y_log", "y_is_imputed", *FEATURE_COLUMNS]
    return long[cols].sort_values(["building_id", "timestamp"]).reset_index(drop=True)


def _signature() -> dict:
    return {
        "horizon": params.HORIZON_HOURS, "lags": list(params.LAGS_HOURS),
        "windows": list(params.ROLLING_WINDOWS_HOURS), "balance": params.BALANCE_TEMPERATURE_C,
        "columns": FEATURE_COLUMNS,
    }


def load_feature_table(rebuild: bool = False) -> pd.DataFrame:
    """Read the cached feature table, or (re)build it when missing, outdated or when
    the feature parameters changed."""
    sources = [PROCESSED_DIR / f"{n}.parquet" for n in ("buildings", "weather", "electricity_consumption")]
    fresh = (
        FEATURES_FILE.exists()
        and FEATURES_META.exists()
        and json.loads(FEATURES_META.read_text()) == _signature()
        and all(FEATURES_FILE.stat().st_mtime >= s.stat().st_mtime for s in sources if s.exists())
    )
    if fresh and not rebuild:
        log.info("Reading cached feature table")
        return pd.read_parquet(FEATURES_FILE)

    log.info("Building the feature table")
    df = build_features(*load_processed())
    ML_DIR.mkdir(parents=True, exist_ok=True)
    df.to_parquet(FEATURES_FILE, index=False)
    FEATURES_META.write_text(json.dumps(_signature()), encoding="utf-8")
    return df


def eval_mask(df: pd.DataFrame) -> pd.Series:
    """Rows used to compare models: a really measured target and the lags the
    seasonal-naive baselines need, so that every model is judged on the same rows."""
    return (~df["y_is_imputed"]) & df["lag_24"].notna() & df["lag_168"].notna()


def split_holdout(df: pd.DataFrame, holdout_start: str = params.HOLDOUT_START):
    cut = pd.Timestamp(holdout_start)
    return df[df["timestamp"] < cut], df[df["timestamp"] >= cut]


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    table = load_feature_table(rebuild=True)
    print(f"\nFeature table: {len(table):,} rows, {table['building_id'].nunique()} buildings, "
          f"{table['timestamp'].min()} -> {table['timestamp'].max()}")
    print(f"Saved: {FEATURES_FILE}\n\nMissing values (% per feature):")
    print((table[FEATURE_COLUMNS].isna().mean() * 100).round(1).sort_values(ascending=False).head(12).to_string())
