"use client";

import { Activity, ChartNoAxesCombined, Gauge, Target } from "lucide-react";
import { useState } from "react";
import { BuildingSelector, DateFilters, Heading, Panel, RequestState, useBuildings } from "@/components/BuildingSelector";
import { TimeChart } from "@/components/ConsumptionChart";
import { ForecastChart } from "@/components/ForecastChart";
import { KpiCard } from "@/components/KpiCard";
import { NextDayForecastPanel } from "@/components/NextDayForecastPanel";
import { dateParams, query, useApi } from "@/lib/api";
import { date, modelLabel, number, unit } from "@/lib/format";
import type { Forecast, Metric } from "@/types/api";

export default function ForecastPage() {
  const [selected, setSelected] = useState<number>();
  const [start, setStart] = useState("");
  const [end, setEnd] = useState("");
  const [resolution, setResolution] = useState("week");
  const { buildings, building, ...buildingState } = useBuildings(selected);
  const invalid = Boolean(start && end && start > end);
  const forecast = useApi<Forecast[]>(building && !invalid ? `/forecast/${building.building_id}${query({ ...dateParams(start, end), resolution })}` : null);
  const metrics = useApi<Metric[]>("/forecast/metrics");
  const holdout = metrics.data?.filter((metric) => metric.split === "holdout") ?? [];
  const rolling = metrics.data?.find((m) => m.split === "walk_forward" && m.period == null && m.is_selected);
  const buildingMetric = metrics.data?.find((m) => m.split === "building" && m.building_id === building?.building_id && m.is_selected);
  const weeklyBaseline = "seasonal_naive_168h";
  const monthlyMetrics = metrics.data?.filter((m) => m.split === "walk_forward" && m.period) ?? [];
  const baselineByMonth = new Map(monthlyMetrics.filter((m) => m.model_name === weeklyBaseline).map((m) => [m.period, m.wape]));
  const monthlyErrors = monthlyMetrics.filter((m) => m.is_selected && m.period)
    .sort((a, b) => a.period!.localeCompare(b.period!))
    .map((m) => ({ timestamp: m.period + "-01", model: m.wape, baseline: baselineByMonth.get(m.period) ?? null }));
  const points = forecast.data ?? [];
  const first = points[0]?.timestamp;
  const last = points.at(-1)?.timestamp;

  return <>
    <Heading title="Prévisions électriques" description="Générez les 24 prochaines valeurs horaires et consultez les résultats historiques." />
    <RequestState {...buildingState} />
    <RequestState {...metrics} />
    {building && <div className="filters">
      <BuildingSelector buildings={buildings} value={building.building_id} onChange={setSelected} />
      <span className="scope">La prévision utilise les derniers relevés du bâtiment.</span>
    </div>}
    {building && <NextDayForecastPanel key={building.building_id} buildingId={building.building_id} />}
    <h2 className="history">Évaluation historique</h2>
    {(rolling || buildingMetric) && <div className="kpis">
      <KpiCard icon={ChartNoAxesCombined} label="Modèle retenu" value={rolling ? modelLabel(rolling.model_name) : "—"} description="Évaluation glissante du parc" />
      <KpiCard icon={Target} tone="blue" label="WAPE du parc" value={unit(rolling?.wape, "%", 2)} description="Erreur absolue pondérée · validation glissante" />
      <KpiCard icon={Gauge} tone="violet" label="RMSE du bâtiment" value={unit(buildingMetric?.rmse, "kWh", 2)} description="Erreur quadratique horaire · historique évalué" />
      <KpiCard icon={Activity} tone="amber" label="Biais du bâtiment" value={unit(buildingMetric?.nmbe, "%", 2)} description="NMBE horaire · historique évalué" />
    </div>}
    <div className="filters history-filters">
      <DateFilters start={start} end={end} setStart={setStart} setEnd={setEnd} />
      <label>Regroupement<select value={resolution} onChange={(e) => setResolution(e.target.value)}>
        <option value="day">Jour</option><option value="week">Semaine</option><option value="month">Mois</option>
      </select></label>
      <button className="secondary" onClick={() => { setStart(""); setEnd(""); setResolution("week"); }}>Réinitialiser</button>
    </div>
    {invalid && <RequestState error="La date de début doit précéder la date de fin." />}
    <Panel title="Consommation observée et prévue" detail={first && last ? `Périodes agrégées du ${date(first)} au ${date(last)} · Énergie en kWh` : "Comparaison sur les heures évaluées."}>
      <RequestState {...forecast} empty={forecast.data?.length === 0 ? "Aucune prévision pour cette période." : undefined} />
      {!!points.length && <ForecastChart points={points} monthly={resolution === "month"} />}
      <p className="note">Les courbes proviennent d’une simulation historique avec la météo observée. Les filtres de dates s’appliquent aux courbes.</p>
    </Panel>
    {!!monthlyErrors.length && <Panel title="Erreur par mois" detail="WAPE en % · validation glissante sur l’ensemble du parc.">
      <TimeChart label="Erreur mensuelle de prévision par rapport à la référence hebdomadaire" suffix="%" monthly
        data={monthlyErrors} series={[
          { key: "model", label: "Modèle retenu", color: "#087e77" },
          { key: "baseline", label: "Même heure la semaine précédente", color: "#5363be", dashed: true },
        ]} />
    </Panel>}
    <Panel title="Comparaison des modèles" detail="Période de sélection chronologique · mêmes observations pour chaque modèle.">
      {holdout.length ? <div className="table-wrap"><table><thead><tr>
        <th>Modèle</th><th>MAE</th><th>RMSE</th><th>WAPE</th><th>Observations</th>
      </tr></thead><tbody>{holdout.map((m) => <tr key={m.model_name}>
        <th scope="row">{modelLabel(m.model_name)} {m.is_selected && <span className="badge teal">Retenu</span>}</th>
        <td>{unit(m.mae, "kWh", 2)}</td><td>{unit(m.rmse, "kWh", 2)}</td><td>{unit(m.wape, "%", 2)}</td><td>{number(m.n_obs)}</td>
      </tr>)}</tbody></table></div> : metrics.data && <RequestState empty="Aucune évaluation de modèle disponible." />}
    </Panel>
  </>;
}
