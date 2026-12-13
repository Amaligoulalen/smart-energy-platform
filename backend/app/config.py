"""Central configuration: paths + settings read from the .env file."""
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# Project paths (repo root = two levels above backend/app/)
ROOT_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT_DIR / "data"
RAW_DIR = DATA_DIR / "raw"
INTERIM_DIR = DATA_DIR / "interim"
PROCESSED_DIR = DATA_DIR / "processed"
DOCS_DIR = ROOT_DIR / "docs"
FIGURES_DIR = DOCS_DIR / "figures"
SQL_DIR = ROOT_DIR / "sql"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ROOT_DIR / ".env", env_file_encoding="utf-8", extra="ignore"
    )

    database_url: str = (
        "postgresql+psycopg2://energy_user:energy_pass@localhost:5432/energy_db"
    )
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"
    # Price of one kWh (any currency). Optional: when unset, no cost is computed unless the
    # API caller passes ?tariff_per_kwh=...  Set it in .env as  TARIFF_PER_KWH=0.12
    tariff_per_kwh: float | None = None

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
