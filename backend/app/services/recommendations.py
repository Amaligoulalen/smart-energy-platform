"""Explainable recommendations: simple business rules on KPIs and detected anomalies.

Every recommendation carries its EVIDENCE (the numbers that triggered it). Savings are
ESTIMATES under an explicit assumption, never measured savings. Thresholds are starting
points to calibrate with the building managers (docs/kpi_dictionary.md).
"""
from backend.app.services.kpi import NIGHT_HOURS_PER_DAY, WEEKEND_DAYS_PER_WEEK

# Usage types that are normally occupied on weekdays, in the daytime.
SCHEDULED_USES = {"Education", "Office", "Public services", "Services"}

NIGHT_RATIO_WARN, NIGHT_RATIO_TARGET = 0.75, 0.60       # night load / day load
WEEKEND_RATIO_WARN, WEEKEND_RATIO_TARGET = 0.85, 0.70   # weekend load / weekday load
LOAD_FACTOR_LOW = 0.30                                  # mean / peak
TREND_WARN_PCT = 15.0                                   # change of mean load vs previous period
LOW_COMPLETENESS, HIGH_IMPUTED = 0.90, 0.10

DISCLAIMER = (
    "Les économies indiquées sont des estimations fondées sur les hypothèses affichées ; "
    "elles ne sont pas des économies mesurées."
)
_ORDER = {"critical": 0, "warning": 1, "info": 2}


def _cost(kwh: float | None, tariff: float | None) -> float | None:
    return kwh * tariff if kwh is not None and tariff is not None else None


def build_recommendations(kpi: dict, anomalies: list[dict], tariff: float | None = None) -> list[dict]:
    recs: list[dict] = []
    use = kpi["primary_use"]

    ratio = kpi.get("night_day_ratio")
    if use in SCHEDULED_USES and ratio is not None and ratio > NIGHT_RATIO_WARN:
        excess = max(kpi["night_mean_kwh"] - NIGHT_RATIO_TARGET * kpi["day_mean_kwh"], 0)
        saving = excess * kpi["n_readings"] * NIGHT_HOURS_PER_DAY / 24
        recs.append({
            "code": "HIGH_NIGHT_LOAD", "severity": "warning",
            "title": "Consommation de nuit élevée",
            "message": (f"La nuit, ce bâtiment ({use}) consomme {ratio:.0%} de sa consommation de jour. "
                        "Vérifier les horaires de chauffage/climatisation/ventilation, l'éclairage et les équipements restés allumés."),
            "evidence": {"night_day_ratio": round(ratio, 2), "night_mean_kwh": round(kpi["night_mean_kwh"], 1),
                         "day_mean_kwh": round(kpi["day_mean_kwh"], 1), "threshold": NIGHT_RATIO_WARN},
            "estimated_saving_kwh": round(saving, 1), "estimated_saving_cost": _cost(saving, tariff),
            "assumption": f"Charge de nuit ramenée à {NIGHT_RATIO_TARGET:.0%} de la charge de jour.",
        })

    wratio = kpi.get("weekend_weekday_ratio")
    if use in SCHEDULED_USES and wratio is not None and wratio > WEEKEND_RATIO_WARN:
        excess = max(kpi["weekend_mean_kwh"] - WEEKEND_RATIO_TARGET * kpi["weekday_mean_kwh"], 0)
        saving = excess * kpi["n_readings"] * WEEKEND_DAYS_PER_WEEK / 7
        recs.append({
            "code": "HIGH_WEEKEND_LOAD", "severity": "warning",
            "title": "Consommation de week-end élevée",
            "message": (f"Le week-end, ce bâtiment ({use}) consomme {wratio:.0%} de sa consommation de semaine. "
                        "Vérifier la programmation de l'occupation et des équipements pendant les jours non travaillés."),
            "evidence": {"weekend_weekday_ratio": round(wratio, 2), "weekend_mean_kwh": round(kpi["weekend_mean_kwh"], 1),
                         "weekday_mean_kwh": round(kpi["weekday_mean_kwh"], 1), "threshold": WEEKEND_RATIO_WARN},
            "estimated_saving_kwh": round(saving, 1), "estimated_saving_cost": _cost(saving, tariff),
            "assumption": f"Charge de week-end ramenée à {WEEKEND_RATIO_TARGET:.0%} de la charge de semaine.",
        })

    real = [a for a in anomalies if not a.get("likely_echo")]
    high = [a for a in real if a["direction"] == "high" and a["severity"] in ("medium", "high")]
    if high:
        worst = max(a["severity"] == "high" for a in high)
        total_excess = sum(a["excess_kwh"] for a in high)
        recs.append({
            "code": "OVERCONSUMPTION_EVENTS", "severity": "critical" if worst else "warning",
            "title": "Surconsommations inhabituelles",
            "message": (f"{len(high)} épisode(s) de consommation nettement supérieure à la prévision ont été détectés "
                        "sur la période. Contrôler ce qui s'est passé à ces dates (équipement défaillant, "
                        "programmation modifiée, événement exceptionnel)."),
            "evidence": {"events": len(high), "excess_kwh_vs_forecast": round(total_excess, 1),
                         "dates": [a["start_time"].strftime("%Y-%m-%d %H:%M") for a in high[:5]]},
            "estimated_saving_kwh": None, "estimated_saving_cost": None,
            "assumption": "Excès observé par rapport à la prévision du modèle (non garanti d'être évitable).",
        })
    low = [a for a in real if a["direction"] == "low" and a["severity"] in ("medium", "high")]
    if low:
        recs.append({
            "code": "UNDERCONSUMPTION_EVENTS", "severity": "info",
            "title": "Chutes de consommation inhabituelles",
            "message": (f"{len(low)} épisode(s) de consommation nettement inférieure à la prévision. Cela peut "
                        "indiquer une panne, une fermeture ou un défaut de compteur : vérifier la qualité de la mesure."),
            "evidence": {"events": len(low), "dates": [a["start_time"].strftime("%Y-%m-%d %H:%M") for a in low[:5]]},
            "estimated_saving_kwh": None, "estimated_saving_cost": None, "assumption": None,
        })

    lf = kpi.get("load_factor")
    if lf is not None and lf < LOAD_FACTOR_LOW:
        recs.append({
            "code": "PEAKY_LOAD", "severity": "info", "title": "Pics de consommation marqués",
            "message": (f"Le pic ({kpi['peak_kwh']:.0f} kWh) vaut plus de {1 / lf:.1f} fois la consommation moyenne. "
                        "Examiner le démarrage simultané des équipements et la possibilité de lisser les pointes."),
            "evidence": {"load_factor": round(lf, 2), "peak_kwh": round(kpi["peak_kwh"], 1),
                         "mean_kwh": round(kpi["mean_kwh"], 1), "threshold": LOAD_FACTOR_LOW},
            "estimated_saving_kwh": None, "estimated_saving_cost": None, "assumption": None,
        })

    trend = kpi.get("mean_change_vs_previous_pct")
    if trend is not None and trend > TREND_WARN_PCT:
        recs.append({
            "code": "RISING_TREND", "severity": "warning", "title": "Hausse de la consommation",
            "message": (f"La consommation moyenne a augmenté de {trend:.0f} % par rapport à la période précédente. "
                        "Rechercher une cause météorologique (froid/chaleur) ou un changement d'usage."),
            "evidence": {"mean_change_vs_previous_pct": round(trend, 1), "threshold_pct": TREND_WARN_PCT},
            "estimated_saving_kwh": None, "estimated_saving_cost": None, "assumption": None,
        })

    if kpi["completeness"] < LOW_COMPLETENESS or kpi["imputed_share"] > HIGH_IMPUTED:
        recs.append({
            "code": "DATA_QUALITY", "severity": "info", "title": "Qualité des données à surveiller",
            "message": "Beaucoup de mesures manquent ou ont été reconstituées : les indicateurs de cette période sont moins fiables.",
            "evidence": {"completeness": round(kpi["completeness"], 3), "imputed_share": round(kpi["imputed_share"], 3)},
            "estimated_saving_kwh": None, "estimated_saving_cost": None, "assumption": None,
        })

    if not recs:
        recs.append({
            "code": "NOTHING_TO_REPORT", "severity": "info", "title": "Aucune alerte particulière",
            "message": "Aucune règle n'est déclenchée sur cette période.", "evidence": {},
            "estimated_saving_kwh": None, "estimated_saving_cost": None, "assumption": None,
        })
    return sorted(recs, key=lambda r: _ORDER[r["severity"]])
