"""Per-building data-quality metrics (shared by explore.py and select_buildings.py)."""
import numpy as np
import pandas as pd

from pipeline.clean import zero_run_lengths


def compute_building_quality(elec: pd.DataFrame, buildings: pd.DataFrame) -> pd.DataFrame:
    """One row per building: coverage, zeros, longest zero streak, negatives, variability."""
    n_hours = int((elec["timestamp"].max() - elec["timestamp"].min()) / pd.Timedelta(hours=1)) + 1
    ordered = elec.sort_values(["building_id", "timestamp"])

    rows = []
    for building_id, group in ordered.groupby("building_id", sort=True):
        values = group["meter_reading"].to_numpy()
        rows.append(
            {
                "building_id": int(building_id),
                "n_readings": int(values.size),
                "coverage": values.size / n_hours,
                "zero_ratio": float((values == 0).mean()),
                "longest_zero_run": int(zero_run_lengths(values).max()),
                "negative_count": int((values < 0).sum()),
                "mean_kwh": float(values.mean()),
                "std_kwh": float(values.std()),
                "n_unique_values": int(np.unique(values).size),
            }
        )
    quality = pd.DataFrame(rows).merge(buildings, on="building_id", how="left")
    quality.attrs["n_hours"] = n_hours
    return quality
