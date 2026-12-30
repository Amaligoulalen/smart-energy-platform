"use client";

import { QuarterShare } from "@/components/QuarterShare";
import { RotateCcw, ArrowDownUp, Gauge, ScanLine, Zap } from "lucide-react";
import { useState } from "react";
import { BuildingSelector, DateFilters, Heading, Panel, RequestState, useBuildings } from "@/components/BuildingSelector";
import { TimeChart } from "@/components/ConsumptionChart";
import { KpiCard } from "@/components/KpiCard";
import { RecommendationPanel } from "@/components/RecommendationPanel";
import { WeatherChart } from "@/components/WeatherChart";
import { dateParams, query, useApi } from "@/lib/api";
import { date, unit, useLabel } from "@/lib/format";
import type { Consumption, Kpi, Recommendations, Weather } from "@/types/api";

export default function Dashboard() {
  const [selected, setSelected] = useState<number>();
  const [start, setStart] = useState("");
  const [end, setEnd] = useState("");
  const [resolution, setResolution] = useState("week");
  const { buildings, building, ...buildingState } = useBuildings(selected);
  const dates = dateParams(start, end);
  const invalid = Boolean(start && end && start > end);
  const id = invalid ? undefined : building?.building_id;
  const kpi = useApi<Kpi>(id == null ? null : `/kpi/${id}${query(dates)}`);
  const consumption = useApi<Consumption[]>(id == null ? null : `/consumption/${id}${query({ ...dates, resolution })}`);
  const weather = useApi<Weather[]>(id == null ? null : `/weather/${building!.site_id}${query({ ...dates, resolution })}`);
  const actions = useApi<Recommendations>(id == null ? null : `/recommendations/${id}${query(dates)}`);
  const k = kpi.data;

  return <>
    <Heading title="Vue d’ensemble" description="Suivez la consommation électrique, la météo et les pistes d’économies par bâtiment."
      period={k && `${date(k.period_start)} – ${date(k.period_end)}`} />
    <RequestState {...buildingState} empty={buildingState.data && !buildings.length ? "Aucun bâtiment disponible." : undefined} />
    {building && <div className="filters">
      <BuildingSelector buildings={buildings} value={building.building_id} onChange={setSelected} />
      <DateFilters start={start} end={end} setStart={setStart} setEnd={setEnd} />
      <label>Regroupement<select value={resolution} onChange={(e) => setResolution(e.target.value)}>
        <option value="day">Jour</option><option value="week">Semaine</option><option value="month">Mois</option>
      </select></label>
      <button className="secondary" onClick={() => { setStart(""); setEnd(""); setResolution("week"); }}><RotateCcw size={15}/> Réinitialiser</button>
    </div>}
    {invalid && <RequestState error="La date de début doit précéder la date de fin." />}
    <RequestState {...kpi} />
    {k && <div className="kpis">
      <KpiCard icon={Zap} label="Consommation totale" value={unit(k.total_kwh, "kWh")} description="Sur la période sélectionnée" />
      <KpiCard icon={Gauge} tone="blue" label="Pointe horaire" value={unit(k.peak_kwh, "kWh", 1)} description="Maximum relevé sur une heure" />
      <KpiCard icon={ArrowDownUp} tone="violet" label="Intensité énergétique" value={unit(k.kwh_per_m2, "kWh/m²", 1)} description="Sur la période sélectionnée" />
      <KpiCard icon={ScanLine} tone="amber" label="Couverture des relevés" value={unit(k.completeness * 100, "%", 1)}
        description={`${unit(k.imputed_share * 100, "%", 1)} des relevés ont été imputés`} />
    </div>}
    {id != null && <>
      <div className="overview">
      <Panel title="Évolution de la consommation" detail={`Bâtiment ${id} · ${useLabel(building!.primary_use)} · Énergie en kWh`}>
        <RequestState {...consumption} empty={consumption.data?.length === 0 ? "Aucun relevé sur cette période." : undefined} />
        {!!consumption.data?.length && <TimeChart label="Évolution de la consommation électrique" suffix="kWh"
          data={consumption.data.map(({ timestamp, total_kwh }) => ({ timestamp, total_kwh }))}
          series={[{ key: "total_kwh", label: "Consommation", color: "#239665", area: true }]} monthly={resolution === "month"} />}
      </Panel>
      <QuarterShare buildingId={id} start={start} end={end} />
      </div>
      <div className="split">
        <Panel title="Température extérieure" detail={`Site ${building!.site_id} · Température moyenne en °C`}>
          <RequestState {...weather} empty={weather.data?.length === 0 ? "Aucun relevé météo sur cette période." : undefined} />
          {!!weather.data?.length && <WeatherChart points={weather.data} monthly={resolution === "month"} />}
        </Panel>
        <Panel title="Actions recommandées" detail="Pistes à examiner à partir des relevés et des anomalies.">
          <RequestState {...actions} />
          {actions.data && <RecommendationPanel data={actions.data} primaryUse={building!.primary_use} />}
        </Panel>
      </div>
    </>}
  </>;
}
