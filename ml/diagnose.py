"""Diagnose WHY the forecast errors are what they are, and how many alerts you would get.

    python -m ml.diagnose

Reads data/processed/ml/oof_predictions.parquet (written by `python -m ml.train`).
No retraining: it takes a few seconds. Sections
  A  headline metrics and the RMSE / MAE ratio (heavy tails?)
  B  how much of the error comes from a handful of hours
  C  per-building accuracy: ASHRAE Guideline 14 is applied building by building
  D  the buildings that dominate the error
  E  accuracy by usage type
  F  accuracy by month
  G  alert budget: how many events each threshold would produce
"""
import numpy as np
import pandas as pd

from backend.app.config import PROCESSED_DIR
from ml import params
from ml.anomaly_detection import OOF_FILE, detect_events
from ml.evaluate import metrics_by_building, regression_metrics

G14_CV_RMSE, G14_NMBE = 30.0, 10.0


def title(text: str) -> None:
    print(f"\n{'=' * 100}\n{text}\n{'=' * 100}")


def meets_g14(df: pd.DataFrame) -> pd.Series:
    return (df["cv_rmse"] <= G14_CV_RMSE) & (df["nmbe"].abs() <= G14_NMBE)


def main() -> None:
    if not OOF_FILE.exists():
        raise FileNotFoundError(f"{OOF_FILE} not found. Run `python -m ml.train` first.")
    oof = pd.read_parquet(OOF_FILE)
    buildings = pd.read_parquet(PROCESSED_DIR / "buildings.parquet")[["building_id", "site_id", "primary_use"]]
    oof["err"] = oof["actual_kwh"] - oof["predicted_kwh"]
    oof["se"] = oof["err"] ** 2
    n_buildings, n_months = oof["building_id"].nunique(), oof["fold_month"].nunique()

    # ------------------------------------------------------------------ A
    title("A. Headline (all buildings pooled)")
    m = regression_metrics(oof["actual_kwh"], oof["predicted_kwh"])
    print(f"hours evaluated {m['n_obs']:,} | buildings {n_buildings} | months {n_months} | model {oof['model_name'].iloc[0]}")
    print(f"mean consumption {oof['actual_kwh'].mean():.1f} kWh/h | MAE {m['mae']:.1f} | RMSE {m['rmse']:.1f} | "
          f"WAPE {m['wape']:.1f} % | CV(RMSE) {m['cv_rmse']:.1f} % | NMBE {m['nmbe']:.2f} %")
    print(f"RMSE / MAE = {m['rmse'] / m['mae']:.1f}   (about 1.3 if errors were well-behaved)")
    print("-> a typical hour is wrong by about WAPE %, but a few very large errors inflate the RMSE and the CV(RMSE)."
          if m["rmse"] / m["mae"] > 2.5 else "-> the errors are not especially heavy-tailed.")

    # ------------------------------------------------------------------ B
    title("B. How concentrated is the error?")
    se_sorted = np.sort(oof["se"].to_numpy())[::-1]
    total_se = se_sorted.sum()
    for frac in (0.001, 0.01, 0.05):
        k = max(int(len(se_sorted) * frac), 1)
        print(f"the worst {frac:.1%} of hours ({k:,} hours) make {se_sorted[:k].sum() / total_se:.0%} of the squared error")
    z_ok = oof["z_score"].abs() < params.Z_THRESHOLD
    cut = se_sorted[max(int(len(se_sorted) * 0.01), 1)]
    rows = []
    for name, mask in [("all hours", np.ones(len(oof), bool)),
                       (f"without hours flagged abnormal (|z| >= {params.Z_THRESHOLD})", z_ok.to_numpy()),
                       ("without the worst 1 % of errors", (oof["se"] < cut).to_numpy())]:
        sub = oof[mask]
        mm = regression_metrics(sub["actual_kwh"], sub["predicted_kwh"])
        rows.append({"scenario": name, "hours": f"{len(sub):,}", "MAE": mm["mae"], "RMSE": mm["rmse"], "CV(RMSE) %": mm["cv_rmse"]})
    print("\n" + pd.DataFrame(rows).round(1).to_string(index=False))
    print("(Dropping flagged hours is circular: it only shows how much of the error is due to unusual hours.)")

    # ------------------------------------------------------------------ C
    title("C. Per building (ASHRAE Guideline 14 hourly: CV(RMSE) <= 30 % and |NMBE| <= 10 %)")
    pb = metrics_by_building(oof, "predicted_kwh", "actual_kwh").merge(buildings, on="building_id", how="left")
    pb["mean_kwh"] = pb["building_id"].map(oof.groupby("building_id")["actual_kwh"].mean())
    pb["share_se"] = pb["building_id"].map(oof.groupby("building_id")["se"].sum()) / total_se * 100
    ok = meets_g14(pb)
    print(f"{int(ok.sum())} of {len(pb)} buildings meet it ({ok.mean():.0%})")
    q = pb["cv_rmse"].quantile([0, 0.25, 0.5, 0.75, 0.9, 1.0])
    print("per-building CV(RMSE) %:  " + "  ".join(f"{k:.0%}: {v:.1f}" for k, v in q.items()))
    print("per-building NMBE %:      " + "  ".join(f"{k:.0%}: {v:.1f}" for k, v in pb["nmbe"].quantile([0, 0.25, 0.5, 0.75, 1.0]).items()))

    # ------------------------------------------------------------------ D
    title("D. The 10 buildings that contribute most to the total squared error")
    top = pb.sort_values("share_se", ascending=False).head(10).copy()
    top["cumulative_share_%"] = top["share_se"].cumsum()
    print(top[["building_id", "site_id", "primary_use", "mean_kwh", "cv_rmse", "nmbe", "share_se", "cumulative_share_%"]]
          .round(1).to_string(index=False))
    print(f"\nThese 10 buildings are {10 / len(pb):.0%} of the buildings. Look at them first: meter problems, "
          "irregular operation or a mis-specified model usually hide here.")

    # ------------------------------------------------------------------ E
    title("E. By usage type")
    by_use = pb.groupby("primary_use").agg(
        buildings=("building_id", "count"), median_cv_rmse=("cv_rmse", "median"), share_of_error_pct=("share_se", "sum"))
    by_use["pct_meeting_g14"] = pb.assign(ok=ok).groupby("primary_use")["ok"].mean() * 100
    print(by_use.sort_values("share_of_error_pct", ascending=False).round(1).to_string())

    # ------------------------------------------------------------------ F
    title("F. By month (walk-forward: each month is forecast by a model trained on the earlier months)")
    rows = []
    for month, g in oof.groupby("fold_month"):
        pooled = regression_metrics(g["actual_kwh"], g["predicted_kwh"])
        mb = metrics_by_building(g, "predicted_kwh", "actual_kwh")
        rows.append({"month": month, "hours": len(g), "pooled CV(RMSE) %": pooled["cv_rmse"],
                     "median building CV(RMSE) %": mb["cv_rmse"].median(), "% buildings meeting G14": meets_g14(mb).mean() * 100,
                     "WAPE %": pooled["wape"]})
    print(pd.DataFrame(rows).round(1).to_string(index=False))

    # ------------------------------------------------------------------ G
    title("G. Alert budget: what each z threshold would give (echoes excluded, no Isolation Forest)")
    rows = []
    for z in (3.5, 4.5, 6.0, 8.0, 10.0):
        ev = detect_events(oof[["building_id", "timestamp", "actual_kwh", "predicted_kwh", "z_score"]], z)
        ev = ev[~ev["likely_echo"]] if len(ev) else ev
        per_b = ev.groupby("building_id").size() if len(ev) else pd.Series(dtype=int)
        rows.append({
            "z threshold": z, "events": len(ev),
            "per building per month": len(ev) / (n_buildings * n_months),
            "median per building (all months)": float(per_b.reindex(pb["building_id"], fill_value=0).median()),
            "events >= 4 h": int((ev["duration_hours"] >= 4).sum()) if len(ev) else 0,
            "severity high": int((ev["severity"] == "high").sum()) if len(ev) else 0,
        })
    print(pd.DataFrame(rows).round(2).to_string(index=False))
    print("\nA usable alert budget is a few events per building per month, at most. If the first row is far above that, "
          "raise the threshold with `python -m ml.anomaly_detection --z-threshold <z> --min-duration <h>`.")


if __name__ == "__main__":
    main()
