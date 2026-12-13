"""Audit the day-ahead model using disjoint time periods, without publishing artifacts.

Run from the repository root: python -m ml.audit
"""
import pandas as pd

from ml import features as F
from ml.train import MODEL_NAMES, compare_models

SELECTION_START = "2016-07-01"
TEST_START = "2016-10-01"
COLUMNS = ["model_name", "n_obs", "mae", "rmse", "wape", "median_building_cv_rmse"]


def with_persistence_weather(features: pd.DataFrame) -> pd.DataFrame:
    """Replace target-hour weather with the observation from the same hour yesterday."""
    cols = [*F.WEATHER_FEATURES, "cooling_degree", "heating_degree"]
    keys = ["site_id", "timestamp"]
    weather = features[[*keys, *cols]].drop_duplicates(subset=keys)
    weather = weather.assign(timestamp=weather["timestamp"] + pd.Timedelta(hours=24))
    return features.drop(columns=cols).merge(weather, on=keys, how="left", validate="many_to_one")


def main() -> None:
    # Read the prepared artifacts without changing the deployed model or metrics.
    df = pd.read_parquet(F.FEATURES_FILE)

    selection = compare_models(df[df["timestamp"] < TEST_START], SELECTION_START, MODEL_NAMES, fast=False)
    print("\nSélection sur juillet à septembre (météo observée)\n", selection[COLUMNS].round(3).to_string(index=False))
    selected = selection[selection["kind"] == "learned"].sort_values("median_building_cv_rmse").iloc[0]["model_name"]

    for label, table in [
        ("météo observée", df),
        ("météo de la veille", with_persistence_weather(df)),
    ]:
        result = compare_models(table, TEST_START, [selected], fast=False)
        print(f"\nTest d’octobre à décembre · {label}\n", result[COLUMNS].round(3).to_string(index=False))


if __name__ == "__main__":
    main()
