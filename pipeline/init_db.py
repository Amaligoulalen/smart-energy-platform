"""Create the PostgreSQL tables from sql/schema.sql.

    python -m pipeline.init_db            # create tables if they do not exist
    python -m pipeline.init_db --reset    # DROP all tables and recreate them
"""
import argparse
import logging

from backend.app.config import SQL_DIR
from backend.app.database import engine

log = logging.getLogger(__name__)


def init_db(reset: bool = False) -> None:
    ddl = (SQL_DIR / "schema.sql").read_text(encoding="utf-8")
    raw = engine.raw_connection()
    try:
        cur = raw.cursor()
        if reset:
            log.warning("Dropping existing tables")
            cur.execute(
                "DROP TABLE IF EXISTS model_metrics, anomalies, forecasts, "
                "electricity_consumption, weather, buildings CASCADE"
            )
        cur.execute(ddl)
        raw.commit()
        cur.close()
    except Exception:
        raw.rollback()
        raise
    finally:
        raw.close()
    log.info("Database schema ready")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--reset", action="store_true", help="drop and recreate the tables")
    init_db(reset=parser.parse_args().reset)
