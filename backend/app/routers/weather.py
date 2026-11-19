"""Endpoints returning weather observations of a site."""
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import func, literal_column, select

from backend.app.database import DbSession
from backend.app.models import WeatherObservation as W
from backend.app.schemas import WeatherPoint

router = APIRouter(tags=["weather"])

Resolution = Literal["hour", "day", "week", "month"]


@router.get("/weather/{site_id}", response_model=list[WeatherPoint])
def get_weather(
    site_id: int,
    db: DbSession,
    start: datetime | None = None,
    end: datetime | None = None,
    resolution: Resolution = "day",
    limit: int = Query(10000, ge=1, le=50000),
):
    """Weather of a site. Averages per bucket (precipitation is summed)."""
    exists = db.execute(select(W.site_id).where(W.site_id == site_id).limit(1)).first()
    if exists is None:
        raise HTTPException(status_code=404, detail=f"No weather for site {site_id}")
    if start is not None and end is not None and start > end:
        raise HTTPException(status_code=422, detail="'start' must be <= 'end'")

    bucket = func.date_trunc(literal_column(f"'{resolution}'"), W.timestamp)
    stmt = (
        select(
            bucket.label("timestamp"),
            func.avg(W.air_temperature).label("air_temperature"),
            func.avg(W.cloud_coverage).label("cloud_coverage"),
            func.avg(W.dew_temperature).label("dew_temperature"),
            func.sum(W.precip_depth_1_hr).label("precip_depth_1_hr"),
            func.avg(W.sea_level_pressure).label("sea_level_pressure"),
            func.avg(W.wind_direction).label("wind_direction"),
            func.avg(W.wind_speed).label("wind_speed"),
        )
        .where(W.site_id == site_id)
        .group_by(bucket)
        .order_by(bucket)
        .limit(limit)
    )
    if start is not None:
        stmt = stmt.where(W.timestamp >= start)
    if end is not None:
        stmt = stmt.where(W.timestamp <= end)

    return [dict(row._mapping) for row in db.execute(stmt)]
