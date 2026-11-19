"""Endpoints returning electricity consumption (kWh) of a building."""
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import case, func, literal_column, select

from backend.app.database import DbSession
from backend.app.models import Building, Consumption
from backend.app.schemas import ConsumptionPoint, ConsumptionRange

router = APIRouter(tags=["consumption"])

Resolution = Literal["hour", "day", "week", "month"]


def _ensure_building(db, building_id: int) -> None:
    if db.get(Building, building_id) is None:
        raise HTTPException(status_code=404, detail=f"Building {building_id} not found")


@router.get("/consumption/{building_id}", response_model=list[ConsumptionPoint])
def get_consumption(
    building_id: int,
    db: DbSession,
    start: datetime | None = Query(None, description="Inclusive, e.g. 2016-03-01T00:00:00"),
    end: datetime | None = Query(None, description="Inclusive"),
    resolution: Resolution = "day",
    limit: int = Query(10000, ge=1, le=50000),
):
    """Consumption aggregated by hour / day / week / month (ascending order)."""
    _ensure_building(db, building_id)
    if start is not None and end is not None and start > end:
        raise HTTPException(status_code=422, detail="'start' must be <= 'end'")

    # `resolution` is validated by the Literal type above, so inlining it is safe.
    bucket = func.date_trunc(literal_column(f"'{resolution}'"), Consumption.timestamp)
    stmt = (
        select(
            bucket.label("timestamp"),
            func.sum(Consumption.meter_reading).label("total_kwh"),
            func.avg(Consumption.meter_reading).label("mean_kwh"),
            func.min(Consumption.meter_reading).label("min_kwh"),
            func.max(Consumption.meter_reading).label("max_kwh"),
            func.count().label("n_readings"),
            func.sum(case((Consumption.is_imputed.is_(True), 1), else_=0)).label("n_imputed"),
        )
        .where(Consumption.building_id == building_id)
        .group_by(bucket)
        .order_by(bucket)
        .limit(limit)
    )
    if start is not None:
        stmt = stmt.where(Consumption.timestamp >= start)
    if end is not None:
        stmt = stmt.where(Consumption.timestamp <= end)

    return [dict(row._mapping) for row in db.execute(stmt)]


@router.get("/consumption/{building_id}/range", response_model=ConsumptionRange)
def get_consumption_range(building_id: int, db: DbSession):
    """First/last timestamp and number of readings (useful for date pickers)."""
    _ensure_building(db, building_id)
    row = db.execute(
        select(
            func.min(Consumption.timestamp),
            func.max(Consumption.timestamp),
            func.count(),
        ).where(Consumption.building_id == building_id)
    ).one()
    if row[2] == 0:
        raise HTTPException(status_code=404, detail=f"No consumption for building {building_id}")
    return {
        "building_id": building_id,
        "first_timestamp": row[0],
        "last_timestamp": row[1],
        "n_readings": row[2],
    }
