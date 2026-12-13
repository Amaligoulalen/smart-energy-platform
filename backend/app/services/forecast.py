"""On-demand forecasting using data available at the last measured hour."""
from datetime import datetime, timedelta, timezone
from functools import lru_cache
import logging

import joblib
import numpy as np
import pandas as pd
from fastapi import HTTPException
from sqlalchemy import func, select

from backend.app.database import DbSession
from backend.app.models import Building, Consumption, WeatherObservation
from ml import features, params
from ml.train import MODELS_DIR, predict_kwh

log = logging.getLogger(__name__)
MODEL_PATH = MODELS_DIR / "forecast_model.joblib"


@lru_cache(maxsize=1)
def load_artifact(modified_ns: int):
    artifact = joblib.load(MODEL_PATH)
    if artifact["features"] != features.FEATURE_COLUMNS or artifact["horizon_hours"] != params.HORIZON_HOURS:
        raise ValueError("Incompatible forecast model")
    return artifact


def forecast_next_day(db: DbSession, building_id: int) -> dict:
    building = db.get(Building, building_id)
    if building is None:
        raise HTTPException(404, "Bâtiment introuvable.")
    meter = Consumption
    latest = db.scalar(select(func.max(meter.timestamp)).where(
        meter.building_id == building_id, meter.is_imputed.is_(False),
    ))
    if latest is None:
        raise HTTPException(422, "Aucun relevé électrique mesuré pour ce bâtiment.")

    horizon = params.HORIZON_HOURS
    lookback = horizon + max(params.LAGS_HOURS + params.ROLLING_WINDOWS_HOURS)
    start = latest - timedelta(hours=lookback - 1)
    readings = db.execute(select(meter.timestamp, meter.meter_reading, meter.is_imputed).where(
        meter.building_id == building_id, meter.timestamp.between(start, latest),
    )).all()
    consumption = pd.DataFrame(readings, columns=["timestamp", "meter_reading", "is_imputed"])
    consumption["building_id"] = building_id
    previous_day = consumption["timestamp"] > latest - timedelta(hours=horizon)
    if previous_day.sum() < horizon // 2:
        raise HTTPException(422, "Historique insuffisant sur les 24 dernières heures de relevés.")

    weather_columns = [name for name in features.WEATHER_FEATURES if name != "temp_roll_24"]
    weather_model = WeatherObservation
    records = db.execute(select(weather_model.site_id, weather_model.timestamp, *[
        getattr(weather_model, name) for name in weather_columns
    ]).where(weather_model.site_id == building.site_id, weather_model.timestamp.between(start, latest))).all()
    weather = pd.DataFrame(records, columns=["site_id", "timestamp", *weather_columns])
    if not weather.empty:
        # Persistence proxy: no weather observations after the reading cutoff.
        weather["timestamp"] += timedelta(hours=horizon)
    metadata = pd.DataFrame([{key: getattr(building, key) for key in (
        "building_id", "site_id", "primary_use", "square_feet", "year_built", "floor_count",
    )}])
    frame = features.build_features(metadata, weather, consumption, future_hours=horizon)
    future = frame.loc[frame["timestamp"] > latest].copy()

    try:
        artifact = load_artifact(MODEL_PATH.stat().st_mtime_ns)
        future["primary_use"] = pd.Categorical(
            future["primary_use"], categories=artifact["primary_use_categories"],
        )
        predictions = predict_kwh(artifact["model"], future)
        if len(predictions) != horizon or not np.isfinite(predictions).all():
            raise ValueError("Invalid forecast")
    except Exception as exc:
        log.exception("Could not run consumption model")
        raise HTTPException(503, "Le modèle de prévision est indisponible.") from exc

    return {
        "building_id": building_id,
        "last_reading_at": latest,
        "generated_at": datetime.now(timezone.utc),
        "model_name": artifact["model_name"],
        "weather_hours": int(future["air_temperature"].notna().sum()),
        "readings_last_day": int(previous_day.sum()),
        "points": [
            {"timestamp": timestamp, "predicted_kwh": float(value)}
            for timestamp, value in zip(future["timestamp"], predictions, strict=True)
        ],
    }
