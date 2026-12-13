"""FastAPI application entry point.

Run (from the repository root):
    uvicorn backend.app.main:app --reload
Docs:  http://127.0.0.1:8000/docs
"""
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from backend.app.config import settings
from backend.app.database import DbSession
from backend.app.routers import anomalies, buildings, consumption, forecast, kpi, recommendations, weather

app = FastAPI(
    title="Smart Energy Platform API",
    version="0.1.0",
    description="Read-only API on hourly electricity consumption of buildings "
    "(ASHRAE Great Energy Predictor III subset), site weather, KPIs, forecasts, "
    "anomalies and explainable recommendations.",
)

# Allow the web frontend (Next.js dev server) to call the API from the browser.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_methods=["*"],
    allow_headers=["*"],
)

API_PREFIX = "/api/v1"
app.include_router(buildings.router, prefix=API_PREFIX)
app.include_router(consumption.router, prefix=API_PREFIX)
app.include_router(weather.router, prefix=API_PREFIX)
app.include_router(kpi.router, prefix=API_PREFIX)
app.include_router(forecast.router, prefix=API_PREFIX)
app.include_router(anomalies.router, prefix=API_PREFIX)
app.include_router(recommendations.router, prefix=API_PREFIX)


@app.get("/health", tags=["health"])
def health():
    return {"status": "ok"}


@app.get("/health/db", tags=["health"])
def health_db(db: DbSession):
    try:
        db.execute(text("SELECT 1"))
    except SQLAlchemyError as exc:
        raise HTTPException(status_code=503, detail="Database unreachable") from exc
    return {"status": "ok", "database": "reachable"}
