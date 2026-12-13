"""KPI computation: SQL aggregates over the hourly consumption of buildings.

Definitions are documented in docs/kpi_dictionary.md.
"""
from datetime import datetime, timedelta

from sqlalchemy import and_, case, extract, func, or_, select
from sqlalchemy.orm import Session

from backend.app.models import Building, Consumption

SQFT_TO_M2 = 0.092903
NIGHT_HOURS_PER_DAY = 8          # 22:00 -> 05:59
WEEKEND_DAYS_PER_WEEK = 2


def _window(start: datetime | None, end: datetime | None) -> list:
    conds = []
    if start is not None:
        conds.append(Consumption.timestamp >= start)
    if end is not None:
        conds.append(Consumption.timestamp <= end)
    return conds


def _ratio(a, b):
    return float(a) / float(b) if a is not None and b not in (None, 0) else None


def compute_kpis(
    db: Session,
    start: datetime | None = None,
    end: datetime | None = None,
    building_ids: list[int] | None = None,
    site_id: int | None = None,
    primary_use: str | None = None,
    tariff: float | None = None,
    limit: int = 500,
    with_trend: bool = True,
) -> list[dict]:
    R, T = Consumption.meter_reading, Consumption.timestamp
    hour, isodow = extract("hour", T), extract("isodow", T)
    night = or_(hour >= 22, hour < 6)
    day = and_(hour >= 8, hour < 18)
    weekend = isodow >= 6

    filters = _window(start, end)
    if building_ids:
        filters.append(Building.building_id.in_(building_ids))
    if site_id is not None:
        filters.append(Building.site_id == site_id)
    if primary_use is not None:
        filters.append(Building.primary_use == primary_use)

    stmt = (
        select(
            Building.building_id, Building.site_id, Building.primary_use, Building.square_feet,
            func.sum(R).label("total"), func.avg(R).label("mean"), func.max(R).label("peak"),
            func.min(R).label("min"), func.count().label("n"),
            func.sum(case((Consumption.is_imputed.is_(True), 1), else_=0)).label("n_imputed"),
            func.avg(R).filter(night).label("night_mean"), func.avg(R).filter(day).label("day_mean"),
            func.avg(R).filter(weekend).label("weekend_mean"), func.avg(R).filter(~weekend).label("weekday_mean"),
        )
        .join(Consumption, Consumption.building_id == Building.building_id)
        .where(*filters)
        .group_by(Building.building_id)
        .order_by(Building.building_id)
        .limit(limit)
    )
    rows = db.execute(stmt).all()
    if not rows:
        return []

    # time of the peak: first row of each building ordered by decreasing consumption
    # (a window function works with SQLAlchemy 2.0 and 2.1, unlike DISTINCT ON helpers)
    ids = [r.building_id for r in rows]
    ranked = (
        select(
            Consumption.building_id, Consumption.timestamp,
            func.row_number().over(partition_by=Consumption.building_id, order_by=R.desc()).label("rn"),
        )
        .where(Consumption.building_id.in_(ids), *_window(start, end))
        .subquery()
    )
    peak_rows = db.execute(select(ranked.c.building_id, ranked.c.timestamp).where(ranked.c.rn == 1)).all()
    peak_time = {r.building_id: r.timestamp for r in peak_rows}

    g_min, g_max = db.execute(select(func.min(T), func.max(T))).one()
    p_start, p_end = start or g_min, end or g_max
    expected_hours = max(int((p_end - p_start) / timedelta(hours=1)) + 1, 1)

    previous = {}
    if with_trend and start is not None and end is not None:
        length = end - start
        prev = compute_kpis(
            db, start - length - timedelta(hours=1), start - timedelta(hours=1),
            building_ids=ids, with_trend=False, limit=limit,
        )
        previous = {k["building_id"]: k for k in prev}

    out = []
    for r in rows:
        trend = None
        prev_k = previous.get(r.building_id)
        if prev_k and prev_k["mean_kwh"]:
            trend = (r.mean / prev_k["mean_kwh"] - 1) * 100
        out.append(
            {
                "building_id": r.building_id, "site_id": r.site_id, "primary_use": r.primary_use,
                "period_start": p_start, "period_end": p_end,
                "total_kwh": r.total, "mean_kwh": r.mean, "peak_kwh": r.peak,
                "peak_timestamp": peak_time.get(r.building_id), "min_kwh": r.min,
                "load_factor": _ratio(r.mean, r.peak),
                "night_mean_kwh": r.night_mean, "day_mean_kwh": r.day_mean,
                "night_day_ratio": _ratio(r.night_mean, r.day_mean),
                "weekend_mean_kwh": r.weekend_mean, "weekday_mean_kwh": r.weekday_mean,
                "weekend_weekday_ratio": _ratio(r.weekend_mean, r.weekday_mean),
                "kwh_per_m2": r.total / (r.square_feet * SQFT_TO_M2),
                "n_readings": r.n, "completeness": min(r.n / expected_hours, 1.0),
                "imputed_share": r.n_imputed / r.n,
                "mean_change_vs_previous_pct": trend,
                "tariff_per_kwh": tariff,
                "estimated_cost": r.total * tariff if tariff is not None else None,
            }
        )
    return out
