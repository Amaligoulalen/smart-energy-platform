"""Run the full ETL: extract -> clean -> transform -> save -> load.

    python -m pipeline.run_etl                 # full run, loads PostgreSQL
    python -m pipeline.run_etl --no-load       # only writes data/processed/*.parquet
"""
import argparse
import json
import logging
import time
from pathlib import Path

import pandas as pd

from backend.app.config import INTERIM_DIR, PROCESSED_DIR, RAW_DIR
from pipeline import clean, extract, params, transform

log = logging.getLogger("etl")


def run(selected_path, raw_dir, load_db: bool, max_gap: int, max_zero_run: int) -> dict:
    t0 = time.time()
    report: dict = {"parameters": {"max_gap_hours": max_gap, "max_zero_run_hours": max_zero_run}}

    # ---- selection (produced by `python -m exploration.select_buildings`)
    if not selected_path.exists():
        raise FileNotFoundError(
            f"{selected_path} not found. Run `python -m exploration.select_buildings` first."
        )
    selected_ids = pd.read_csv(selected_path)["building_id"].tolist()
    log.info("Selected buildings: %d", len(selected_ids))

    # ---- extract
    log.info("[1/4] EXTRACT")
    buildings_raw = extract.read_buildings(raw_dir)
    weather_raw = extract.read_weather(raw_dir)
    elec_raw = extract.read_electricity(raw_dir, building_ids=selected_ids)

    # ---- clean
    log.info("[2/4] CLEAN")
    buildings = clean.clean_buildings(buildings_raw)
    if params.CONVERT_SITE0_TO_KWH:
        elec_raw, n_conv = clean.convert_site0_units(elec_raw, buildings)
        report["site0_rows_converted_kbtu_to_kwh"] = n_conv
    weather_raw = transform.align_weather_timestamps(weather_raw, params.WEATHER_TIME_OFFSETS)
    electricity, elec_stats = clean.clean_electricity(elec_raw, max_gap, max_zero_run)
    weather, weather_stats = clean.clean_weather(weather_raw, max_gap)
    report["electricity"], report["weather"] = elec_stats, weather_stats
    log.info("  electricity: %s", elec_stats)

    # ---- transform
    log.info("[3/4] TRANSFORM + VALIDATE")
    b, w, e = transform.restrict_to_selection(buildings, weather, electricity, selected_ids)
    frames = transform.finalize(b, w, e)
    report["validation"] = transform.validate(frames)
    log.info("  validation: %s", report["validation"])

    # ---- save processed copies (used by ML later, handy to share)
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    for name, frame in frames.items():
        frame.to_parquet(PROCESSED_DIR / f"{name}.parquet", index=False)
    (PROCESSED_DIR / "etl_report.json").write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")
    log.info("  processed files written to %s", PROCESSED_DIR)

    # ---- load
    if load_db:
        log.info("[4/4] LOAD into PostgreSQL")
        from backend.app.database import engine
        from pipeline.init_db import init_db
        from pipeline.load import load_all

        init_db()
        report["loaded_rows"] = load_all(frames, engine)
        log.info("  loaded rows: %s", report["loaded_rows"])
        (PROCESSED_DIR / "etl_report.json").write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")
    else:
        log.info("[4/4] LOAD skipped (--no-load)")

    log.info("ETL finished in %.1f s", time.time() - t0)
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--selected", default=str(INTERIM_DIR / "selected_buildings.csv"))
    parser.add_argument("--raw-dir", default=str(RAW_DIR))
    parser.add_argument("--no-load", action="store_true", help="do not write to PostgreSQL")
    parser.add_argument("--max-gap", type=int, default=params.MAX_GAP_HOURS)
    parser.add_argument("--max-zero-run", type=int, default=params.MAX_ZERO_RUN_HOURS)
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    run(Path(args.selected), Path(args.raw_dir), not args.no_load, args.max_gap, args.max_zero_run)


if __name__ == "__main__":
    main()
