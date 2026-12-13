"""Week 5 - train, compare and select the forecasting models.

    python -m ml.train                  # full run (a few minutes)
    python -m ml.train --fast           # smaller models, quick test of the whole chain
    python -m ml.train --no-load        # do not write to PostgreSQL
    python -m ml.train --models ridge hist_gradient_boosting

What it does
1. HOLDOUT comparison: baselines and learned models are trained on the data before
   HOLDOUT_START and judged on the rest (same rows for everybody).
2. The best learned model (lowest median per-building CV(RMSE), see --select-by) is kept.
3. WALK-FORWARD backtest of that model: for each month it is retrained on all the past and
   forecasts the month. This gives honest out-of-sample forecasts for most of the year.
   Hours flagged abnormal in earlier months are excluded from later training, otherwise the
   model would learn the anomalies.
4. The model is refitted on all non-abnormal data and saved in ml/models/ (+ a model card).
5. Results are written to data/processed/ml/ and to PostgreSQL (forecasts, model_metrics).
Then run:  python -m ml.anomaly_detection
"""
import argparse
import json
import logging
import time
from datetime import datetime

import joblib
import numpy as np
import pandas as pd
import sklearn
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingRegressor, RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import Ridge
from sklearn.pipeline import Pipeline, make_pipeline
from sklearn.preprocessing import OneHotEncoder, OrdinalEncoder, StandardScaler

from backend.app.config import ROOT_DIR
from ml import baseline, params
from ml import features as F
from ml.anomaly_detection import residual_zscores
from ml.evaluate import METRIC_COLUMNS, metrics_by_building, regression_metrics, summarize

log = logging.getLogger("train")

MODELS_DIR = ROOT_DIR / "ml" / "models"
MODEL_NAMES = ["ridge", "random_forest", "hist_gradient_boosting"]
ANOMALY_COLUMNS = ["hour_sin", "hour_cos", "is_weekend", "air_temperature", "roll_mean_168"]


# ------------------------------------------------------------------ models
def make_model(name: str, fast: bool = False):
    """All models predict log1p(kWh). `fast` shrinks them for a quick smoke test."""
    if name == "ridge":
        prep = ColumnTransformer(
            [
                ("num", make_pipeline(SimpleImputer(strategy="median"), StandardScaler()), F.NUMERIC_FEATURES),
                ("cat", OneHotEncoder(handle_unknown="ignore"), F.CATEGORICAL_FEATURES),
            ]
        )
        return Pipeline([("prep", prep), ("model", Ridge(alpha=1.0))])
    if name == "random_forest":
        prep = ColumnTransformer(
            [
                ("num", "passthrough", F.NUMERIC_FEATURES),  # trees accept missing values
                ("cat", OrdinalEncoder(handle_unknown="use_encoded_value", unknown_value=-1), F.CATEGORICAL_FEATURES),
            ]
        )
        forest = RandomForestRegressor(
            n_estimators=20 if fast else 60, max_depth=14, min_samples_leaf=20, max_samples=0.2,
            max_features=0.33, n_jobs=-1, random_state=params.RANDOM_STATE,
        )
        return Pipeline([("prep", prep), ("model", forest)])
    if name == "hist_gradient_boosting":
        return HistGradientBoostingRegressor(
            max_iter=80 if fast else 250, learning_rate=0.1, max_leaf_nodes=48, min_samples_leaf=40,
            l2_regularization=1.0, early_stopping=False, categorical_features="from_dtype",
            random_state=params.RANDOM_STATE,
        )
    raise ValueError(f"Unknown model: {name}")


def fit_model(name: str, train: pd.DataFrame, fast: bool):
    train = train[~train["y_is_imputed"]]  # never learn from interpolated values
    model = make_model(name, fast)
    t0 = time.time()
    model.fit(train[F.FEATURE_COLUMNS], train[F.TARGET])
    return model, time.time() - t0


def predict_kwh(model, df: pd.DataFrame) -> np.ndarray:
    return np.clip(np.expm1(model.predict(df[F.FEATURE_COLUMNS])), 0, None)


# ------------------------------------------------------------- comparison
def compare_models(df: pd.DataFrame, holdout_start: str, names: list[str], fast: bool) -> pd.DataFrame:
    train, test = F.split_holdout(df, holdout_start)
    test = test[F.eval_mask(test)].copy()
    log.info("Holdout: train %d rows (< %s), test %d rows", len(train), holdout_start, len(test))

    rows = []
    for bname, pred in baseline.predict_baselines(train, test).items():
        test[bname] = pred
        ok = test.dropna(subset=[bname])
        rows.append({"model_name": bname, "kind": "baseline", "fit_seconds": 0.0, **summarize(ok, bname)})

    for name in names:
        log.info("Training %s ...", name)
        model, seconds = fit_model(name, train, fast)
        test[name] = predict_kwh(model, test)
        rows.append({"model_name": name, "kind": "learned", "fit_seconds": seconds, **summarize(test, name)})
        log.info("  %s done in %.1f s", name, seconds)
    return pd.DataFrame(rows)


# ------------------------------------------------------------ walk-forward
def walk_forward(df: pd.DataFrame, name: str, fast: bool, min_train_months: int) -> pd.DataFrame:
    """Out-of-fold forecasts: each month is predicted by a model trained on the past only."""
    mask = F.eval_mask(df)
    months = sorted(df.loc[mask, "timestamp"].dt.to_period("M").unique())
    if len(months) <= min_train_months:
        raise ValueError(f"Need more than {min_train_months} months of data for the walk-forward backtest")
    parts = []
    flagged = pd.Index([])  # rows judged abnormal in earlier folds: NOT used to train later folds
    for month in months[min_train_months:]:
        start, end = month.start_time, (month + 1).start_time
        train = df[df["timestamp"] < start]
        train = train.drop(index=flagged.intersection(train.index))
        test = df[(df["timestamp"] >= start) & (df["timestamp"] < end) & mask].copy()
        model, seconds = fit_model(name, train, fast)
        test["predicted_kwh"] = predict_kwh(model, test)
        test["fold_month"] = str(month)
        parts.append(test)
        z = residual_zscores(test.assign(actual_kwh=test["y"]))
        flagged = flagged.union(z.index[z.abs() >= params.Z_THRESHOLD])
        log.info("  walk-forward %s: %d rows forecast (fit %.1f s, %d rows excluded from later training so far)",
                 month, len(test), seconds, len(flagged))
    oof = pd.concat(parts)  # keeps the original row index of the feature table in `row_id`
    oof["row_id"] = oof.index
    oof = oof.reset_index(drop=True).rename(columns={"y": "actual_kwh"})
    oof["baseline_168h_kwh"] = np.expm1(oof["lag_168"].to_numpy(dtype="float64"))
    oof["model_name"] = name
    oof["z_score"] = residual_zscores(oof)
    keep = ["row_id", "building_id", "timestamp", "model_name", "fold_month", "actual_kwh", "predicted_kwh",
            "baseline_168h_kwh", "z_score", *ANOMALY_COLUMNS]
    return oof[keep]


# ------------------------------------------------------------ metric rows
def _metric_row(model_name, split, m, selected: bool, period=None, building_id=None) -> dict:
    return {
        "model_name": model_name, "split": split, "period": period, "building_id": building_id,
        "n_obs": m["n_obs"], **{k: m[k] for k in METRIC_COLUMNS}, "is_selected": selected,
    }


def build_metric_rows(comparison: pd.DataFrame, oof: pd.DataFrame, selected: str) -> pd.DataFrame:
    rows = []
    for _, r in comparison.iterrows():
        rows.append(_metric_row(r["model_name"], "holdout", r, r["model_name"] == selected))
    for name, col in [(selected, "predicted_kwh"), ("seasonal_naive_168h", "baseline_168h_kwh")]:
        ok = oof.dropna(subset=[col])
        rows.append(_metric_row(name, "walk_forward", regression_metrics(ok["actual_kwh"], ok[col]), name == selected))
        for month, g in ok.groupby("fold_month"):
            rows.append(_metric_row(name, "walk_forward", regression_metrics(g["actual_kwh"], g[col]),
                                    name == selected, period=month))
    per_building = metrics_by_building(oof, "predicted_kwh", "actual_kwh")
    for _, r in per_building.iterrows():
        rows.append(_metric_row(selected, "building", r, True, building_id=int(r["building_id"])))
    out = pd.DataFrame(rows)
    out.insert(0, "run_at", datetime.now().replace(microsecond=0))
    out["building_id"] = out["building_id"].astype("Int64")
    out["n_obs"] = out["n_obs"].astype(int)
    return out


# -------------------------------------------------------------------- main
def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--fast", action="store_true", help="smaller models (quick test)")
    parser.add_argument("--no-load", action="store_true", help="do not write to PostgreSQL")
    parser.add_argument("--models", nargs="+", default=MODEL_NAMES, choices=MODEL_NAMES)
    parser.add_argument("--holdout-start", default=params.HOLDOUT_START)
    parser.add_argument("--min-train-months", type=int, default=params.MIN_TRAIN_MONTHS)
    parser.add_argument("--select-by", default="median_building_cv_rmse",
                        choices=["median_building_cv_rmse", "median_building_mape", "rmse", "mae", "cv_rmse"])
    parser.add_argument("--rebuild-features", action="store_true")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    if args.fast:
        print("\n*** FAST MODE: deliberately small models, only to check that the chain runs. ***"
              "\n*** Re-run WITHOUT --fast before reading or reporting any number below.     ***\n")
    df = F.load_feature_table(rebuild=args.rebuild_features)

    # 1-2. comparison on the holdout and selection
    comparison = compare_models(df, args.holdout_start, args.models, args.fast)
    learned = comparison[comparison["kind"] == "learned"]
    selected = learned.sort_values(args.select_by).iloc[0]["model_name"]
    best_baseline = comparison[comparison["kind"] == "baseline"].sort_values(args.select_by).iloc[0]
    if best_baseline[args.select_by] <= learned[learned["model_name"] == selected][args.select_by].iloc[0]:
        log.warning("The baseline %s is at least as good as the best learned model: "
                    "be careful before claiming a gain", best_baseline["model_name"])

    F.ML_DIR.mkdir(parents=True, exist_ok=True)
    comparison.to_csv(F.ML_DIR / "model_comparison.csv", index=False)
    cols = ["model_name", "kind", "n_obs", "mae", "rmse", "mape", "wape", "cv_rmse", "nmbe",
            "median_building_cv_rmse", "fit_seconds"]
    print(f"\nHOLDOUT (test from {args.holdout_start}) - selected by {args.select_by}\n")
    print(comparison.sort_values(args.select_by)[cols].round(2).to_string(index=False))
    print(f"\n>>> Selected model: {selected}\n")

    # 3. walk-forward backtest (out-of-sample forecasts for the year)
    log.info("Walk-forward backtest of %s", selected)
    oof = walk_forward(df, selected, args.fast, args.min_train_months)
    oof.to_parquet(F.ML_DIR / "oof_predictions.parquet", index=False)
    metric_rows = build_metric_rows(comparison, oof, selected)
    metric_rows.to_csv(F.ML_DIR / "metrics.csv", index=False)
    wf = metric_rows[(metric_rows["split"] == "walk_forward") & metric_rows["period"].notna()]
    print("Walk-forward by month (CV(RMSE) %, model vs same-hour-last-week baseline):")
    print(wf.pivot(index="period", columns="model_name", values="cv_rmse").round(2).to_string())
    total = metric_rows[
        (metric_rows["split"] == "walk_forward") & metric_rows["period"].isna() & (metric_rows["model_name"] == selected)
    ].iloc[0]
    print(f"\nOverall walk-forward {selected} (all buildings pooled): MAE {total['mae']:.1f} kWh | "
          f"RMSE {total['rmse']:.1f} kWh | MAPE {total['mape']:.1f} % | WAPE {total['wape']:.1f} % | "
          f"CV(RMSE) {total['cv_rmse']:.1f} % | NMBE {total['nmbe']:.2f} %")
    print(f"  RMSE / MAE = {total['rmse'] / total['mae']:.1f}  (about 1.3 for well-behaved errors; much higher means a few "
          "huge errors dominate the RMSE: run `python -m ml.diagnose`)")
    per_b = metric_rows[metric_rows["split"] == "building"]
    meets = (per_b["cv_rmse"] <= 30) & (per_b["nmbe"].abs() <= 10)
    print(f"ASHRAE Guideline 14 applies PER BUILDING (hourly: CV(RMSE) <= 30 % and |NMBE| <= 10 %): "
          f"{int(meets.sum())} of {len(per_b)} buildings meet it ({meets.mean():.0%}); "
          f"median building CV(RMSE) = {per_b['cv_rmse'].median():.1f} %")
    print("The pooled CV(RMSE) above mixes all buildings and is dominated by the most erratic ones: informative, "
          "but it is not the Guideline 14 test.")
    if args.fast:
        print("\n*** FAST MODE results: do not report them. ***")

    # 4. final model on all data
    abnormal_rows = oof.loc[oof["z_score"].abs() >= params.Z_THRESHOLD, "row_id"]
    final, seconds = fit_model(selected, df.drop(index=abnormal_rows), args.fast)  # trained on "normal" hours only
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    joblib.dump(
        {
            "model": final, "model_name": selected, "features": F.FEATURE_COLUMNS,
            "primary_use_categories": list(df["primary_use"].cat.categories),
            "target": "log1p(kWh): invert with expm1", "horizon_hours": params.HORIZON_HOURS,
            "trained_until": str(df["timestamp"].max()),
        },
        MODELS_DIR / "forecast_model.joblib",
    )
    card = {
        "model_name": selected, "trained_at": datetime.now().isoformat(timespec="seconds"),
        "trained_until": str(df["timestamp"].max()), "n_rows": int(len(df)),
        "n_buildings": int(df["building_id"].nunique()), "horizon_hours": params.HORIZON_HOURS,
        "features": F.FEATURE_COLUMNS, "selection_metric": args.select_by,
        "holdout": comparison[comparison["model_name"] == selected].iloc[0].to_dict(),
        "walk_forward": {k: (None if pd.isna(total[k]) else float(total[k])) for k in METRIC_COLUMNS},
        "buildings_meeting_ashrae_g14_hourly": int(meets.sum()), "n_buildings_evaluated": int(len(per_b)),
        "versions": {"scikit-learn": sklearn.__version__, "pandas": pd.__version__, "numpy": np.__version__},
        "fast_mode": args.fast,
    }
    (MODELS_DIR / "model_card.json").write_text(json.dumps(card, indent=2, default=str), encoding="utf-8")
    log.info("Final model refitted in %.1f s and saved to %s", seconds, MODELS_DIR)

    # 5. PostgreSQL
    if args.no_load:
        log.info("PostgreSQL loading skipped (--no-load)")
    else:
        from backend.app.database import engine
        from pipeline.init_db import init_db
        from pipeline.load import replace_table

        init_db()
        n_metrics = replace_table(engine, "model_metrics", metric_rows)
        forecasts = oof[["building_id", "timestamp", "model_name", "actual_kwh", "predicted_kwh", "z_score"]]
        n_fc = replace_table(engine, "forecasts", forecasts)
        log.info("Loaded %d metric rows and %d forecast rows into PostgreSQL", n_metrics, n_fc)
    print("\nNext: python -m ml.anomaly_detection")


if __name__ == "__main__":
    main()
