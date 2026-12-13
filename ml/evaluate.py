"""Forecast evaluation metrics.

MAE, RMSE, MAPE   usual error metrics (kWh, kWh, %)
WAPE              sum|error| / sum(actual): robust MAPE (no division by small values)
CV(RMSE)  [%]     RMSE / mean(actual) x 100   (ASHRAE Guideline 14: hourly <= 30 %)
NMBE      [%]     sum(actual - predicted) / (n x mean(actual)) x 100
                  (ASHRAE Guideline 14: hourly within +/- 10 %; > 0 = model under-predicts)
Pooled metrics are dominated by the largest buildings, so we also report the MEDIAN
per-building CV(RMSE) and MAPE, which treat every building equally.
"""
import numpy as np
import pandas as pd

from ml import params

METRIC_COLUMNS = ["mae", "rmse", "mape", "wape", "cv_rmse", "nmbe"]


def regression_metrics(y_true, y_pred) -> dict:
    y = np.asarray(y_true, dtype="float64")
    p = np.asarray(y_pred, dtype="float64")
    err = y - p
    mean_y = y.mean()
    nonzero = y > params.MAPE_MIN_KWH
    return {
        "n_obs": int(y.size),
        "mae": float(np.abs(err).mean()),
        "rmse": float(np.sqrt((err**2).mean())),
        "mape": float((np.abs(err[nonzero]) / y[nonzero]).mean() * 100) if nonzero.any() else np.nan,
        "wape": float(np.abs(err).sum() / y.sum() * 100) if y.sum() > 0 else np.nan,
        "cv_rmse": float(np.sqrt((err**2).mean()) / mean_y * 100) if mean_y > 0 else np.nan,
        "nmbe": float(err.sum() / (y.size * mean_y) * 100) if mean_y > 0 else np.nan,
    }


def metrics_by_building(df: pd.DataFrame, pred_col: str, y_col: str = "y") -> pd.DataFrame:
    rows = []
    for building_id, g in df.groupby("building_id"):
        m = regression_metrics(g[y_col], g[pred_col])
        m["building_id"] = int(building_id)
        rows.append(m)
    return pd.DataFrame(rows)


def summarize(df: pd.DataFrame, pred_col: str, y_col: str = "y") -> dict:
    """Pooled metrics + median per-building CV(RMSE) and MAPE."""
    out = regression_metrics(df[y_col], df[pred_col])
    per_building = metrics_by_building(df, pred_col, y_col)
    out["median_building_cv_rmse"] = float(per_building["cv_rmse"].median())
    out["median_building_mape"] = float(per_building["mape"].median())
    out["n_buildings"] = int(len(per_building))
    return out
