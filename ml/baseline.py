"""Week 4 - baseline (reference) forecast models. Any learned model must beat them.

    python -m ml.baseline

seasonal_naive_24h    prediction = consumption of the same hour yesterday
seasonal_naive_168h   prediction = consumption of the same hour one week ago
hour_of_week_profile  prediction = average of that building at that weekday/hour in the training period
"""
import logging

import numpy as np
import pandas as pd

from ml import features as F
from ml.evaluate import summarize

log = logging.getLogger(__name__)

BASELINE_NAMES = ["seasonal_naive_24h", "seasonal_naive_168h", "hour_of_week_profile"]


def hour_of_week_profile(train: pd.DataFrame, test: pd.DataFrame) -> np.ndarray:
    """Mean log-consumption per (building, weekday, hour) learned on `train`."""
    t = train[~train["y_is_imputed"]]
    profile = (
        t.groupby(["building_id", "day_of_week", "hour"], observed=True)["y_log"].mean().rename("profile").reset_index()
    )
    merged = test[["building_id", "day_of_week", "hour"]].merge(profile, on=["building_id", "day_of_week", "hour"], how="left")
    return np.expm1(merged["profile"].to_numpy())


def predict_baselines(train: pd.DataFrame, test: pd.DataFrame) -> dict[str, np.ndarray]:
    return {
        "seasonal_naive_24h": np.expm1(test["lag_24"].to_numpy(dtype="float64")),
        "seasonal_naive_168h": np.expm1(test["lag_168"].to_numpy(dtype="float64")),
        "hour_of_week_profile": hour_of_week_profile(train, test),
    }


def evaluate_baselines(train: pd.DataFrame, test: pd.DataFrame) -> pd.DataFrame:
    test = test[F.eval_mask(test)].copy()
    rows = []
    for name, pred in predict_baselines(train, test).items():
        test[name] = pred
        ok = test.dropna(subset=[name])
        rows.append({"model_name": name, "kind": "baseline", **summarize(ok, name)})
    return pd.DataFrame(rows)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    df = F.load_feature_table()
    train, test = F.split_holdout(df)
    print(f"Train: {len(train):,} rows (< {test['timestamp'].min().date()}) | Test: {len(test):,} rows")
    res = evaluate_baselines(train, test)
    F.ML_DIR.mkdir(parents=True, exist_ok=True)
    res.to_csv(F.ML_DIR / "baseline_results.csv", index=False)
    cols = ["model_name", "n_obs", "mae", "rmse", "mape", "cv_rmse", "nmbe", "median_building_cv_rmse"]
    print("\n" + res[cols].round(2).to_string(index=False))
    best = res.sort_values("median_building_cv_rmse").iloc[0]["model_name"]
    print(f"\nReference baseline (lowest median per-building CV(RMSE)): {best}")


if __name__ == "__main__":
    main()
