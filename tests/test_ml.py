"""Tests of the ML code: features (no leakage), metrics, anomaly detection. No database needed."""
import numpy as np
import pandas as pd
import pytest

from ml import params
from ml.anomaly_detection import detect_events, flag_echoes, residual_zscores, severity_from_z
from ml.evaluate import regression_metrics
from ml.features import build_features

FEATURE_PREFIXES = ("lag_", "roll_")


def make_tables(n_hours: int = 24 * 30, scale: float = 1.0):
    idx = pd.date_range("2016-01-01", periods=n_hours, freq="h")
    rng = np.random.default_rng(0)
    cons = pd.concat(
        [
            pd.DataFrame({"building_id": b, "timestamp": idx, "is_imputed": False,
                          "meter_reading": (100 * (b + 1) + rng.random(n_hours) * 10)})
            for b in (1, 2)
        ]
    )
    buildings = pd.DataFrame({"building_id": [1, 2], "site_id": [0, 0], "primary_use": ["Office", "Education"],
                              "square_feet": [1000, 2000], "year_built": [1990, np.nan], "floor_count": [np.nan, 3]})
    weather = pd.DataFrame({"site_id": 0, "timestamp": idx, "air_temperature": 10 + rng.random(n_hours),
                            "cloud_coverage": 1.0, "dew_temperature": 5.0, "precip_depth_1_hr": 0.0,
                            "sea_level_pressure": 1010.0, "wind_direction": 90.0, "wind_speed": 2.0})
    return buildings, weather, cons


# ------------------------------------------------------------- features
def test_lag_and_rolling_features_are_exactly_what_they_claim():
    buildings, weather, cons = make_tables()
    feats = build_features(buildings, weather, cons)
    y = cons[cons["building_id"] == 1].sort_values("timestamp")["meter_reading"].to_numpy()
    row = feats[(feats["building_id"] == 1) & (feats["timestamp"] == pd.Timestamp("2016-01-01") + pd.Timedelta(hours=200))].iloc[0]
    assert row["lag_24"] == pytest.approx(np.log1p(y[176]), rel=1e-5)
    assert row["lag_168"] == pytest.approx(np.log1p(y[32]), rel=1e-5)
    # rolling window of 24 h ending 24 h before the row: positions 153..176
    assert row["roll_mean_24"] == pytest.approx(np.log1p(y[153:177]).mean(), rel=1e-5)


def test_no_leakage_features_do_not_depend_on_the_future():
    buildings, weather, cons = make_tables()
    t0 = pd.Timestamp("2016-01-01") + pd.Timedelta(hours=300)
    changed = cons.copy()
    changed.loc[changed["timestamp"] >= t0, "meter_reading"] *= 10  # rewrite the future
    a = build_features(buildings, weather, cons)
    b = build_features(buildings, weather, changed)
    cols = [c for c in a.columns if c.startswith(FEATURE_PREFIXES)]
    safe = a["timestamp"] < t0 + pd.Timedelta(hours=params.HORIZON_HOURS)  # nothing known before t0 + 24 h can change
    np.testing.assert_allclose(a.loc[safe, cols].to_numpy(), b.loc[safe, cols].to_numpy(), equal_nan=True)
    # sanity: further in the future the features DO change (the test is not vacuous)
    assert not np.allclose(a.loc[~safe, cols].to_numpy(), b.loc[~safe, cols].to_numpy(), equal_nan=True)


def test_feature_table_shape_and_types():
    buildings, weather, cons = make_tables()
    feats = build_features(buildings, weather, cons)
    assert len(feats) == len(cons)
    assert feats["primary_use"].dtype.name == "category"
    assert set(feats["is_weekend"].unique()) <= {0.0, 1.0}
    assert (feats["cooling_degree"] >= 0).all() and (feats["heating_degree"] >= 0).all()


# -------------------------------------------------------------- metrics
def test_regression_metrics_known_values():
    m = regression_metrics([100, 200], [110, 180])
    assert m["mae"] == pytest.approx(15.0)
    assert m["rmse"] == pytest.approx(np.sqrt(250))
    assert m["mape"] == pytest.approx(10.0)
    assert m["wape"] == pytest.approx(10.0)
    assert m["cv_rmse"] == pytest.approx(np.sqrt(250) / 150 * 100)
    assert m["nmbe"] == pytest.approx(10 / (2 * 150) * 100)  # measured - predicted: model under-predicts


def test_mape_ignores_near_zero_hours():
    m = regression_metrics([0.0, 100.0], [5.0, 110.0])
    assert m["mape"] == pytest.approx(10.0)


# ------------------------------------------------------------ anomalies
def make_oof(n: int = 3000, seed: int = 0) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    idx = pd.date_range("2016-04-01", periods=n, freq="h")
    frames = []
    for b in (1, 2, 3):
        res = rng.normal(0, 0.05, n)
        if b == 1:
            res[500:506] += 0.7      # 6 h of over-consumption (x2)
            res[524:530] -= 0.6      # its ECHO 24 h later, opposite sign
        if b == 2:
            res[1200:1205] -= 2.3    # 5 h outage
        if b == 3:
            res[900] += 1.5          # one-hour spike
        pred = np.full(n, 100.0)
        frames.append(pd.DataFrame({"building_id": b, "timestamp": idx, "predicted_kwh": pred,
                                    "actual_kwh": pred * np.exp(res)}))
    df = pd.concat(frames, ignore_index=True)
    df["z_score"] = residual_zscores(df)
    return df


def test_injected_anomalies_are_found_and_noise_is_not():
    ev = detect_events(make_oof())
    by_b = {b: g for b, g in ev.groupby("building_id")}
    assert set(by_b) == {1, 2, 3}, "only the 3 buildings with an injected anomaly should have events"
    first = by_b[1][by_b[1]["direction"] == "high"].iloc[0]
    assert not first["likely_echo"] and first["duration_hours"] == 6 and first["deviation_pct"] > 80
    assert by_b[2].iloc[0]["direction"] == "low" and by_b[2].iloc[0]["severity"] == "high"
    assert len(by_b[3]) == 1 and by_b[3].iloc[0]["duration_hours"] == 1  # single hour kept: extreme z


def test_echo_of_an_earlier_event_is_flagged_not_deleted():
    ev = detect_events(make_oof())
    b1 = ev[ev["building_id"] == 1]
    assert len(b1) == 2
    echo = b1[b1["direction"] == "low"].iloc[0]
    assert echo["likely_echo"] and "écho" in echo["explanation"]


def test_same_direction_event_is_never_an_echo():
    ev = pd.DataFrame({
        "building_id": [1, 1], "direction": ["high", "high"],
        "start_time": pd.to_datetime(["2016-05-01 10:00", "2016-05-02 10:00"]),
        "end_time": pd.to_datetime(["2016-05-01 12:00", "2016-05-02 12:00"]),
    })
    assert not flag_echoes(ev).any()


def test_events_merge_small_gaps_but_not_large_ones():
    idx = pd.date_range("2016-04-01", periods=100, freq="h")
    df = pd.DataFrame({"building_id": 1, "timestamp": idx, "predicted_kwh": 100.0, "actual_kwh": 100.0, "z_score": 0.0})
    for pos in (10, 11, 14, 15):             # gap of 2 missing hours: ONE event
        df.loc[pos, ["z_score", "actual_kwh"]] = [6.0, 200.0]
    for pos in (50, 51, 56, 57):             # gap of 4 hours: TWO events (each 2 h long)
        df.loc[pos, ["z_score", "actual_kwh"]] = [6.0, 200.0]
    ev = detect_events(df)
    assert len(ev) == 3
    assert ev.iloc[0]["duration_hours"] == 6


def test_z_score_is_scale_free_and_severity_bands():
    df = make_oof()
    df2 = df.assign(actual_kwh=df["actual_kwh"] * 7, predicted_kwh=df["predicted_kwh"] * 7)
    # log1p (needed so that real zero readings work) makes the score scale-free only approximately:
    # exactly when readings are >> 1 kWh, within a few percent on extreme outliers.
    np.testing.assert_allclose(residual_zscores(df), residual_zscores(df2), rtol=0.05, atol=0.05)
    sev = severity_from_z(pd.Series([3.6, 5.0, 6.9, 7.0, 20.0]))
    assert sev.tolist() == ["low", "medium", "medium", "high", "high"]
