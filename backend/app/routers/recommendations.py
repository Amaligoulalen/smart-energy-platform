"""Explainable recommendations for a building (business rules on KPIs and anomalies)."""
from datetime import datetime

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import select

from backend.app.config import settings
from backend.app.database import DbSession
from backend.app.models import Anomaly, Building
from backend.app.schemas import RecommendationsResponse
from backend.app.services.kpi import compute_kpis
from backend.app.services.recommendations import DISCLAIMER, build_recommendations

router = APIRouter(tags=["recommendations"])


@router.get("/recommendations/{building_id}", response_model=RecommendationsResponse)
def get_recommendations(
    building_id: int,
    db: DbSession,
    start: datetime | None = None,
    end: datetime | None = None,
    tariff_per_kwh: float | None = Query(None, ge=0),
):
    if db.get(Building, building_id) is None:
        raise HTTPException(status_code=404, detail=f"Building {building_id} not found")
    if start is not None and end is not None and start > end:
        raise HTTPException(status_code=422, detail="'start' must be <= 'end'")
    tariff = tariff_per_kwh if tariff_per_kwh is not None else settings.tariff_per_kwh

    rows = compute_kpis(db, start, end, building_ids=[building_id], tariff=tariff)
    if not rows:
        raise HTTPException(status_code=404, detail=f"No consumption for building {building_id} in this period")
    kpi = rows[0]

    conds = [Anomaly.building_id == building_id, Anomaly.likely_echo.is_(False),
             Anomaly.end_time >= kpi["period_start"], Anomaly.start_time <= kpi["period_end"]]
    anomalies = [
        {c: getattr(a, c) for c in ("direction", "severity", "excess_kwh", "start_time", "likely_echo")}
        for a in db.execute(select(Anomaly).where(*conds)).scalars()
    ]
    return {
        "building_id": building_id, "period_start": kpi["period_start"], "period_end": kpi["period_end"],
        "recommendations": build_recommendations(kpi, anomalies, tariff), "disclaimer": DISCLAIMER,
    }
