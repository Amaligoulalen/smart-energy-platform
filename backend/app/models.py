"""ORM models. They mirror sql/schema.sql (which is the reference DDL)."""
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, SmallInteger, String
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
