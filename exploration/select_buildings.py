"""Select the subset of buildings used by the project.

    python -m exploration.select_buildings
    python -m exploration.select_buildings --per-use 6 --max-buildings 100 --seed 7

Steps
  1. compute quality metrics for every building that has an electricity meter
  2. keep the "eligible" buildings (coverage, zeros, streaks, negatives, flat line)
  3. draw a stratified random sample: at most --per-use buildings per primary_use
     (so every usage type is represented), capped at --max-buildings
Outputs (data/interim/):  building_quality.csv   selected_buildings.csv
"""
import argparse
import logging

import pandas as pd

from backend.app.config import INTERIM_DIR
from exploration.data_loader import load_electricity
from exploration.quality import compute_building_quality
from pipeline import extract, params

log = logging.getLogger(__name__)


def eligibility_rules(q: pd.DataFrame) -> dict[str, pd.Series]:
    """Boolean Series (True = building passes) for each rule."""
    return {
        f"coverage >= {params.MIN_COVERAGE:.0%}": q["coverage"] >= params.MIN_COVERAGE,
        f"zero_ratio <= {params.MAX_ZERO_RATIO:.0%}": q["zero_ratio"] <= params.MAX_ZERO_RATIO,
        f"longest zero streak <= {params.MAX_ZERO_RUN_HOURS} h": q["longest_zero_run"] <= params.MAX_ZERO_RUN_HOURS,
        "no negative reading": q["negative_count"] == 0,
        "not a flat line (std > 0)": q["std_kwh"] > 0,
    }


def stratified_sample(eligible: pd.DataFrame, per_use: int, max_buildings: int, seed: int) -> pd.DataFrame:
    parts = [g.sample(n=min(len(g), per_use), random_state=seed) for _, g in eligible.groupby("primary_use")]
    sample = pd.concat(parts)
    if len(sample) > max_buildings:
        sample = sample.sample(n=max_buildings, random_state=seed)
    return sample.sort_values("building_id").reset_index(drop=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--per-use", type=int, default=5, help="max buildings per primary_use")
    parser.add_argument("--max-buildings", type=int, default=80, help="overall cap")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--no-cache", action="store_true", help="re-read train.csv")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    elec = load_electricity(use_cache=not args.no_cache)
    buildings = extract.read_buildings()

    log.info("Computing quality metrics for %d buildings", elec["building_id"].nunique())
    quality = compute_building_quality(elec, buildings)
    INTERIM_DIR.mkdir(parents=True, exist_ok=True)
    quality.to_csv(INTERIM_DIR / "building_quality.csv", index=False)

    rules = eligibility_rules(quality)
    print("\nBuildings failing each rule (a building can fail several):")
    for name, ok in rules.items():
        print(f"  {name:<40} {int((~ok).sum()):>5} / {len(quality)}")
    eligible_mask = pd.concat(rules.values(), axis=1).all(axis=1)
    eligible = quality[eligible_mask]
    print(f"\nEligible buildings: {len(eligible)} / {len(quality)}")
    if eligible.empty:
        raise SystemExit("No eligible building: relax the thresholds in pipeline/params.py")

    selected = stratified_sample(eligible, args.per_use, args.max_buildings, args.seed)
    selected.to_csv(INTERIM_DIR / "selected_buildings.csv", index=False)

    print(f"\nSelected {len(selected)} buildings (seed={args.seed}, per_use={args.per_use})")
    print("\nBy primary_use:\n" + selected["primary_use"].value_counts().to_string())
    print("\nBy site:\n" + selected["site_id"].value_counts().sort_index().to_string())
    print(f"\nSaved: {INTERIM_DIR / 'selected_buildings.csv'}")


if __name__ == "__main__":
    main()
