"""Initial exploration of the ASHRAE dataset (electricity meter).

    python -m exploration.explore              # uses the Parquet cache if present
    python -m exploration.explore --no-cache   # re-reads train.csv

Outputs
  docs/eda_report.md      the exploration report (Week 2 deliverable)
  docs/figures/*.png      the figures used by the report
The numbers are computed, the interpretation is yours: read the report and
complete section 9.
"""
import argparse
import logging
from datetime import datetime

import matplotlib

matplotlib.use("Agg")  # no GUI needed: figures are written to files
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import seaborn as sns  # noqa: E402

from backend.app.config import DOCS_DIR, FIGURES_DIR  # noqa: E402
from exploration.data_loader import load_electricity  # noqa: E402
from exploration.quality import compute_building_quality  # noqa: E402
from exploration.select_buildings import eligibility_rules  # noqa: E402
from pipeline import extract, params  # noqa: E402
from pipeline.clean import WEATHER_COLUMNS  # noqa: E402

log = logging.getLogger("explore")
sns.set_theme(style="whitegrid")

METER_NAMES = {0: "electricity", 1: "chilledwater", 2: "steam", 3: "hotwater"}
DAY_LABELS = ["Lun", "Mar", "Mer", "Jeu", "Ven", "Sam", "Dim"]


# ------------------------------------------------------------------ report
class Report:
    def __init__(self) -> None:
        self.lines: list[str] = []

    def h(self, level: int, text: str) -> None:
        self.lines += ["", f"{'#' * level} {text}", ""]

    def p(self, text: str) -> None:
        self.lines += [text, ""]

    def bullets(self, items: list[str]) -> None:
        self.lines += [f"- {i}" for i in items] + [""]

    def table(
        self, df: pd.DataFrame, index: bool = True, floatfmt: str = ".2f", thousands: bool = False
    ) -> None:
        """Markdown table. Cells are formatted here (not by tabulate) so that integer
        columns such as site_id stay integers instead of becoming 15.000."""
        out = df.copy()
        align = ["left"] if index else []
        for col in out.columns:
            align.append("right" if pd.api.types.is_numeric_dtype(out[col]) and not pd.api.types.is_bool_dtype(out[col]) else "left")
            if pd.api.types.is_float_dtype(out[col]):
                out[col] = out[col].map(lambda v: "" if pd.isna(v) else format(v, floatfmt))
            elif pd.api.types.is_integer_dtype(out[col]):
                out[col] = out[col].map(lambda v: "" if pd.isna(v) else (f"{v:,}" if thousands else str(v)))
            else:
                out[col] = out[col].astype(str)
        self.lines += [out.to_markdown(index=index, disable_numparse=True, colalign=align), ""]

    def fig(self, filename: str, caption: str) -> None:
        self.lines += [f"![{caption}](figures/{filename})", "", f"*{caption}*", ""]

    def save(self, path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("\n".join(self.lines), encoding="utf-8")


def save_fig(fig, name: str) -> str:
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(FIGURES_DIR / name, dpi=120)
    plt.close(fig)
    return name


# ------------------------------------------------------------- preparation
def add_helper_columns(elec: pd.DataFrame, buildings: pd.DataFrame) -> pd.DataFrame:
    """Site, usage, time parts and consumption relative to the building's own mean."""
    site_of = buildings.set_index("building_id")["site_id"]
    use_of = buildings.set_index("building_id")["primary_use"]
    elec["site_id"] = elec["building_id"].map(site_of).astype("int16")
    elec["primary_use"] = elec["building_id"].map(use_of).astype("category")
    mean_by_building = elec.groupby("building_id")["meter_reading"].transform("mean")
    elec["rel"] = np.where(mean_by_building > 0, elec["meter_reading"] / mean_by_building, np.nan).astype(
        "float32"
    )
    ts = elec["timestamp"]
    elec["hour"] = ts.dt.hour.astype("int8")
    elec["dow"] = ts.dt.day_of_week.astype("int8")
    elec["month"] = ts.dt.month.astype("int8")
    return elec


# ---------------------------------------------------------------- sections
def section_inventory(r: Report, meter_counts, buildings, weather, elec, findings) -> None:
    r.h(2, "1. Inventaire des données")
    mc = pd.DataFrame(
        {
            "compteur": [METER_NAMES.get(int(m), str(m)) for m in meter_counts.index],
            "code": meter_counts.index,
            "lignes": meter_counts.values,
        }
    )
    mc["part (%)"] = mc["lignes"] / mc["lignes"].sum() * 100
    r.p("**train.csv : répartition des lignes par type de compteur** (justifie le périmètre `meter = 0`).")
    r.table(mc, index=False, thousands=True)

    inv = pd.DataFrame(
        [
            ["building_metadata.csv", len(buildings), buildings.shape[1]],
            ["weather_train.csv", len(weather), weather.shape[1]],
            ["train.csv (meter = 0)", len(elec), 3],
        ],
        columns=["fichier", "lignes", "colonnes"],
    )
    r.table(inv, index=False, thousands=True)
    r.p(
        f"Période couverte (électricité) : **{elec['timestamp'].min()} → {elec['timestamp'].max()}**, "
        f"**{elec['building_id'].nunique()} bâtiments** avec compteur électrique, "
        f"**{elec['site_id'].nunique()} sites**, **{elec['primary_use'].nunique()} types d'usage**."
    )
    share = float(mc.loc[mc["code"] == params.ELECTRICITY_METER, "part (%)"].iloc[0])
    findings.append(
        f"Le compteur électrique représente {share:.1f} % des lignes de `train.csv` "
        f"({elec['building_id'].nunique()} bâtiments)."
    )


def section_quality(r: Report, buildings, weather, elec, quality, findings) -> None:
    r.h(2, "2. Qualité des données")

    r.h(3, "2.1 Valeurs manquantes")
    bm = buildings.isna().mean().mul(100).rename("manquant (%)")
    wm = weather.isna().mean().mul(100).rename("manquant (%)")
    r.p("**building_metadata.csv**")
    r.table(bm[bm > 0].to_frame())
    r.p("**weather_train.csv**")
    r.table(wm[wm > 0].to_frame())

    fig, axes = plt.subplots(1, 2, figsize=(12, 4))
    b_only = bm[["year_built", "floor_count"]]
    axes[0].bar(b_only.index, b_only.values, color="#c0504d")
    axes[0].set_title("Bâtiments : % manquant")
    axes[0].set_ylim(0, 100)
    axes[1].barh(wm[WEATHER_COLUMNS].index, wm[WEATHER_COLUMNS].values, color="#4f81bd")
    axes[1].set_title("Météo : % manquant")
    axes[1].set_xlim(0, 100)
    r.fig(save_fig(fig, "fig_missing_values.png"), "Pourcentage de valeurs manquantes")
    worst = wm[WEATHER_COLUMNS].idxmax()
    findings.append(
        f"Bâtiments : `year_built` manquant à {bm['year_built']:.0f} % et `floor_count` à "
        f"{bm['floor_count']:.0f} %. Météo : la variable la plus incomplète est `{worst}` "
        f"({wm[worst]:.0f} % manquant)."
    )

    r.h(3, "2.2 Doublons")
    dup = pd.DataFrame(
        [
            ["building_metadata : building_id dupliqué", int(buildings["building_id"].duplicated().sum())],
            ["weather : (site_id, timestamp) dupliqué", int(weather.duplicated(["site_id", "timestamp"]).sum())],
            ["electricity : (building_id, timestamp) dupliqué",
             int(elec.duplicated(["building_id", "timestamp"]).sum())],
        ],
        columns=["contrôle", "doublons"],
    )
    r.table(dup, index=False, thousands=True)

    r.h(3, "2.3 Couverture temporelle (électricité)")
    n_hours = quality.attrs["n_hours"]
    expected = n_hours * elec["building_id"].nunique()
    observed = len(elec)
    r.p(
        f"Grille horaire attendue : {n_hours} heures × {elec['building_id'].nunique()} bâtiments = "
        f"{expected:,} lignes ; observées : {observed:,} ; heures manquantes : "
        f"**{(1 - observed / expected) * 100:.2f} %**."
    )
    r.table(quality["coverage"].describe().to_frame("couverture par bâtiment"))
    findings.append(
        f"Couverture électrique : {(1 - observed / expected) * 100:.2f} % d'heures manquantes au total ; "
        f"couverture médiane par bâtiment {quality['coverage'].median() * 100:.1f} %."
    )

    r.h(3, "2.4 Zéros, valeurs négatives et séries nulles")
    zeros = int((elec["meter_reading"] == 0).sum())
    negatives = int((elec["meter_reading"] < 0).sum())
    r.p(
        f"Lectures égales à 0 : **{zeros:,}** ({zeros / len(elec) * 100:.2f} %) ; "
        f"lectures négatives : **{negatives:,}**."
    )
    long_zero = quality[quality["longest_zero_run"] > params.MAX_ZERO_RUN_HOURS]
    r.p(
        f"Bâtiments avec une série de zéros de plus de {params.MAX_ZERO_RUN_HOURS} h : "
        f"**{len(long_zero)} / {len(quality)}**."
    )
    zero_share = (elec["meter_reading"] == 0).groupby([elec["site_id"], elec["month"]]).mean().unstack()
    fig, ax = plt.subplots(figsize=(9, 5))
    sns.heatmap(zero_share, cmap="Reds", vmin=0, vmax=1, ax=ax, cbar_kws={"label": "part de lectures = 0"})
    ax.set_xlabel("mois")
    ax.set_ylabel("site_id")
    ax.set_title("Part de lectures nulles par site et par mois")
    r.fig(save_fig(fig, "fig_zero_share_site_month.png"), "Part de lectures nulles par site et par mois")

    r.h(3, "2.5 Qualité par site")
    site_q = quality.groupby("site_id").agg(
        batiments=("building_id", "count"),
        couverture_mediane=("coverage", "median"),
        part_zeros_moyenne=("zero_ratio", "mean"),
        batiments_serie_zeros=("longest_zero_run", lambda s: int((s > params.MAX_ZERO_RUN_HOURS).sum())),
    )
    r.table(site_q, floatfmt=".3f")
    if len(long_zero):
        top_sites = long_zero["site_id"].value_counts().head(3)
        txt = ", ".join(f"site {s} ({n} bât.)" for s, n in top_sites.items())
        findings.append(
            f"{len(long_zero)} bâtiments ont une série de zéros > {params.MAX_ZERO_RUN_HOURS} h, "
            f"concentrés sur : {txt}."
        )

    fig, axes = plt.subplots(1, 2, figsize=(12, 4))
    axes[0].hist(quality["coverage"], bins=40, color="#4f81bd")
    axes[0].axvline(params.MIN_COVERAGE, color="red", ls="--", label=f"seuil {params.MIN_COVERAGE:.0%}")
    axes[0].set_title("Couverture par bâtiment")
    axes[0].legend()
    axes[1].hist(quality["longest_zero_run"].clip(upper=2000), bins=40, color="#c0504d")
    axes[1].axvline(params.MAX_ZERO_RUN_HOURS, color="black", ls="--", label=f"seuil {params.MAX_ZERO_RUN_HOURS} h")
    axes[1].set_yscale("log")
    axes[1].set_title("Plus longue série de zéros (h, tronquée à 2000)")
    axes[1].legend()
    r.fig(save_fig(fig, "fig_coverage_zero_runs.png"), "Couverture et séries de zéros par bâtiment")


def section_distributions(r: Report, buildings, weather, elec, quality) -> None:
    r.h(2, "3. Distributions")

    r.h(3, "3.1 Consommation électrique (kWh)")
    desc = elec["meter_reading"].describe(percentiles=[0.01, 0.05, 0.25, 0.5, 0.75, 0.95, 0.99])
    r.table(desc.to_frame("meter_reading (kWh)"), floatfmt=",.2f")
    r.p(
        "La distribution est très asymétrique (queue à droite) : une échelle logarithmique est nécessaire "
        "pour la visualiser. Les unités du site 0 (kBTU) faussent les comparaisons entre sites tant qu'elles "
        "ne sont pas converties."
    )
    positive = elec.loc[elec["meter_reading"] > 0, "meter_reading"]
    sample = positive.sample(min(len(positive), 1_000_000), random_state=0)
    q = quality.assign(log_mean=np.log10(quality["mean_kwh"].where(quality["mean_kwh"] > 0)))
    order = q.groupby("primary_use")["log_mean"].median().sort_values().index
    fig, axes = plt.subplots(1, 2, figsize=(14, 5))
    axes[0].hist(np.log10(sample), bins=80, color="#4f81bd")
    axes[0].set_xlabel("log10(meter_reading en kWh)")
    axes[0].set_title("Distribution des lectures > 0 (échantillon)")
    sns.boxplot(data=q, y="primary_use", x="log_mean", order=order, ax=axes[1], color="#9bbb59")
    axes[1].set_xlabel("log10(consommation moyenne par bâtiment, kWh)")
    axes[1].set_ylabel("")
    axes[1].set_title("Consommation moyenne par type d'usage")
    r.fig(save_fig(fig, "fig_reading_distribution.png"), "Distribution des consommations")

    r.h(3, "3.2 Caractéristiques des bâtiments")
    fig, axes = plt.subplots(1, 3, figsize=(16, 5))
    counts = buildings["primary_use"].value_counts().sort_values()
    axes[0].barh(counts.index, counts.values, color="#4f81bd")
    axes[0].set_title("Bâtiments par type d'usage")
    axes[1].hist(np.log10(buildings["square_feet"]), bins=40, color="#9bbb59")
    axes[1].set_xlabel("log10(square_feet)")
    axes[1].set_title("Surface")
    axes[2].hist(buildings["year_built"].dropna(), bins=40, color="#f79646")
    axes[2].set_title("Année de construction (valeurs connues)")
    r.fig(save_fig(fig, "fig_buildings_overview.png"), "Vue d'ensemble des bâtiments")
    r.table(buildings["primary_use"].value_counts().rename("bâtiments").to_frame(), floatfmt=".0f")

    r.h(3, "3.3 Variables météorologiques")
    r.table(weather[WEATHER_COLUMNS].describe().T, floatfmt=".2f")
    fig, axes = plt.subplots(2, 4, figsize=(16, 7))
    for ax, col in zip(axes.ravel(), WEATHER_COLUMNS):
        ax.hist(weather[col].dropna(), bins=40, color="#4f81bd")
        ax.set_title(col)
    for ax in axes.ravel()[len(WEATHER_COLUMNS):]:
        ax.axis("off")
    r.fig(save_fig(fig, "fig_weather_distributions.png"), "Distributions des variables météo")


def section_temporal(r: Report, elec, quality, findings) -> pd.DataFrame:
    r.h(2, "4. Profils temporels")
    r.p(
        "Les profils sont calculés sur la consommation **relative** (lecture ÷ moyenne du bâtiment, lectures > 0) "
        "pour comparer des bâtiments de tailles différentes. 1,0 = consommation moyenne du bâtiment."
    )
    pos = elec.loc[
        elec["meter_reading"] > 0, ["building_id", "timestamp", "site_id", "primary_use", "rel", "hour", "dow", "month"]
    ]
    top_uses = list(elec.drop_duplicates("building_id")["primary_use"].value_counts().head(5).index)
    sub = pos[pos["primary_use"].isin(top_uses)]

    fig, axes = plt.subplots(1, 3, figsize=(17, 4.5))
    for ax, key, labels, title in [
        (axes[0], "hour", None, "Profil horaire"),
        (axes[1], "dow", DAY_LABELS, "Profil hebdomadaire"),
        (axes[2], "month", None, "Profil mensuel"),
    ]:
        prof = sub.groupby(["primary_use", key], observed=True)["rel"].mean().unstack(0)
        prof.plot(ax=ax, marker="o", markersize=3)
        ax.set_title(title)
        ax.set_xlabel(key)
        ax.set_ylabel("consommation relative")
        if labels:
            ax.set_xticks(range(7))
            ax.set_xticklabels(labels)
        if ax is not axes[0]:
            ax.get_legend().remove()
    axes[0].legend(title="usage", fontsize=8)
    r.fig(save_fig(fig, "fig_temporal_profiles.png"), "Profils horaire, hebdomadaire et mensuel par type d'usage")

    # example series: 4 eligible buildings over 3 weeks
    rules = eligibility_rules(quality)
    eligible_ids = quality.loc[pd.concat(rules.values(), axis=1).all(axis=1), "building_id"].to_numpy()
    if len(eligible_ids) >= 1:
        rng = np.random.default_rng(0)
        picks = rng.choice(eligible_ids, size=min(4, len(eligible_ids)), replace=False)
        start = elec["timestamp"].min() + pd.Timedelta(days=60)
        end = start + pd.Timedelta(days=21)
        fig, axes = plt.subplots(len(picks), 1, figsize=(13, 2.6 * len(picks)), sharex=True)
        axes = np.atleast_1d(axes)
        for ax, b in zip(axes, picks):
            d = elec[(elec["building_id"] == b) & (elec["timestamp"] >= start) & (elec["timestamp"] < end)]
            ax.plot(d["timestamp"], d["meter_reading"], lw=0.9)
            use = d["primary_use"].iloc[0] if len(d) else "?"
            ax.set_ylabel("kWh")
            ax.set_title(f"Bâtiment {b} ({use})", fontsize=10)
        r.fig(save_fig(fig, "fig_example_series.png"), "Exemples de séries horaires (3 semaines)")

    hourly = sub.groupby(["primary_use", "hour"], observed=True)["rel"].mean().unstack(0)
    findings.append(
        "Les profils horaires et hebdomadaires montrent une saisonnalité marquée (cycle jour/nuit, "
        f"écart semaine/week-end) ; pic horaire moyen à {int(hourly.mean(axis=1).idxmax())} h tous usages confondus."
    )
    return pos


def section_weather_relation(r: Report, pos, weather, findings) -> None:
    r.h(2, "5. Lien entre météo et consommation")
    r.p(
        "Pour chaque site : consommation relative moyenne journalière vs température de l'air moyenne journalière."
    )
    day = pos["timestamp"].dt.floor("D").rename("date")
    d_cons = pos.groupby([pos["site_id"], day], observed=True)["rel"].mean().rename("rel_consumption")
    w_day = weather["timestamp"].dt.floor("D").rename("date")
    d_temp = weather.groupby([weather["site_id"], w_day])["air_temperature"].mean()
    daily = pd.concat([d_cons, d_temp], axis=1, join="inner").dropna().reset_index()

    rows = []
    for site, g in daily.groupby("site_id"):
        rows.append(
            {
                "site_id": int(site),
                "jours": len(g),
                "pearson": g["air_temperature"].corr(g["rel_consumption"]),
                "spearman": g["air_temperature"].corr(g["rel_consumption"], method="spearman"),
            }
        )
    corr = pd.DataFrame(rows)
    r.table(corr, index=False, floatfmt=".3f")

    sites = sorted(daily["site_id"].unique())
    ncols = 4
    nrows = int(np.ceil(len(sites) / ncols))
    fig, axes = plt.subplots(nrows, ncols, figsize=(15, 3.2 * nrows), squeeze=False)
    for ax, site in zip(axes.ravel(), sites):
        g = daily[daily["site_id"] == site]
        ax.scatter(g["air_temperature"], g["rel_consumption"], s=6, alpha=0.6)
        ax.set_title(f"site {site}", fontsize=10)
    for ax in axes.ravel()[len(sites):]:
        ax.axis("off")
    fig.supxlabel("température moyenne journalière (°C)")
    fig.supylabel("consommation relative")
    r.fig(save_fig(fig, "fig_temp_vs_consumption.png"), "Consommation relative vs température, par site")

    if len(corr):
        findings.append(
            f"Corrélation température/consommation (Pearson) variable selon les sites : de "
            f"{corr['pearson'].min():.2f} à {corr['pearson'].max():.2f}. Les nuages de points sont rarement "
            "linéaires (chauffage et climatisation) : un modèle non linéaire est à privilégier."
        )


def section_weather_alignment(r: Report, weather, findings) -> None:
    r.h(2, "6. Alignement des timestamps météo")
    r.p(
        "Les timestamps météo ne sont pas forcément exprimés dans le même fuseau que ceux des compteurs. "
        "Diagnostic : l'heure à laquelle la température moyenne est maximale doit se situer en début "
        "d'après-midi (≈ 14 h locale). Un pic très éloigné suggère un décalage UTC / heure locale. "
        "C'est une heuristique, à confirmer par l'équipe."
    )
    by_hour = (
        weather.assign(hour=weather["timestamp"].dt.hour)
        .groupby(["site_id", "hour"])["air_temperature"]
        .mean()
        .unstack()
    )
    peak = by_hour.idxmax(axis=1)
    diag = pd.DataFrame({"site_id": peak.index, "heure_pic_temperature": peak.values})
    diag["decalage_suggere_h"] = diag["heure_pic_temperature"] - 14
    diag["a_corriger"] = ~diag["heure_pic_temperature"].between(12, 17)
    r.table(diag, index=False, floatfmt=".0f")

    flagged = diag[diag["a_corriger"]]
    if flagged.empty:
        r.p("Aucun site ne présente un pic de température hors de la plage 12 h – 17 h : pas de correction proposée.")
        findings.append("Timestamps météo : aucun décalage manifeste détecté (pic de température entre 12 h et 17 h).")
    else:
        offsets = {int(s): int(o) for s, o in zip(flagged["site_id"], flagged["decalage_suggere_h"])}
        r.p("Sites dont le pic est hors de 12 h – 17 h. Dictionnaire à coller dans `pipeline/params.py` :")
        r.p(f"```python\nWEATHER_TIME_OFFSETS = {offsets!r}\n```")
        findings.append(
            f"Timestamps météo : {len(flagged)} site(s) avec un pic de température hors 12 h–17 h "
            f"({', '.join(map(str, offsets))}) : décalage probable à corriger via `WEATHER_TIME_OFFSETS`."
        )


def section_conclusions(r: Report, findings: list[str]) -> None:
    r.h(2, "7. Constats clés")
    r.bullets(findings)

    r.h(2, "8. Décisions de préparation (proposées)")
    r.p("Détail et justification dans `docs/preparation_strategy.md`. Paramètres dans `pipeline/params.py`.")
    r.bullets(
        [
            f"Périmètre : compteur électrique uniquement (`meter = {params.ELECTRICITY_METER}`).",
            f"Bâtiments éligibles : couverture ≥ {params.MIN_COVERAGE:.0%}, zéros ≤ {params.MAX_ZERO_RATIO:.0%}, "
            f"aucune série de zéros > {params.MAX_ZERO_RUN_HOURS} h, aucune valeur négative, série non constante.",
            "Échantillon stratifié par type d'usage (`python -m exploration.select_buildings`), graine fixe.",
            f"Trous ≤ {params.MAX_GAP_HOURS} h : interpolation linéaire marquée `is_imputed` ; trous plus longs conservés manquants.",
            "Valeurs aberrantes non supprimées (elles alimenteront la détection d'anomalies, semaine 5).",
            "Site 0 : conversion kBTU → kWh (d'après la documentation du Building Data Genome Project 2).",
            "`year_built` et `floor_count` : conservés NULL, non imputés.",
        ]
    )

    r.h(2, "9. À compléter par l'équipe")
    r.p("*Interprétation des figures, anomalies repérées, questions pour l'encadrant…*")
    r.p("")


# -------------------------------------------------------------------- main
def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--no-cache", action="store_true", help="re-read train.csv instead of the Parquet cache")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    log.info("Loading data")
    buildings = extract.read_buildings()
    weather = extract.read_weather()
    elec = load_electricity(use_cache=not args.no_cache)
    meter_counts = extract.count_rows_by_meter()
    elec = add_helper_columns(elec, buildings)

    log.info("Computing per-building quality metrics")
    quality = compute_building_quality(elec[["building_id", "timestamp", "meter_reading"]], buildings)

    r = Report()
    r.lines += [
        "# Rapport d'exploration initiale : ASHRAE Great Energy Predictor III (électricité)",
        "",
        f"*Généré automatiquement le {datetime.now():%Y-%m-%d %H:%M} par `python -m exploration.explore`.*",
        "",
    ]
    findings: list[str] = []

    for name, fn in [
        ("inventory", lambda: section_inventory(r, meter_counts, buildings, weather, elec, findings)),
        ("quality", lambda: section_quality(r, buildings, weather, elec, quality, findings)),
        ("distributions", lambda: section_distributions(r, buildings, weather, elec, quality)),
    ]:
        log.info("Section: %s", name)
        fn()
    log.info("Section: temporal")
    pos = section_temporal(r, elec, quality, findings)
    log.info("Section: weather relation")
    section_weather_relation(r, pos, weather, findings)
    log.info("Section: weather alignment")
    section_weather_alignment(r, weather, findings)
    section_conclusions(r, findings)

    out = DOCS_DIR / "eda_report.md"
    r.save(out)
    log.info("Report written to %s (figures in %s)", out, FIGURES_DIR)


if __name__ == "__main__":
    main()
