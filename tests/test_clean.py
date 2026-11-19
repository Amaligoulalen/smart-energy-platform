"""Unit tests of the cleaning rules (no database, no data files needed)."""
import numpy as np
import pandas as pd

from pipeline.clean import (
    clean_buildings,
    clean_electricity,
    clean_weather,
    convert_site0_units,
    run_lengths,
    zero_run_lengths,
)

HOURS = pd.date_range("2016-01-01", periods=100, freq="h")


def make_elec(building_id: int, values, drop_hours=()) -> pd.DataFrame:
    df = pd.DataFrame({"building_id": building_id, "timestamp": HOURS, "meter_reading": values})
    return df.drop(index=list(drop_hours)).reset_index(drop=True)


def test_run_lengths():
    assert run_lengths(np.array([False, True, True, False, True])).tolist() == [0, 2, 2, 0, 1]
    assert run_lengths(np.array([False, False])).tolist() == [0, 0]


def test_zero_run_lengths_nan_is_not_zero():
    values = np.array([0, 0, np.nan, 0, 5.0])
    assert zero_run_lengths(values).tolist() == [2, 2, 0, 1, 0]


def test_duplicates_and_negatives():
    values = np.full(100, 10.0)
    values[3] = -4.0
    df = pd.concat([make_elec(1, values), make_elec(1, values).iloc[:5]])  # 5 duplicated rows
    out, stats = clean_electricity(df)
    assert stats["duplicates_removed"] == 5
    assert stats["negative_set_missing"] == 1
    # the negative hour (1 h gap) is interpolated and flagged
    row = out[out["timestamp"] == HOURS[3]].iloc[0]
    assert row["is_imputed"] and row["meter_reading"] == 10.0
    assert (out["meter_reading"] >= 0).all()


def test_short_gap_is_interpolated_and_flagged():
    values = np.arange(100, dtype=float) + 1
    out, stats = clean_electricity(make_elec(1, values, drop_hours=[10, 11, 12]), max_gap_hours=6)
    filled = out[out["is_imputed"]]
    assert len(filled) == 3 == stats["imputed_rows"]
    assert filled["meter_reading"].tolist() == [11.0, 12.0, 13.0]  # linear between 10 and 14
    assert len(out) == 100


def test_long_gap_is_left_entirely_missing():
    values = np.arange(100, dtype=float) + 1
    out, _ = clean_electricity(make_elec(1, values, drop_hours=range(30, 41)), max_gap_hours=6)  # 11 h gap
    assert not out["timestamp"].between(HOURS[30], HOURS[40]).any()
    assert not out["is_imputed"].any()


def test_no_extrapolation_at_the_edges():
    a = make_elec(1, np.full(100, 5.0))
    b = make_elec(2, np.full(100, 7.0), drop_hours=[0, 1, 2, 98, 99])
    out, _ = clean_electricity(pd.concat([a, b]), max_gap_hours=6)
    b_out = out[out["building_id"] == 2]
    assert len(b_out) == 95 and not b_out["is_imputed"].any()


def test_long_zero_streak_removed_short_kept():
    values = np.full(100, 8.0)
    values[50:80] = 0.0  # 30 h of zeros  -> removed (> 24 h)
    values[5:10] = 0.0   # 5 h of zeros   -> kept as real zeros
    out, stats = clean_electricity(make_elec(1, values), max_zero_run_hours=24)
    assert stats["zero_streak_set_missing"] == 30
    assert not out["timestamp"].between(HOURS[50], HOURS[79]).any()
    kept = out[out["timestamp"].between(HOURS[5], HOURS[9])]
    assert (kept["meter_reading"] == 0).all() and not kept["is_imputed"].any()


def test_site0_conversion_only_touches_site0():
    buildings = pd.DataFrame({"building_id": [1, 2], "site_id": [0, 3]})
    elec = pd.DataFrame({"building_id": [1, 2], "meter_reading": [1000.0, 1000.0]})
    out, n = convert_site0_units(elec, buildings, factor=0.5)
    assert out["meter_reading"].tolist() == [500.0, 1000.0] and n == 1


def test_clean_weather_negative_precip_duplicates_and_gaps():
    idx = pd.date_range("2016-01-01", periods=48, freq="h")
    w = pd.DataFrame({"site_id": 0, "timestamp": idx, "air_temperature": np.linspace(0, 47, 48)})
    for col in ["cloud_coverage", "dew_temperature", "sea_level_pressure", "wind_direction", "wind_speed"]:
        w[col] = 1.0
    w["precip_depth_1_hr"] = 0.0
    w.loc[5, "precip_depth_1_hr"] = -1.0
    w.loc[10:12, "air_temperature"] = np.nan        # 3 h gap  -> interpolated
    w.loc[20:30, "wind_speed"] = np.nan             # 11 h gap -> stays missing
    w = pd.concat([w, w.iloc[:2]])                  # 2 duplicates
    out, stats = clean_weather(w, max_gap_hours=6)
    assert stats["duplicates_removed"] == 2 and stats["negative_precip_set_zero"] == 1
    assert out["precip_depth_1_hr"].min() == 0
    assert out["air_temperature"].isna().sum() == 0
    assert out["wind_speed"].isna().sum() == 11


def test_clean_buildings_keeps_missing_as_null():
    df = pd.DataFrame(
        {
            "site_id": [0, 0, 1],
            "building_id": [1, 1, 2],
            "primary_use": [" Office", " Office", "Education"],
            "square_feet": [1000, 1000, 5000],
            "year_built": [np.nan, np.nan, 1990.0],
            "floor_count": [np.nan, np.nan, np.nan],
        }
    )
    out = clean_buildings(df)
    assert len(out) == 2 and out["primary_use"].tolist() == ["Office", "Education"]
    assert out["year_built"].isna().tolist() == [True, False]
