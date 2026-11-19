"""API tests. The first ones need no database. The `db` ones need PostgreSQL up and
loaded (run the ETL first) and are skipped otherwise."""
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
