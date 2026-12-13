"""Forecasts (out-of-sample backtest) and model evaluation metrics."""
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import func, literal_column, select

from backend.app.database import DbSession
from backend.app.models import Building, Forecast, ModelMetric
from backend.app.schemas import ForecastPoint, ModelMetricOut, NextDayForecast
from backend.app.services.forecast import forecast_next_day

router = APIRouter(tags=["forecast"])

Resolution = Literal["hour", "day", "week", "month"]


# NB: declared BEFORE /forecast/{building_id}, otherwise "metrics" would be parsed as an id.
@router.get("/forecast/metrics", response_model=list[ModelMetricOut])
def get_model_metrics(
    db: DbSession,
    split: Literal["holdout", "walk_forward", "building"] | None = None,
    building_id: int | None = None,
    selected_only: bool = False,
):
    """Model comparison (holdout), monthly backtest (walk_forward) and per-building accuracy.
    CV(RMSE) <= 30 % and |NMBE| <= 10 % is the ASHRAE Guideline 14 hourly acceptance level."""
    stmt = select(ModelMetric).order_by(ModelMetric.split, ModelMetric.period.nulls_first(), ModelMetric.rmse)
    if split is not None:
        stmt = stmt.where(ModelMetric.split == split)
    if building_id is not None:
        stmt = stmt.where(ModelMetric.building_id == building_id)
    if selected_only:
        stmt = stmt.where(ModelMetric.is_selected.is_(True))
    return db.execute(stmt).scalars().all()


@router.get("/forecast/{building_id}/next-24h", response_model=NextDayForecast)
def get_next_day_forecast(building_id: int, db: DbSession):
    return forecast_next_day(db, building_id)


@router.get("/forecast/{building_id}", response_model=list[ForecastPoint])
def get_forecast(
    building_id: int,
    db: DbSession,
    start: datetime | None = None,
    end: datetime | None = None,
    resolution: Resolution = "hour",
    limit: int = Query(10000, ge=1, le=50000),
):
    """Real vs forecast consumption. Forecasts exist for the backtest months only (the first
    months of data are used to train the model)."""
    if db.get(Building, building_id) is None:
        raise HTTPException(status_code=404, detail=f"Building {building_id} not found")
    if start is not None and end is not None and start > end:
        raise HTTPException(status_code=422, detail="'start' must be <= 'end'")

    bucket = func.date_trunc(literal_column(f"'{resolution}'"), Forecast.timestamp)
    stmt = (
        select(
            bucket.label("timestamp"),
            func.sum(Forecast.actual_kwh).label("actual_kwh"),
            func.sum(Forecast.predicted_kwh).label("predicted_kwh"),
            func.avg(func.abs(Forecast.actual_kwh - Forecast.predicted_kwh)).label("mean_abs_error_kwh"),
            func.max(func.abs(Forecast.z_score)).label("max_abs_z"),
            func.count().label("n_hours"),
        )
        .where(Forecast.building_id == building_id)
        .group_by(bucket)
        .order_by(bucket)
        .limit(limit)
    )
    if start is not None:
        stmt = stmt.where(Forecast.timestamp >= start)
    if end is not None:
        stmt = stmt.where(Forecast.timestamp <= end)
    rows = [dict(r._mapping) for r in db.execute(stmt)]
    if not rows and start is None and end is None:
        raise HTTPException(status_code=404, detail="No forecast for this building: run `python -m ml.train` first")
    return rows
