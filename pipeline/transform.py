"""Step 3 - TRANSFORM: restrict to the selected subset, align, type and validate."""
import logging
from collections.abc import Iterable

import pandas as pd

from pipeline.clean import WEATHER_COLUMNS

log = logging.getLogger(__name__)

BUILDING_COLUMNS = ["building_id", "site_id", "primary_use", "square_feet", "year_built", "floor_count"]
WEATHER_TABLE_COLUMNS = ["site_id", "timestamp", *WEATHER_COLUMNS]
CONSUMPTION_COLUMNS = ["building_id", "timestamp", "meter_reading", "is_imputed"]


class DataQualityError(Exception):
    """Raised when the prepared data would violate the database model."""


def align_weather_timestamps(weather: pd.DataFrame, offsets: dict[int, int]) -> pd.DataFrame:
    """Shift each site's weather timestamps by -offset hours (see params.py)."""
    if not offsets:
        return weather
    out = weather.copy()
    shift = out["site_id"].map(offsets).fillna(0).astype("int64")
    out["timestamp"] = out["timestamp"] - pd.to_timedelta(shift, unit="h")
    log.info("Weather timestamps aligned for sites: %s", sorted(offsets))
    return out


def restrict_to_selection(
    buildings: pd.DataFrame,
    weather: pd.DataFrame,
    electricity: pd.DataFrame,
    selected_ids: Iterable[int],
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    ids = set(selected_ids)
    b = buildings[buildings["building_id"].isin(ids)]
    w = weather[weather["site_id"].isin(set(b["site_id"]))]
    e = electricity[electricity["building_id"].isin(ids)]
    return b, w, e


def finalize(
    buildings: pd.DataFrame, weather: pd.DataFrame, electricity: pd.DataFrame
) -> dict[str, pd.DataFrame]:
    """Order columns / sort rows exactly as the tables expect them."""
    return {
        "buildings": buildings[BUILDING_COLUMNS].sort_values("building_id").reset_index(drop=True),
        "weather": weather[WEATHER_TABLE_COLUMNS].sort_values(["site_id", "timestamp"]).reset_index(drop=True),
        "electricity_consumption": electricity[CONSUMPTION_COLUMNS]
        .sort_values(["building_id", "timestamp"])
        .reset_index(drop=True),
    }


def validate(frames: dict[str, pd.DataFrame]) -> dict:
    """Integrity checks before loading. Raises DataQualityError on a blocking problem."""
    b, w, e = frames["buildings"], frames["weather"], frames["electricity_consumption"]
    problems = []

    if b.empty or e.empty or w.empty:
        problems.append("One of the tables is empty")
    if b["building_id"].duplicated().any():
        problems.append("Duplicated building_id in buildings")
    if e.duplicated(subset=["building_id", "timestamp"]).any():
        problems.append("Duplicated (building_id, timestamp) in consumption")
    if w.duplicated(subset=["site_id", "timestamp"]).any():
        problems.append("Duplicated (site_id, timestamp) in weather")
    if not set(e["building_id"]).issubset(set(b["building_id"])):
        problems.append("Consumption rows reference unknown buildings")
    if (e["meter_reading"] < 0).any():
        problems.append("Negative meter readings remain")
    if not set(b["site_id"]).issubset(set(w["site_id"])):
        problems.append("Some building sites have no weather data")

    if problems:
        raise DataQualityError("; ".join(problems))

    without_data = sorted(set(b["building_id"]) - set(e["building_id"]))
    if without_data:
        log.warning("%d selected buildings have no consumption rows: %s", len(without_data), without_data[:10])

    return {
        "buildings": int(len(b)),
        "sites": int(b["site_id"].nunique()),
        "weather_rows": int(len(w)),
        "consumption_rows": int(len(e)),
        "buildings_without_data": without_data,
        "first_timestamp": str(e["timestamp"].min()),
        "last_timestamp": str(e["timestamp"].max()),
    }
