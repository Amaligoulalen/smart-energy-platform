"""Step 1 - EXTRACT: read the raw ASHRAE CSV files from data/raw/."""
import logging
from collections.abc import Iterable
from pathlib import Path

import pandas as pd

from backend.app.config import RAW_DIR
from pipeline.params import ELECTRICITY_METER

log = logging.getLogger(__name__)


def _require(path: Path) -> Path:
    if not path.exists():
        raise FileNotFoundError(
            f"{path} not found. Download the ASHRAE files into data/raw/ first "
            "(see README, step 'Download the data')."
        )
    return path


def read_buildings(raw_dir: Path = RAW_DIR) -> pd.DataFrame:
    return pd.read_csv(_require(raw_dir / "building_metadata.csv"))


def read_weather(raw_dir: Path = RAW_DIR) -> pd.DataFrame:
    return pd.read_csv(_require(raw_dir / "weather_train.csv"), parse_dates=["timestamp"])


def read_electricity(
    raw_dir: Path = RAW_DIR,
    building_ids: Iterable[int] | None = None,
    chunksize: int = 2_000_000,
) -> pd.DataFrame:
    """Read train.csv by chunks and keep only the electricity meter (and
    optionally only some buildings). train.csv has ~20 million rows, so we
    filter chunk by chunk instead of loading everything."""
    path = _require(raw_dir / "train.csv")
    wanted = set(building_ids) if building_ids is not None else None

    parts = []
    reader = pd.read_csv(
        path,
        usecols=["building_id", "meter", "timestamp", "meter_reading"],
        dtype={"building_id": "int32", "meter": "int8", "meter_reading": "float64"},
        chunksize=chunksize,
    )
    for i, chunk in enumerate(reader, start=1):
        chunk = chunk[chunk["meter"] == ELECTRICITY_METER]
        if wanted is not None:
            chunk = chunk[chunk["building_id"].isin(wanted)]
        parts.append(chunk.drop(columns="meter"))
        log.info("  train.csv chunk %d read (%d rows kept so far)", i, sum(len(p) for p in parts))

    if not parts:
        raise ValueError("No electricity rows found in train.csv")
    df = pd.concat(parts, ignore_index=True)
    # Parse dates after filtering: much faster than parsing 20 million rows.
    df["timestamp"] = pd.to_datetime(df["timestamp"], format="%Y-%m-%d %H:%M:%S")
    return df


def count_rows_by_meter(raw_dir: Path = RAW_DIR, chunksize: int = 5_000_000) -> pd.Series:
    """Number of rows per meter type in train.csv (reads only the 'meter' column)."""
    path = _require(raw_dir / "train.csv")
    total = pd.Series(dtype="int64")
    for chunk in pd.read_csv(path, usecols=["meter"], dtype={"meter": "int8"}, chunksize=chunksize):
        total = total.add(chunk["meter"].value_counts(), fill_value=0)
    return total.astype("int64").sort_index()
