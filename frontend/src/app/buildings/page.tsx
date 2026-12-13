"use client";

import { Building2, Gauge, MapPin, Search, Zap } from "lucide-react";
import { useState } from "react";
import { Heading, Panel, RequestState, useBuildings } from "@/components/BuildingSelector";
import { KpiCard } from "@/components/KpiCard";
import { query, useApi } from "@/lib/api";
import { number, unit, useLabel } from "@/lib/format";
import type { Kpi } from "@/types/api";

export default function Buildings() {
  const { buildings, ...request } = useBuildings(undefined);
  const [site, setSite] = useState("");
  const [use, setUse] = useState("");
  const [search, setSearch] = useState("");
  const [sort, setSort] = useState("total");
  const kpis = useApi<Kpi[]>(`/kpi${query({ site_id: site, primary_use: use, limit: 1000 })}`);
  const byId = new Map(kpis.data?.map((k) => [k.building_id, k]));
  const sites = [...new Set(buildings.map((b) => b.site_id))].sort((a, b) => a - b);
  const uses = [...new Set(buildings.map((b) => b.primary_use))].sort((a, b) => useLabel(a).localeCompare(useLabel(b), "fr"));
  const rows = buildings.filter((b) => (!site || b.site_id === Number(site)) && (!use || b.primary_use === use)
    && (!search.trim() || String(b.building_id).includes(search.trim()) || useLabel(b.primary_use).toLowerCase().includes(search.trim().toLowerCase())))
    .sort((a, b) => {
      if (sort === "id") return a.building_id - b.building_id;
      const key = sort === "intensity" ? "kwh_per_m2" : "total_kwh";
      return (byId.get(b.building_id)?.[key] ?? -1) - (byId.get(a.building_id)?.[key] ?? -1);
    });
  const ranked = rows.filter((b) => byId.has(b.building_id));
  const total = ranked.reduce((sum, b) => sum + byId.get(b.building_id)!.total_kwh, 0);
  const leaders = [...ranked].sort((a, b) => byId.get(b.building_id)!.total_kwh - byId.get(a.building_id)!.total_kwh).slice(0, 6);
  const maximum = leaders.length ? byId.get(leaders[0].building_id)!.total_kwh : 0;

  return <>
    <Heading title="Parc de bâtiments" description="Comparez les usages, les surfaces et les consommations des bâtiments." />
    <RequestState {...request} />
    <div className="filters">
      <label>Site<select value={site} onChange={(e) => setSite(e.target.value)}><option value="">Tous les sites</option>{sites.map((s) => <option key={s} value={s}>Site {s}</option>)}</select></label>
      <label>Usage<select value={use} onChange={(e) => setUse(e.target.value)}><option value="">Tous les usages</option>
        {uses.map((u) => <option key={u} value={u}>{useLabel(u)}</option>)}</select></label>
      <label>Rechercher<span className="search"><Search size={16} /><input type="search" placeholder="Numéro ou usage" value={search} onChange={(e) => setSearch(e.target.value)} /></span></label>
      <label>Trier par<select value={sort} onChange={(e) => setSort(e.target.value)}><option value="total">Consommation totale</option><option value="intensity">Intensité énergétique</option><option value="id">Numéro du bâtiment</option></select></label>
    </div>
    <RequestState {...kpis} />
    {request.data && <div className="kpis">
      <KpiCard icon={Building2} label="Bâtiments affichés" value={number(rows.length)} description="Selon les filtres actifs" />
      <KpiCard icon={MapPin} tone="blue" label="Sites représentés" value={number(new Set(rows.map((b) => b.site_id)).size)} description="Dans la sélection" />
      <KpiCard icon={Zap} tone="violet" label="Consommation cumulée" value={unit(ranked.length ? total : undefined, "kWh")} description="Sur les périodes disponibles" />
      <KpiCard icon={Gauge} tone="amber" label="Surface totale" value={unit(rows.reduce((sum, b) => sum + b.square_feet * 0.09290304, 0), "m²")} description="Surface des bâtiments affichés" />
    </div>}
    {!!leaders.length && <Panel title="Bâtiments les plus consommateurs" detail="Les six premières consommations de la sélection.">
      <div className="bars">{leaders.map((b) => {
        const volume = byId.get(b.building_id)!.total_kwh;
        return <div key={b.building_id} className="bar-row"><span>Bâtiment {b.building_id}</span>
          <span className="bar-track" aria-hidden="true"><span style={{ width: `${maximum ? volume / maximum * 100 : 0}%` }} /></span>
          <strong>{unit(volume, "kWh")}</strong></div>;
      })}</div>
    </Panel>}
    <Panel title="Inventaire">
      {request.data && (rows.length ? <div className="table-wrap"><table><thead><tr>
        <th>Bâtiment</th><th>Site</th><th>Usage</th><th>Surface</th><th>Consommation</th><th>Intensité</th>
      </tr></thead><tbody>{rows.map((b) => <tr key={b.building_id}>
        <th scope="row">Bâtiment {b.building_id}</th><td>Site {b.site_id}</td><td>{useLabel(b.primary_use)}</td>
        <td>{unit(b.square_feet * 0.09290304, "m²")}</td><td>{unit(byId.get(b.building_id)?.total_kwh, "kWh")}</td>
        <td>{unit(byId.get(b.building_id)?.kwh_per_m2, "kWh/m²", 1)}</td>
      </tr>)}</tbody></table></div> : <RequestState empty="Aucun bâtiment ne correspond aux filtres." />)}
    </Panel>
  </>;
}
