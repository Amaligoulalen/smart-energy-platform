"""ORM models. They mirror sql/schema.sql (which is the reference DDL)."""
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, SmallInteger, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.database import Base


class Building(Base):
    __tablename__ = "buildings"

    building_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    site_id: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    primary_use: Mapped[str] = mapped_column(String(50), nullable=False)
    square_feet: Mapped[int] = mapped_column(Integer, nullable=False)
    year_built: Mapped[int | None] = mapped_column(SmallInteger)
    floor_count: Mapped[int | None] = mapped_column(SmallInteger)


class WeatherObservation(Base):
    __tablename__ = "weather"

    site_id: Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime, primary_key=True)
    air_temperature: Mapped[float | None] = mapped_column(Float)
    cloud_coverage: Mapped[float | None] = mapped_column(Float)
    dew_temperature: Mapped[float | None] = mapped_column(Float)
    precip_depth_1_hr: Mapped[float | None] = mapped_column(Float)
    sea_level_pressure: Mapped[float | None] = mapped_column(Float)
    wind_direction: Mapped[float | None] = mapped_column(Float)
    wind_speed: Mapped[float | None] = mapped_column(Float)


class Consumption(Base):
    """Hourly electricity consumption (meter 0), in kWh."""

    __tablename__ = "electricity_consumption"

    building_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("buildings.building_id"), primary_key=True
    )
    timestamp: Mapped[datetime] = mapped_column(DateTime, primary_key=True)
    meter_reading: Mapped[float] = mapped_column(Float, nullable=False)
    is_imputed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class Forecast(Base):
    """Out-of-sample hourly forecast next to the real value (walk-forward backtest)."""

    __tablename__ = "forecasts"

    building_id: Mapped[int] = mapped_column(Integer, ForeignKey("buildings.building_id"), primary_key=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime, primary_key=True)
    model_name: Mapped[str] = mapped_column(String(50), nullable=False)
    actual_kwh: Mapped[float] = mapped_column(Float, nullable=False)
    predicted_kwh: Mapped[float] = mapped_column(Float, nullable=False)
    z_score: Mapped[float | None] = mapped_column(Float)


class Anomaly(Base):
    """One unusual-consumption event (consecutive abnormal hours merged)."""

    __tablename__ = "anomalies"

    anomaly_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    building_id: Mapped[int] = mapped_column(Integer, ForeignKey("buildings.building_id"), nullable=False)
    start_time: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    end_time: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    peak_time: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    duration_hours: Mapped[int] = mapped_column(Integer, nullable=False)
    direction: Mapped[str] = mapped_column(String(4), nullable=False)
    severity: Mapped[str] = mapped_column(String(6), nullable=False)
    peak_z: Mapped[float] = mapped_column(Float, nullable=False)
    deviation_pct: Mapped[float] = mapped_column(Float, nullable=False)
    excess_kwh: Mapped[float] = mapped_column(Float, nullable=False)
    iforest_confirmed: Mapped[bool] = mapped_column(Boolean, nullable=False)
    likely_echo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    method: Mapped[str] = mapped_column(String(50), nullable=False)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)


class ModelMetric(Base):
    __tablename__ = "model_metrics"

    metric_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    run_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    model_name: Mapped[str] = mapped_column(String(50), nullable=False)
    split: Mapped[str] = mapped_column(String(20), nullable=False)
    period: Mapped[str | None] = mapped_column(String(20))
    building_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("buildings.building_id"))
    n_obs: Mapped[int] = mapped_column(Integer, nullable=False)
    mae: Mapped[float | None] = mapped_column(Float)
    rmse: Mapped[float | None] = mapped_column(Float)
    mape: Mapped[float | None] = mapped_column(Float)
    wape: Mapped[float | None] = mapped_column(Float)
    cv_rmse: Mapped[float | None] = mapped_column(Float)
    nmbe: Mapped[float | None] = mapped_column(Float)
    is_selected: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
