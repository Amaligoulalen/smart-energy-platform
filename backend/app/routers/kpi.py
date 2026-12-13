"""Key Performance Indicators of the buildings (definitions: docs/kpi_dictionary.md)."""
from datetime import datetime

from fastapi import APIRouter, HTTPException, Query

from backend.app.config import settings
from backend.app.database import DbSession
from backend.app.schemas import KpiOut
from backend.app.services.kpi import compute_kpis

router = APIRouter(tags=["kpi"])


@router.get("/kpi", response_model=list[KpiOut])
def list_kpis(
    db: DbSession,
    building_id: list[int] | None = Query(None, description="Repeat to compare several buildings"),
    site_id: int | None = None,
    primary_use: str | None = None,
    start: datetime | None = None,
    end: datetime | None = None,
    tariff_per_kwh: float | None = Query(None, ge=0, description="Price of one kWh; enables estimated_cost"),
    limit: int = Query(500, ge=1, le=1000),
):
    """KPIs of several buildings at once (comparison). Previous-period trend needs both start and end."""
    if start is not None and end is not None and start > end:
        raise HTTPException(status_code=422, detail="'start' must be <= 'end'")
    tariff = tariff_per_kwh if tariff_per_kwh is not None else settings.tariff_per_kwh
    return compute_kpis(db, start, end, building_ids=building_id, site_id=site_id,
                        primary_use=primary_use, tariff=tariff, limit=limit)


@router.get("/kpi/{building_id}", response_model=KpiOut)
def get_kpi(
    building_id: int,
    db: DbSession,
    start: datetime | None = None,
    end: datetime | None = None,
    tariff_per_kwh: float | None = Query(None, ge=0),
):
    if start is not None and end is not None and start > end:
        raise HTTPException(status_code=422, detail="'start' must be <= 'end'")
    tariff = tariff_per_kwh if tariff_per_kwh is not None else settings.tariff_per_kwh
    rows = compute_kpis(db, start, end, building_ids=[building_id], tariff=tariff)
    if not rows:
        raise HTTPException(status_code=404, detail=f"No consumption for building {building_id} in this period")
    return rows[0]
