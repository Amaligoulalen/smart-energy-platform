"""Loading helpers for the exploration, with a Parquet cache.

Reading the 20-million-row train.csv takes about a minute, so the electricity
rows (meter 0) are saved once to data/interim/electricity_meter0.parquet.
"""
import logging

import pandas as pd

from backend.app.config import INTERIM_DIR
from pipeline import extract

log = logging.getLogger(__name__)

CACHE_FILE = INTERIM_DIR / "electricity_meter0.parquet"


def load_electricity(use_cache: bool = True) -> pd.DataFrame:
    if use_cache and CACHE_FILE.exists():
        log.info("Reading cached %s", CACHE_FILE.name)
        return pd.read_parquet(CACHE_FILE)
    log.info("Reading train.csv (this takes ~1-2 minutes the first time)")
    df = extract.read_electricity()
    INTERIM_DIR.mkdir(parents=True, exist_ok=True)
    df.to_parquet(CACHE_FILE, index=False)
    return df
