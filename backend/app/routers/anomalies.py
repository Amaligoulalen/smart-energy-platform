"""Unusual-consumption events detected by the ML module (python -m ml.anomaly_detection)."""
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Query
from sqlalchemy import func, select

from backend.app.database import DbSession
from backend.app.models import Anomaly, Building
from backend.app.schemas import AnomalyOut, AnomalySummary

router = APIRouter(tags=["anomalies"])

Severity = Literal["low", "medium", "high"]
Direction = Literal["high", "low"]


def _filters(building_id, site_id, severity, direction, start, end, include_echoes) -> list:
    conds = []
    if building_id is not None:
        conds.append(Anomaly.building_id == building_id)
    if site_id is not None:
        conds.append(Anomaly.building_id.in_(select(Building.building_id).where(Building.site_id == site_id)))
    if severity is not None:
        conds.append(Anomaly.severity == severity)
    if direction is not None:
        conds.append(Anomaly.direction == direction)
    if start is not None:
        conds.append(Anomaly.end_time >= start)      # overlaps the window
    if end is not None:
        conds.append(Anomaly.start_time <= end)
    if not include_echoes:
        conds.append(Anomaly.likely_echo.is_(False))
    return conds


# Declared before any "/anomalies/{...}" route.
@router.get("/anomalies/summary", response_model=AnomalySummary)
def anomalies_summary(
    db: DbSession,
    building_id: int | None = None,
    site_id: int | None = None,
    severity: Severity | None = None,
    direction: Direction | None = None,
    start: datetime | None = None,
    end: datetime | None = None,
    include_echoes: bool = False,
):
    """Counts for dashboard cards."""
    conds = _filters(building_id, site_id, severity, direction, start, end, include_echoes)
    rows = db.execute(
        select(Anomaly.severity, Anomaly.direction, func.count(), func.coalesce(func.sum(Anomaly.excess_kwh), 0.0),
               func.count(func.distinct(Anomaly.building_id)))
        .where(*conds).group_by(Anomaly.severity, Anomaly.direction)
    ).all()
    by_sev: dict[str, int] = {}
    by_dir: dict[str, int] = {}
    excess_high = 0.0
    for sev, event_direction, n, excess, _ in rows:
        by_sev[sev] = by_sev.get(sev, 0) + n
        by_dir[event_direction] = by_dir.get(event_direction, 0) + n
        if event_direction == "high":
            excess_high += float(excess)
    n_buildings = db.execute(select(func.count(func.distinct(Anomaly.building_id))).where(*conds)).scalar() or 0
    return {"total": sum(by_sev.values()), "by_severity": by_sev, "by_direction": by_dir,
            "excess_kwh_high": excess_high, "buildings_affected": n_buildings}


@router.get("/anomalies", response_model=list[AnomalyOut])
def list_anomalies(
    db: DbSession,
    building_id: int | None = None,
    site_id: int | None = None,
    severity: Severity | None = None,
    direction: Direction | None = None,
    start: datetime | None = None,
    end: datetime | None = None,
    include_echoes: bool = Query(False, description="Also return events flagged as echoes of an earlier event"),
    limit: int = Query(200, ge=1, le=1000),
    offset: int = Query(0, ge=0),
):
    """Events, most recent first. `direction=high` = consumption above forecast, `low` = below."""
    stmt = (
        select(Anomaly)
        .where(*_filters(building_id, site_id, severity, direction, start, end, include_echoes))
        .order_by(Anomaly.start_time.desc(), Anomaly.anomaly_id)
        .limit(limit).offset(offset)
    )
    return db.execute(stmt).scalars().all()
