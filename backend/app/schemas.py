"""Pydantic response models (what the API returns as JSON)."""
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class BuildingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    building_id: int
    site_id: int
    primary_use: str
    square_feet: int
    year_built: int | None = None
    floor_count: int | None = None


class ConsumptionPoint(BaseModel):
    """One time bucket (hour/day/week/month) of consumption, in kWh."""

    timestamp: datetime
    total_kwh: float
    mean_kwh: float
    min_kwh: float
    max_kwh: float
    n_readings: int
    n_imputed: int


class ConsumptionRange(BaseModel):
    building_id: int
    first_timestamp: datetime
    last_timestamp: datetime
    n_readings: int


class WeatherPoint(BaseModel):
    timestamp: datetime
    air_temperature: float | None = None
    cloud_coverage: float | None = None
    dew_temperature: float | None = None
    precip_depth_1_hr: float | None = None
    sea_level_pressure: float | None = None
    wind_direction: float | None = None
    wind_speed: float | None = None
