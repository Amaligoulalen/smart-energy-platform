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


# ----------------------------------------------------------------- KPI
class KpiOut(BaseModel):
    building_id: int
    site_id: int
    primary_use: str
    period_start: datetime
    period_end: datetime
    total_kwh: float
    mean_kwh: float
    peak_kwh: float
    peak_timestamp: datetime | None = None
    min_kwh: float
    load_factor: float | None = None
    night_mean_kwh: float | None = None
    day_mean_kwh: float | None = None
    night_day_ratio: float | None = None
    weekend_mean_kwh: float | None = None
    weekday_mean_kwh: float | None = None
    weekend_weekday_ratio: float | None = None
    kwh_per_m2: float
    n_readings: int
    completeness: float
    imputed_share: float
    mean_change_vs_previous_pct: float | None = None
    tariff_per_kwh: float | None = None
    estimated_cost: float | None = None


# ------------------------------------------------------------ forecasts
class ForecastPoint(BaseModel):
    """Actual vs forecast consumption for one time bucket (kWh summed over the bucket)."""

    timestamp: datetime
    actual_kwh: float
    predicted_kwh: float
    mean_abs_error_kwh: float
    max_abs_z: float | None = None
    n_hours: int


class PredictedHour(BaseModel):
    timestamp: datetime
    predicted_kwh: float


class NextDayForecast(BaseModel):
    building_id: int
    last_reading_at: datetime
    generated_at: datetime
    model_name: str
    weather_hours: int
    readings_last_day: int
    points: list[PredictedHour]


class ModelMetricOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    model_name: str
    split: str
    period: str | None = None
    building_id: int | None = None
    n_obs: int
    mae: float | None = None
    rmse: float | None = None
    mape: float | None = None
    wape: float | None = None
    cv_rmse: float | None = None
    nmbe: float | None = None
    is_selected: bool
    run_at: datetime


# ------------------------------------------------------------ anomalies
class AnomalyOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    anomaly_id: int
    building_id: int
    start_time: datetime
    end_time: datetime
    peak_time: datetime
    duration_hours: int
    direction: str
    severity: str
    peak_z: float
    deviation_pct: float
    excess_kwh: float
    iforest_confirmed: bool
    likely_echo: bool
    explanation: str


class AnomalySummary(BaseModel):
    total: int
    by_severity: dict[str, int]
    by_direction: dict[str, int]
    excess_kwh_high: float
    buildings_affected: int


# ------------------------------------------------------ recommendations
class RecommendationOut(BaseModel):
    code: str
    severity: str  # critical | warning | info
    title: str
    message: str
    evidence: dict
    estimated_saving_kwh: float | None = None
    estimated_saving_cost: float | None = None
    assumption: str | None = None


class RecommendationsResponse(BaseModel):
    building_id: int
    period_start: datetime
    period_end: datetime
    recommendations: list[RecommendationOut]
    disclaimer: str
