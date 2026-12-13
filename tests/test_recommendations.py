"""Rules engine tests (pure Python, no database)."""
from datetime import datetime

from backend.app.services.recommendations import build_recommendations

BASE = {
    "primary_use": "Education", "n_readings": 720, "load_factor": 0.8, "peak_kwh": 1250.0, "mean_kwh": 1000.0,
    "night_day_ratio": 0.5, "night_mean_kwh": 500.0, "day_mean_kwh": 1000.0,
    "weekend_weekday_ratio": 0.5, "weekend_mean_kwh": 500.0, "weekday_mean_kwh": 1000.0,
    "mean_change_vs_previous_pct": None, "completeness": 1.0, "imputed_share": 0.0,
}


def codes(recs):
    return [r["code"] for r in recs]


def test_nothing_to_report_when_no_rule_fires():
    assert codes(build_recommendations(BASE, [])) == ["NOTHING_TO_REPORT"]


def test_night_load_rule_with_explicit_saving_estimate_and_cost():
    kpi = {**BASE, "night_day_ratio": 0.9, "night_mean_kwh": 900.0}
    recs = build_recommendations(kpi, [], tariff=0.1)
    r = next(x for x in recs if x["code"] == "HIGH_NIGHT_LOAD")
    # (900 - 0.6 * 1000) kWh x 720 h x 8/24 = 72 000 kWh
    assert r["estimated_saving_kwh"] == 72000.0 and abs(r["estimated_saving_cost"] - 7200.0) < 1e-6
    assert r["assumption"] and r["evidence"]["night_day_ratio"] == 0.9


def test_rules_ignore_usages_that_are_not_weekday_scheduled():
    kpi = {**BASE, "primary_use": "Lodging/residential", "night_day_ratio": 0.95, "weekend_weekday_ratio": 1.0}
    assert codes(build_recommendations(kpi, [])) == ["NOTHING_TO_REPORT"]


def _event(direction, severity, echo=False):
    return {"direction": direction, "severity": severity, "excess_kwh": 500.0,
            "start_time": datetime(2016, 6, 2, 13), "likely_echo": echo}


def test_high_severity_overconsumption_is_critical_and_comes_first():
    kpi = {**BASE, "mean_change_vs_previous_pct": 20.0}
    recs = build_recommendations(kpi, [_event("high", "high")])
    assert recs[0]["code"] == "OVERCONSUMPTION_EVENTS" and recs[0]["severity"] == "critical"
    assert "RISING_TREND" in codes(recs)


def test_echoes_and_low_severity_events_do_not_raise_alerts():
    recs = build_recommendations(BASE, [_event("high", "high", echo=True), _event("high", "low")])
    assert codes(recs) == ["NOTHING_TO_REPORT"]


def test_underconsumption_and_data_quality_are_informational():
    kpi = {**BASE, "completeness": 0.7}
    recs = build_recommendations(kpi, [_event("low", "medium")])
    assert {"UNDERCONSUMPTION_EVENTS", "DATA_QUALITY"} <= set(codes(recs))
    assert all(r["severity"] == "info" for r in recs)


def test_peaky_load_rule():
    assert "PEAKY_LOAD" in codes(build_recommendations({**BASE, "load_factor": 0.2}, []))
