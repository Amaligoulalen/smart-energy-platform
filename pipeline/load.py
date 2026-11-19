"""Step 4 - LOAD: bulk-insert the prepared frames into PostgreSQL with COPY."""
import io
import logging

import pandas as pd
from sqlalchemy.engine import Engine

log = logging.getLogger(__name__)

# Load order matters (foreign keys): parents first.
LOAD_ORDER = ["buildings", "weather", "electricity_consumption"]


def _copy_frame(cursor, df: pd.DataFrame, table: str) -> None:
    columns = list(df.columns)
    buffer = io.StringIO()
    df.to_csv(buffer, index=False, header=False, na_rep="")  # missing -> empty -> NULL
    buffer.seek(0)
    quoted = ", ".join(f'"{c}"' for c in columns)
    cursor.copy_expert(f"COPY {table} ({quoted}) FROM STDIN WITH (FORMAT csv, NULL '')", buffer)


def load_all(frames: dict[str, pd.DataFrame], engine: Engine) -> dict[str, int]:
    """Empty the tables and reload everything in ONE transaction (all or nothing),
    so re-running the ETL always gives the same database."""
    raw = engine.raw_connection()
    try:
        cur = raw.cursor()
        cur.execute("TRUNCATE electricity_consumption, weather, buildings")
        for table in LOAD_ORDER:
            log.info("  COPY %-25s %9d rows", table, len(frames[table]))
            _copy_frame(cur, frames[table], table)
        raw.commit()

        cur.execute("ANALYZE")  # refresh planner statistics
        raw.commit()

        counts = {}
        for table in LOAD_ORDER:
            cur.execute(f"SELECT count(*) FROM {table}")
            counts[table] = cur.fetchone()[0]
        cur.close()
    except Exception:
        raw.rollback()
        raise
    finally:
        raw.close()

    for table in LOAD_ORDER:
        if counts[table] != len(frames[table]):
            raise RuntimeError(f"Row count mismatch for {table}: {counts[table]} != {len(frames[table])}")
    return counts
