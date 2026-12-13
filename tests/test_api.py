"""API tests. The first ones need no database. The `db` ones need PostgreSQL up and
loaded (run the ETL first) and are skipped otherwise."""
from datetime import datetime, timedelta
from math import isfinite

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from backend.app.database import engine
from backend.app.main import app

client = TestClient(app)


# ----------------------------------------------------------- no database
def test_health():
    r = client.get("/health")
    assert r.status_code == 200 and r.json() == {"status": "ok"}


def test_openapi_lists_the_routes():
    paths = client.get("/openapi.json").json()["paths"]
    for p in ["/api/v1/buildings", "/api/v1/buildings/{building_id}",
              "/api/v1/consumption/{building_id}", "/api/v1/weather/{site_id}"]:
        assert p in paths


# ------------------------------------------------------------- database
@pytest.fixture(scope="module")
def db_loaded():
    try:
        with engine.connect() as conn:
            n = conn.execute(text("SELECT count(*) FROM electricity_consumption")).scalar()
    except Exception:
        pytest.skip("PostgreSQL not reachable")
    if not n:
        pytest.skip("Database is empty: run `python -m pipeline.run_etl` first")


@pytest.fixture(scope="module")
def first_building(db_loaded):
    return client.get("/api/v1/buildings", params={"limit": 1}).json()[0]


def test_db_health(db_loaded):
    assert client.get("/health/db").json()["database"] == "reachable"


def test_next_day_forecast_uses_latest_measurement(first_building):
    from backend.app.services.forecast import MODEL_PATH

    if not MODEL_PATH.exists():
        pytest.skip("Forecast model artifact is unavailable")
    building_id = first_building["building_id"]
    with engine.connect() as conn:
        latest = conn.execute(text(
            "SELECT max(timestamp) FROM electricity_consumption "
            "WHERE building_id = :id AND NOT is_imputed"
        ), {"id": building_id}).scalar_one()
    response = client.get(f"/api/v1/forecast/{building_id}/next-24h")
    assert response.status_code == 200, response.text
    result = response.json()
    assert datetime.fromisoformat(result["last_reading_at"]) == latest
    assert [datetime.fromisoformat(p["timestamp"]) for p in result["points"]] == [
        latest + timedelta(hours=i) for i in range(1, 25)
    ]
    assert all(isfinite(p["predicted_kwh"]) and p["predicted_kwh"] >= 0 for p in result["points"])


def test_list_and_filter_buildings(db_loaded, first_building):
    all_b = client.get("/api/v1/buildings", params={"limit": 1000}).json()
    assert len(all_b) > 0
    site = first_building["site_id"]
    by_site = client.get("/api/v1/buildings", params={"site_id": site, "limit": 1000}).json()
    assert by_site and all(b["site_id"] == site for b in by_site)
    assert site in client.get("/api/v1/sites").json()
    assert first_building["primary_use"] in client.get("/api/v1/primary-uses").json()


def test_building_404(db_loaded):
    assert client.get("/api/v1/buildings/99999").status_code == 404
    assert client.get("/api/v1/consumption/99999").status_code == 404


def test_consumption_resolutions(db_loaded, first_building):
    bid = first_building["building_id"]
    hourly = client.get(f"/api/v1/consumption/{bid}", params={"resolution": "hour"}).json()
    daily = client.get(f"/api/v1/consumption/{bid}", params={"resolution": "day"}).json()
    monthly = client.get(f"/api/v1/consumption/{bid}", params={"resolution": "month"}).json()
    assert len(hourly) > len(daily) > len(monthly) >= 1
    stamps = [p["timestamp"] for p in daily]
    assert stamps == sorted(stamps)
    assert abs(sum(p["total_kwh"] for p in hourly) - sum(p["total_kwh"] for p in monthly)) < 1e-3 * max(1, sum(p["total_kwh"] for p in hourly))


def test_consumption_date_filter_and_validation(db_loaded, first_building):
    bid = first_building["building_id"]
    rng = client.get(f"/api/v1/consumption/{bid}/range").json()
    assert rng["n_readings"] > 0
    r = client.get(f"/api/v1/consumption/{bid}", params={"start": "2016-03-01T00:00:00", "end": "2016-03-02T23:00:00", "resolution": "hour"})
    assert r.status_code == 200 and len(r.json()) <= 48
    assert client.get(f"/api/v1/consumption/{bid}", params={"start": "2016-05-01", "end": "2016-04-01"}).status_code == 422
    assert client.get(f"/api/v1/consumption/{bid}", params={"resolution": "minute"}).status_code == 422


def test_weather(db_loaded, first_building):
    site = first_building["site_id"]
    r = client.get(f"/api/v1/weather/{site}", params={"resolution": "day"})
    assert r.status_code == 200 and len(r.json()) > 300
    assert "air_temperature" in r.json()[0]
    assert client.get("/api/v1/weather/999").status_code == 404


# ------------------------------------------- ML endpoints (need `python -m ml.train`)
@pytest.fixture(scope="module")
def ml_loaded(db_loaded):
    with engine.connect() as conn:
        n = conn.execute(text("SELECT count(*) FROM forecasts")).scalar()
    if not n:
        pytest.skip("No forecasts: run `python -m ml.train` first")


@pytest.fixture(scope="module")
def forecast_building(ml_loaded):
    with engine.connect() as conn:
        return conn.execute(text("SELECT building_id FROM forecasts ORDER BY building_id LIMIT 1")).scalar()


def test_kpi_single_building_is_consistent_with_consumption(db_loaded, first_building):
    bid = first_building["building_id"]
    kpi = client.get(f"/api/v1/kpi/{bid}").json()
    monthly = client.get(f"/api/v1/consumption/{bid}", params={"resolution": "month"}).json()
    assert kpi["total_kwh"] == pytest.approx(sum(p["total_kwh"] for p in monthly), rel=1e-9)
    assert kpi["peak_kwh"] >= kpi["mean_kwh"] >= kpi["min_kwh"] > 0
    assert 0 < kpi["load_factor"] <= 1 and 0 < kpi["completeness"] <= 1
    assert kpi["estimated_cost"] is None            # no tariff given
    with_tariff = client.get(f"/api/v1/kpi/{bid}", params={"tariff_per_kwh": 0.5}).json()
    assert with_tariff["estimated_cost"] == pytest.approx(kpi["total_kwh"] * 0.5)


def test_kpi_comparison_filters_and_trend(db_loaded, first_building):
    site = first_building["site_id"]
    rows = client.get("/api/v1/kpi", params={"site_id": site}).json()
    assert rows and all(r["site_id"] == site for r in rows)
    r = client.get("/api/v1/kpi", params={"site_id": site, "start": "2016-05-01T00:00:00", "end": "2016-05-31T23:00:00"}).json()
    assert r and r[0]["mean_change_vs_previous_pct"] is not None   # previous period available
    assert client.get("/api/v1/kpi/99999").status_code == 404
    assert client.get("/api/v1/kpi/1", params={"start": "2016-05-01", "end": "2016-04-01"}).status_code == 422


def test_model_metrics(ml_loaded):
    r = client.get("/api/v1/forecast/metrics", params={"split": "holdout"})
    assert r.status_code == 200          # "metrics" must not be parsed as a building id
    rows = r.json()
    assert sum(m["is_selected"] for m in rows) == 1
    assert {"seasonal_naive_168h", "ridge"} <= {m["model_name"] for m in rows}
    selected = [m for m in client.get("/api/v1/forecast/metrics", params={"selected_only": True}).json()]
    assert all(m["is_selected"] for m in selected)


def test_forecast_endpoint(forecast_building):
    r = client.get(f"/api/v1/forecast/{forecast_building}", params={"resolution": "day"})
    assert r.status_code == 200
    pts = r.json()
    assert len(pts) > 100 and [p["timestamp"] for p in pts] == sorted(p["timestamp"] for p in pts)
    assert all(p["n_hours"] <= 24 and p["actual_kwh"] > 0 and p["predicted_kwh"] > 0 for p in pts)
    assert client.get("/api/v1/forecast/99999").status_code == 404


def test_anomalies_endpoints(ml_loaded):
    default = client.get("/api/v1/anomalies", params={"limit": 1000}).json()
    with_echoes = client.get("/api/v1/anomalies", params={"limit": 1000, "include_echoes": True}).json()
    if not with_echoes:
        pytest.skip("No anomaly events: run `python -m ml.anomaly_detection`")
    assert all(not a["likely_echo"] for a in default) and len(with_echoes) >= len(default)
    summary = client.get("/api/v1/anomalies/summary").json()
    assert summary["total"] == sum(summary["by_severity"].values())
    assert summary["total"] >= len(default)
    high = client.get("/api/v1/anomalies", params={"severity": "high", "limit": 1000}).json()
    assert all(a["severity"] == "high" for a in high)
    filtered_summary = client.get("/api/v1/anomalies/summary", params={"severity": "high", "direction": "high"}).json()
    assert set(filtered_summary["by_severity"]) <= {"high"}
    assert set(filtered_summary["by_direction"]) <= {"high"}
    assert filtered_summary["total"] <= summary["by_severity"].get("high", 0)
    one = default[0]
    by_building = client.get("/api/v1/anomalies", params={"building_id": one["building_id"]}).json()
    assert by_building and all(a["building_id"] == one["building_id"] for a in by_building)
    assert client.get("/api/v1/anomalies", params={"severity": "extreme"}).status_code == 422


def test_recommendations_endpoint(db_loaded, first_building):
    bid = first_building["building_id"]
    r = client.get(f"/api/v1/recommendations/{bid}", params={"tariff_per_kwh": 0.1})
    assert r.status_code == 200
    body = r.json()
    assert body["disclaimer"] and body["recommendations"]
    assert all(rec["code"] and rec["title"] and "evidence" in rec for rec in body["recommendations"])
    assert client.get("/api/v1/recommendations/99999").status_code == 404
