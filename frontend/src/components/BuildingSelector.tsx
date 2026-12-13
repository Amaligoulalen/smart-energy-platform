"use client";

import { CalendarDays, CircleAlert, RefreshCw } from "lucide-react";
import type { ReactNode } from "react";
import type { Building } from "@/types/api";
import { useApi } from "@/lib/api";
import { useLabel } from "@/lib/format";

export function useBuildings(selected: number | undefined) {
  const request = useApi<Building[]>("/buildings?limit=1000");
  const buildings = request.data ?? [];
  const building = buildings.find((item) => item.building_id === selected)
    ?? buildings[0];
  return { ...request, buildings, building };
}

export function BuildingSelector({ buildings, value, onChange, all = false }: {
  buildings: Building[]; value?: number; onChange: (id?: number) => void; all?: boolean;
}) {
  return <label>Bâtiment<select value={value ?? ""} onChange={(e) => onChange(e.target.value === "" ? undefined : Number(e.target.value))}>
    {all && <option value="">Tous les bâtiments</option>}
    {buildings.map((b) => <option key={b.building_id} value={b.building_id}>Bâtiment {b.building_id} · {useLabel(b.primary_use)}</option>)}
  </select></label>;
}

export function DateFilters({ start, end, setStart, setEnd }: {
  start: string; end: string; setStart: (value: string) => void; setEnd: (value: string) => void;
}) {
  return <>
    <label>Du<input aria-label="Date de début" type="date" value={start} max={end || undefined} onChange={(e) => setStart(e.target.value)} /></label>
    <label>Au<input aria-label="Date de fin" type="date" value={end} min={start || undefined} onChange={(e) => setEnd(e.target.value)} /></label>
  </>;
}

export function Heading({ title, description, period }: { title: string; description: string; period?: string }) {
  return <div className="page-heading"><div><h1>{title}</h1><p>{description}</p></div>
    {period && <span className="period"><CalendarDays size={16} />{period}</span>}
  </div>;
}

export function Panel({ title, detail, children }: { title: string; detail?: string; children: ReactNode }) {
  return <section className="panel"><div className="panel-heading"><h2>{title}</h2>{detail && <p>{detail}</p>}</div>{children}</section>;
}

export function RequestState({ loading, error, retry, empty }: {
  loading?: boolean; error?: string; retry?: () => void; empty?: string;
}) {
  if (loading) return <p className="status" role="status">Chargement des données…</p>;
  if (error) return <div className="status status-error" role="alert"><CircleAlert size={17} />{error}
    {retry && <button className="secondary" onClick={retry}><RefreshCw size={14} /> Réessayer</button>}
  </div>;
  return empty ? <p className="status">{empty}</p> : null;
}
