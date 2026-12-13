"""Week 5 - detect unusual consumption from the forecast residuals.

    python -m ml.anomaly_detection                  # events -> data/processed/ml + PostgreSQL
    python -m ml.anomaly_detection --z-threshold 4  # less sensitive
    python -m ml.anomaly_detection --no-load

Method (explainable, no labelled anomalies needed)
1. residual = log1p(actual) - log1p(forecast)         (out-of-sample forecasts only)
2. robust z-score PER BUILDING: (residual - median) / (1.4826 x MAD), with a floor on the
   scale so that tiny deviations of very regular buildings are not flagged
3. hours with |z| >= Z_THRESHOLD are abnormal; neighbouring ones are merged into EVENTS
4. an Isolation Forest (unsupervised) gives an independent second opinion, stored as
   `iforest_confirmed`
5. severity from the peak |z|; a plain-language explanation is generated for each event
6. ECHO guard: the forecaster reuses the consumption of 24/48/168 h ago, so after a real anomaly it
   wrongly "expects" it to repeat and flags the NORMAL day after with the opposite sign. Such events
   are labelled `likely_echo` (kept in the table, hidden by default in the API)
Positive z = consumption HIGHER than expected (waste), negative = LOWER (outage / meter issue).
"""
import argparse
import logging

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest

from ml import features as F
from ml import params

log = logging.getLogger(__name__)

OOF_FILE = F.ML_DIR / "oof_predictions.parquet"
EVENTS_FILE = F.ML_DIR / "anomaly_events.parquet"
METHOD = "robust_z_residual"
EVENT_COLUMNS = [
    "building_id", "start_time", "end_time", "peak_time", "duration_hours", "direction", "severity",
    "peak_z", "deviation_pct", "excess_kwh", "iforest_confirmed", "likely_echo", "method", "explanation",
]


def residuals(df: pd.DataFrame) -> pd.Series:
    return np.log1p(df["actual_kwh"]) - np.log1p(df["predicted_kwh"])


def residual_zscores(df: pd.DataFrame) -> pd.Series:
    """Robust (median/MAD) z-score of the log-residual, computed per building."""
    r = residuals(df)
    by_building = df["building_id"]
    median = r.groupby(by_building).transform("median")
    mad = (r - median).abs().groupby(by_building).transform("median")
    scale = np.maximum(1.4826 * mad, params.MIN_RESIDUAL_SCALE)
    return (r - median) / scale


def severity_from_z(abs_z: pd.Series) -> pd.Series:
    return pd.Series(
        np.select([abs_z >= params.Z_HIGH, abs_z >= params.Z_MEDIUM], ["high", "medium"], default="low"),
        index=abs_z.index,
    )


def iforest_flags(df: pd.DataFrame, contamination: float = params.IFOREST_CONTAMINATION) -> np.ndarray:
    """Unsupervised cross-check: True where Isolation Forest finds the hour unusual."""
    X = pd.DataFrame(
        {
            "z": df["z_score"].to_numpy(),
            "hour_sin": df["hour_sin"].to_numpy(),
            "hour_cos": df["hour_cos"].to_numpy(),
            "is_weekend": df["is_weekend"].to_numpy(),
            "temperature": df["air_temperature"].fillna(df["air_temperature"].median()).to_numpy(),
            "rel_level": (np.log1p(df["actual_kwh"]) - df["roll_mean_168"]).fillna(0.0).to_numpy(),
        }
    )
    model = IsolationForest(n_estimators=100, contamination=contamination, random_state=params.RANDOM_STATE, n_jobs=-1)
    return model.fit_predict(X) == -1


def flag_echoes(ev: pd.DataFrame) -> pd.Series:
    """True for events that are the opposite-sign echo of an earlier event of the same building
    (start within the lagged window of the earlier event, for each lag of the forecaster)."""
    echo = pd.Series(False, index=ev.index)
    slack = pd.Timedelta(hours=params.ECHO_SLACK_HOURS)
    for _, g in ev.groupby("building_id"):
        if len(g) < 2:
            continue
        for idx, e in g.iterrows():
            earlier = g[(g["start_time"] < e["start_time"]) & (g["direction"] != e["direction"])]
            for _, f in earlier.iterrows():
                for lag in params.ECHO_LAGS_HOURS:
                    shift = pd.Timedelta(hours=lag)
                    if f["start_time"] + shift - slack <= e["start_time"] <= f["end_time"] + shift + slack:
                        echo[idx] = True
    return echo


def _explain(row) -> str:
    higher = row["direction"] == "high"
    return (
        f"Consommation {abs(row['deviation_pct']):.0f} % {'supérieure' if higher else 'inférieure'} à la prévision "
        f"pendant {int(row['duration_hours'])} h (pic le {row['peak_time']:%d/%m à %Hh}), soit "
        f"{abs(row['excess_kwh']):.0f} kWh {'en excès' if higher else 'en moins'}."
        + (" Confirmé par la détection non supervisée (Isolation Forest)." if row["iforest_confirmed"] else "")
        + (" Probable écho d'une anomalie antérieure (les prévisions réutilisent la consommation de la veille "
           "ou de la semaine précédente)." if row["likely_echo"] else "")
    )


def detect_events(df: pd.DataFrame, z_threshold: float = params.Z_THRESHOLD) -> pd.DataFrame:
    """Merge abnormal hours into events.

    `df` needs: building_id, timestamp, actual_kwh, predicted_kwh, z_score
    and optionally `if_flag` (Isolation Forest verdict, default False).
    """
    d = df.sort_values(["building_id", "timestamp"]).reset_index(drop=True)
    if "if_flag" not in d:
        d["if_flag"] = False
    flagged = d[d["z_score"].abs() >= z_threshold].copy()
    if flagged.empty:
        return pd.DataFrame(columns=EVENT_COLUMNS)

    flagged["abs_z"] = flagged["z_score"].abs()
    flagged["sign"] = np.sign(flagged["z_score"]).astype(int)
    flagged["diff"] = flagged["actual_kwh"] - flagged["predicted_kwh"]
    grp = flagged.groupby("building_id")
    gap_hours = (flagged["timestamp"] - grp["timestamp"].shift()) / pd.Timedelta(hours=1)
    new_event = (
        gap_hours.isna() | (gap_hours > params.EVENT_MAX_GAP_HOURS + 1) | (flagged["sign"] != grp["sign"].shift())
    )
    flagged["event_id"] = new_event.cumsum()

    peak_idx = flagged.groupby("event_id")["abs_z"].idxmax()
    ev = flagged.groupby("event_id").agg(
        building_id=("building_id", "first"),
        start_time=("timestamp", "min"),
        end_time=("timestamp", "max"),
        sign=("sign", "first"),
        peak_z=("abs_z", "max"),
        sum_actual=("actual_kwh", "sum"),
        sum_pred=("predicted_kwh", "sum"),
        excess_kwh=("diff", "sum"),
        iforest_confirmed=("if_flag", "max"),
    )
    ev["peak_time"] = flagged.loc[peak_idx, ["event_id", "timestamp"]].set_index("event_id")["timestamp"]
    ev["duration_hours"] = ((ev["end_time"] - ev["start_time"]) / pd.Timedelta(hours=1)).round().astype(int) + 1
    ev["direction"] = np.where(ev["sign"] > 0, "high", "low")
    ev["deviation_pct"] = (ev["sum_actual"] / ev["sum_pred"].where(ev["sum_pred"] > 0) - 1) * 100

    keep = (ev["duration_hours"] >= params.EVENT_MIN_DURATION_HOURS) | (ev["peak_z"] >= params.EVENT_BYPASS_Z)
    ev = ev[keep & ev["deviation_pct"].notna()].copy()
    if ev.empty:
        return pd.DataFrame(columns=EVENT_COLUMNS)
    ev["severity"] = severity_from_z(ev["peak_z"])
    ev["method"] = METHOD
    ev["iforest_confirmed"] = ev["iforest_confirmed"].astype(bool)
    ev["likely_echo"] = flag_echoes(ev)
    ev["explanation"] = ev.apply(_explain, axis=1)
    for col in ("peak_z", "deviation_pct", "excess_kwh"):
        ev[col] = ev[col].round(2)
    return ev[EVENT_COLUMNS].sort_values(["building_id", "start_time"]).reset_index(drop=True)


def find_anomalies(oof: pd.DataFrame, z_threshold: float = params.Z_THRESHOLD, use_iforest: bool = True) -> pd.DataFrame:
    """Full detection from an out-of-fold forecast table."""
    d = oof.sort_values(["building_id", "timestamp"]).reset_index(drop=True)
    if "z_score" not in d:
        d["z_score"] = residual_zscores(d)
    d["if_flag"] = iforest_flags(d) if use_iforest else False
    return detect_events(d, z_threshold)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--z-threshold", type=float, default=params.Z_THRESHOLD)
    parser.add_argument("--min-duration", type=int, default=params.EVENT_MIN_DURATION_HOURS,
                        help="drop events shorter than this many hours (unless extreme)")
    parser.add_argument("--bypass-z", type=float, default=params.EVENT_BYPASS_Z,
                        help="short events are kept anyway above this |z|")
    parser.add_argument("--no-load", action="store_true", help="do not write to PostgreSQL")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    if not OOF_FILE.exists():
        raise FileNotFoundError(f"{OOF_FILE} not found. Run `python -m ml.train` first.")
    oof = pd.read_parquet(OOF_FILE)
    log.info("Out-of-fold forecasts: %d rows, %d buildings", len(oof), oof["building_id"].nunique())

    params.EVENT_MIN_DURATION_HOURS, params.EVENT_BYPASS_Z = args.min_duration, args.bypass_z
    events = find_anomalies(oof, z_threshold=args.z_threshold)
    F.ML_DIR.mkdir(parents=True, exist_ok=True)
    events.to_parquet(EVENTS_FILE, index=False)

    print(f"\n{len(events)} anomaly events (|z| >= {args.z_threshold}, min {args.min_duration} h) "
          f"on {oof['building_id'].nunique()} buildings")
    n_months = oof["fold_month"].nunique() if "fold_month" in oof else 1
    shown = int((~events["likely_echo"]).sum()) if len(events) else 0
    print(f"Alerts shown by default (echoes excluded): {shown} = "
          f"{shown / max(oof['building_id'].nunique() * n_months, 1):.1f} per building per month "
          "(a usable alert budget is typically a few per building per month: see `python -m ml.diagnose`)")
    if len(events):
        print("\nBy severity / direction:")
        print(pd.crosstab(events["severity"], events["direction"]).to_string())
        print(f"\nConfirmed by Isolation Forest: {int(events['iforest_confirmed'].sum())} / {len(events)}")
        print(f"Likely echoes of an earlier event (hidden by default in the API): {int(events['likely_echo'].sum())}")
        print("\nLargest events (echoes excluded):")
        real = events[~events["likely_echo"]]
        top = real.reindex(real["excess_kwh"].abs().sort_values(ascending=False).index).head(5)
        for _, r in top.iterrows():
            print(f"  building {int(r['building_id'])}: {r['explanation']}")

    if not args.no_load:
        from backend.app.database import engine
        from pipeline.init_db import init_db
        from pipeline.load import replace_table

        init_db()
        n = replace_table(engine, "anomalies", events)
        log.info("Loaded %d events into PostgreSQL table 'anomalies'", n)


if __name__ == "__main__":
    main()
