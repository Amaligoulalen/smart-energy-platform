import { Panel, RequestState } from "./BuildingSelector";
import { dateParams, query, useApi } from "@/lib/api";
import { unit } from "@/lib/format";
import type { Consumption } from "@/types/api";

const colors = ["#42b585", "#62afe0", "#f4bd50", "#ef896b"];

export function QuarterShare({ buildingId, start, end }: { buildingId: number; start: string; end: string }) {
  const request = useApi<Consumption[]>(`/consumption/${buildingId}${query({ ...dateParams(start, end), resolution: "month" })}`);
  const sums = [0, 0, 0, 0];
  for (const row of request.data ?? []) {
    const month = Number(row.timestamp.slice(5, 7));
    sums[Math.floor((month - 1) / 3)] += row.total_kwh;
  }
  const total = sums.reduce((a, b) => a + b, 0);
  let offset = 0;
  const stops = sums.map((value, i) => {
    const from = offset;
    offset += total ? value * 100 / total : 0;
    return `${colors[i]} ${from}% ${offset}%`;
  });
  return <Panel title="Répartition trimestrielle" detail="Part de la consommation sur la période">
    <RequestState {...request} empty={total ? undefined : "Aucune consommation à répartir."}/>
    {total > 0 && <>
      <div aria-hidden className="ring" style={{background: `conic-gradient(${stops.join(",")})`}}><span>{unit(total / 1000, "MWh", 1)}</span></div>
      {sums.map((value, i) => <div className="share" key={i}>
        <i style={{background: colors[i]}}/>Trimestre {i + 1}<strong>{unit(value * 100 / total, "%", 1)}</strong><span>{unit(value, "kWh")}</span>
      </div>)}
    </>}
  </Panel>;
}

