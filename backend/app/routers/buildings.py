"""Endpoints about buildings, sites and usage types."""
from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import select

from backend.app.database import DbSession
from backend.app.models import Building
from backend.app.schemas import BuildingOut

router = APIRouter(tags=["buildings"])


@router.get("/sites", response_model=list[int])
def list_sites(db: DbSession):
    """Distinct site ids that have at least one building loaded."""
    stmt = select(Building.site_id).distinct().order_by(Building.site_id)
    return list(db.execute(stmt).scalars().all())


@router.get("/primary-uses", response_model=list[str])
def list_primary_uses(db: DbSession):
    """Distinct building usage types (Education, Office, ...)."""
    stmt = select(Building.primary_use).distinct().order_by(Building.primary_use)
    return list(db.execute(stmt).scalars().all())


@router.get("/buildings", response_model=list[BuildingOut])
def list_buildings(
    db: DbSession,
    site_id: int | None = None,
    primary_use: str | None = None,
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
):
    stmt = select(Building).order_by(Building.building_id)
    if site_id is not None:
        stmt = stmt.where(Building.site_id == site_id)
    if primary_use is not None:
        stmt = stmt.where(Building.primary_use == primary_use)
    stmt = stmt.limit(limit).offset(offset)
    return db.execute(stmt).scalars().all()


@router.get("/buildings/{building_id}", response_model=BuildingOut)
def get_building(building_id: int, db: DbSession):
    building = db.get(Building, building_id)
    if building is None:
        raise HTTPException(status_code=404, detail=f"Building {building_id} not found")
    return building
