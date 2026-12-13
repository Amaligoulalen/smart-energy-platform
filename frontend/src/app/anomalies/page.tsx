"use client";

import { Activity, AlertTriangle, Building2, Zap } from "lucide-react";
import { useState } from "react";
import { AnomalyTable } from "@/components/AnomalyTable";
import { BuildingSelector, DateFilters, Heading, Panel, RequestState, useBuildings } from "@/components/BuildingSelector";
import { KpiCard } from "@/components/KpiCard";
import { dateParams, query, useApi } from "@/lib/api";
import { number, unit } from "@/lib/format";
import type { Anomaly, AnomalySummary } from "@/types/api";

const pageSize = 25;

export default function Anomalies() {
  const [building, setBuilding] = useState<number>();
  const [severity, setSeverity] = useState("");
  const [direction, setDirection] = useState("");
  const [start, setStart] = useState("");
  const [end, setEnd] = useState("");
  const [page, setPage] = useState(0);
  const { buildings, ...buildingState } = useBuildings(undefined);
  const filters = { ...dateParams(start, end), building_id: building, severity, direction };
  const invalid = Boolean(start && end && start > end);
  const summary = useApi<AnomalySummary>(invalid ? null : `/anomalies/summary${query(filters)}`);
  const events = useApi<Anomaly[]>(invalid ? null : `/anomalies${query({
    ...filters, limit: pageSize + 1, offset: page * pageSize,
  })}`);
  const s = summary.data;
  const rows = events.data?.slice(0, pageSize);

  return <>
    <Heading title="Anomalies de consommation" description="Repérez les écarts entre les relevés et les prévisions, puis examinez les événements." />
    <RequestState {...buildingState} />
    <div className="filters">
      <BuildingSelector all buildings={buildings} value={building} onChange={(value) => { setBuilding(value); setPage(0); }} />
      <DateFilters start={start} end={end} setStart={(v) => { setStart(v); setPage(0); }} setEnd={(v) => { setEnd(v); setPage(0); }} />
      <label>Gravité<select value={severity} onChange={(e) => { setSeverity(e.target.value); setPage(0); }}>
        <option value="">Toutes</option><option value="high">Élevée</option><option value="medium">Modérée</option><option value="low">Faible</option>
      </select></label>
      <label>Sens<select value={direction} onChange={(e) => { setDirection(e.target.value); setPage(0); }}>
        <option value="">Tous</option><option value="high">Surconsommation</option><option value="low">Sous-consommation</option>
      </select></label>
    </div>
    {invalid && <RequestState error="La date de début doit précéder la date de fin." />}
    <RequestState {...summary} />
    {s && <div className="kpis">
      <KpiCard icon={Activity} label="Événements détectés" value={number(s.total)} description="Hors échos probables" />
      <KpiCard icon={AlertTriangle} tone="amber" label="Gravité élevée" value={number(s.by_severity.high ?? 0)} description="Événements à examiner en priorité" />
      <KpiCard icon={Zap} tone="violet" label="Excédent cumulé" value={unit(s.excess_kwh_high, "kWh")} description="Parmi les événements de surconsommation" />
      <KpiCard icon={Building2} tone="blue" label="Bâtiments concernés" value={number(s.buildings_affected)} description="Au moins un événement détecté" />
    </div>}
    <Panel title="Journal des événements" detail="Événements les plus récents en premier.">
      <RequestState {...events} empty={rows?.length === 0 ? "Aucun événement pour cette sélection." : undefined} />
      {!!rows?.length && <AnomalyTable rows={rows} />}
      {(page > 0 || (events.data?.length ?? 0) > pageSize) && <div className="pagination">
        <button className="secondary" disabled={page === 0} onClick={() => setPage((p) => p - 1)}>Précédent</button>
        <span>Page {page + 1}</span>
        <button className="secondary" disabled={(events.data?.length ?? 0) <= pageSize} onClick={() => setPage((p) => p + 1)}>Suivant</button>
      </div>}
    </Panel>
  </>;
}
