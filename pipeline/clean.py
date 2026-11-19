"""Step 2 - CLEAN: pure functions (no I/O) so they are easy to unit-test.

Rules are documented in docs/preparation_strategy.md.
"""
import numpy as np
import pandas as pd

from pipeline.params import (
    KBTU_TO_KWH,
    MAX_GAP_HOURS,
    MAX_ZERO_RUN_HOURS,
    SITE0_ID,
)

WEATHER_COLUMNS = [
    "air_temperature",
    "cloud_coverage",
    "dew_temperature",
    "precip_depth_1_hr",
    "sea_level_pressure",
    "wind_direction",
    "wind_speed",
]


# ---------------------------------------------------------------- helpers
def run_lengths(mask: np.ndarray) -> np.ndarray:
    """For each element, length of the run of consecutive True it belongs to
    (0 where the element is False).

    >>> run_lengths(np.array([False, True, True, False, True])).tolist()
    [0, 2, 2, 0, 1]
    """
    mask = np.asarray(mask, dtype=bool)
    out = np.zeros(mask.size, dtype=np.int64)
    if not mask.any():
        return out
    padded = np.concatenate(([False], mask, [False]))
    changes = np.flatnonzero(padded[1:] != padded[:-1])
    for start, end in zip(changes[::2], changes[1::2]):
        out[start:end] = end - start
    return out


def zero_run_lengths(values: np.ndarray) -> np.ndarray:
    """Run length of consecutive exact zeros (NaN is not a zero)."""
    return run_lengths(np.asarray(values, dtype=float) == 0)


# -------------------------------------------------------------- buildings
def clean_buildings(df: pd.DataFrame) -> pd.DataFrame:
    out = df.drop_duplicates(subset="building_id", keep="first").copy()
    out["primary_use"] = out["primary_use"].astype(str).str.strip()
    out = out[out["square_feet"] > 0]
    for col in ("building_id", "site_id", "square_feet"):
        out[col] = out[col].astype("int64")
    # year_built and floor_count are largely missing: kept as NULL, NOT imputed.
    for col in ("year_built", "floor_count"):
        out[col] = out[col].astype("Int64")
    return out.sort_values("building_id").reset_index(drop=True)


# ------------------------------------------------------------ electricity
def convert_site0_units(
    elec: pd.DataFrame, buildings: pd.DataFrame, factor: float = KBTU_TO_KWH, site_id: int = SITE0_ID
) -> tuple[pd.DataFrame, int]:
    """Convert site-0 readings from kBTU to kWh. Returns (frame, n_rows_converted)."""
    site_of = buildings.set_index("building_id")["site_id"]
    is_site0 = (elec["building_id"].map(site_of) == site_id).to_numpy()
    out = elec.copy()
    out["meter_reading"] = np.where(is_site0, out["meter_reading"] * factor, out["meter_reading"])
    return out, int(is_site0.sum())


def _wide_to_long(frame: pd.DataFrame, value_name: str) -> pd.DataFrame:
    out = frame.copy()
    out.index.name = "timestamp"
    out.columns.name = "building_id"
    return out.reset_index().melt(id_vars="timestamp", value_name=value_name)


def clean_electricity(
    elec: pd.DataFrame,
    max_gap_hours: int = MAX_GAP_HOURS,
    max_zero_run_hours: int = MAX_ZERO_RUN_HOURS,
) -> tuple[pd.DataFrame, dict]:
    """Clean hourly readings. Returns (clean_frame, stats).

    1. drop duplicated (building_id, timestamp)
    2. negative readings -> missing
    3. streaks of zeros longer than `max_zero_run_hours` -> missing (sensor/meter off)
    4. gaps of at most `max_gap_hours` -> linear interpolation, flagged is_imputed
    5. longer gaps stay missing (rows are simply not stored)
    Outliers/peaks are NOT removed: they are what the anomaly detection looks for.
    """
    stats: dict = {"rows_in": int(len(elec))}
    df = elec[["building_id", "timestamp", "meter_reading"]].copy()
    df["timestamp"] = pd.to_datetime(df["timestamp"])

    before = len(df)
    df = df.drop_duplicates(subset=["building_id", "timestamp"], keep="first")
    stats["duplicates_removed"] = int(before - len(df))

    negative = df["meter_reading"] < 0
    stats["negative_set_missing"] = int(negative.sum())
    df.loc[negative, "meter_reading"] = np.nan

    full_index = pd.date_range(df["timestamp"].min().floor("h"), df["timestamp"].max().floor("h"), freq="h")
    wide = (
        df.pivot(index="timestamp", columns="building_id", values="meter_reading")
        .reindex(full_index)
        .astype("float64")
    )

    zero_masked = 0
    for col in wide.columns:
        values = wide[col].to_numpy()
        long_zero = zero_run_lengths(values) > max_zero_run_hours
        if long_zero.any():
            zero_masked += int(long_zero.sum())
            values = values.copy()
            values[long_zero] = np.nan
            wide[col] = values
    stats["zero_streak_set_missing"] = zero_masked

    # Interpolate inside the series, then re-mask the gaps that were too long
    # (pandas' `limit` would fill the first hours of a long gap, which we don't want).
    filled = wide.interpolate(method="linear", limit_area="inside")
    for col in wide.columns:
        gap = run_lengths(wide[col].isna().to_numpy())
        too_long = gap > max_gap_hours
        if too_long.any():
            values = filled[col].to_numpy().copy()
            values[too_long] = np.nan
            filled[col] = values
    imputed = filled.notna() & wide.isna()

    long = _wide_to_long(filled, "meter_reading")
    long["is_imputed"] = _wide_to_long(imputed, "is_imputed")["is_imputed"].to_numpy()
    long = long.dropna(subset=["meter_reading"])
    long["building_id"] = long["building_id"].astype("int64")
    long["meter_reading"] = long["meter_reading"].round(4)
    long["is_imputed"] = long["is_imputed"].astype(bool)
    long = long.sort_values(["building_id", "timestamp"]).reset_index(drop=True)

    stats["imputed_rows"] = int(long["is_imputed"].sum())
    stats["rows_out"] = int(len(long))
    stats["hours_in_grid"] = int(len(full_index))
    stats["missing_hours_remaining"] = int(wide.shape[1] * len(full_index) - len(long))
    return long, stats


# ---------------------------------------------------------------- weather
def clean_weather(weather: pd.DataFrame, max_gap_hours: int = MAX_GAP_HOURS) -> tuple[pd.DataFrame, dict]:
    """Per site: drop duplicates, fix impossible values, interpolate short gaps."""
    stats: dict = {"rows_in": int(len(weather))}
    df = weather.copy()
    df["timestamp"] = pd.to_datetime(df["timestamp"])

    before = len(df)
    df = df.drop_duplicates(subset=["site_id", "timestamp"], keep="first")
    stats["duplicates_removed"] = int(before - len(df))

    negative_precip = df["precip_depth_1_hr"] < 0
    stats["negative_precip_set_zero"] = int(negative_precip.sum())
    df.loc[negative_precip, "precip_depth_1_hr"] = 0.0

    frames = []
    for site_id, group in df.groupby("site_id"):
        g = group.set_index("timestamp").sort_index()[WEATHER_COLUMNS]
        grid = pd.date_range(g.index.min().floor("h"), g.index.max().floor("h"), freq="h")
        g = g.reindex(grid).astype("float64")
        filled = g.interpolate(method="linear", limit_area="inside")
        for col in WEATHER_COLUMNS:
            gap = run_lengths(g[col].isna().to_numpy())
            too_long = gap > max_gap_hours
            if too_long.any():
                values = filled[col].to_numpy().copy()
                values[too_long] = np.nan
                filled[col] = values
        filled.index.name = "timestamp"
        filled = filled.reset_index()
        filled.insert(0, "site_id", int(site_id))
        frames.append(filled)

    out = pd.concat(frames, ignore_index=True)
    out = out.dropna(subset=WEATHER_COLUMNS, how="all")
    out["site_id"] = out["site_id"].astype("int64")
    stats["rows_out"] = int(len(out))
    stats["missing_pct_after"] = {c: round(float(out[c].isna().mean() * 100), 2) for c in WEATHER_COLUMNS}
    return out.reset_index(drop=True), stats
