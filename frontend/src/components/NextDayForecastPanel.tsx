"use client";

import { useState } from "react";
import { Panel, RequestState } from "@/components/BuildingSelector";
import { TimeChart } from "@/components/ConsumptionChart";
import { useApi } from "@/lib/api";
import { date, modelLabel, unit } from "@/lib/format";

interface NextDayForecast {
  last_reading_at: string;
  generated_at: string;
  model_name: string;
  weather_hours: number;
  readings_last_day: number;
  points: { timestamp: string; predicted_kwh: number }[];
}

const stamp = (value: string) => date(value, {
  day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit",
});

export function NextDayForecastPanel({ buildingId }: { buildingId: number }) {
  const [requested, setRequested] = useState(false);
  const request = useApi<NextDayForecast>(requested ? `/forecast/${buildingId}/next-24h` : null, true);
  const result = request.data;

  return <Panel title="Nouvelle prévision sur 24 h" detail={`Bâtiment ${buildingId} · Calcul à partir des derniers relevés en base.`}>
    <button className="secondary" disabled={request.loading} onClick={() => {
      if (requested) request.retry();
      else setRequested(true);
    }}>{request.loading ? "Calcul en cours…" : "Générer la prévision"}</button>
    <RequestState loading={request.loading} error={request.error} />
    {result && <>
      <p className="note">Dernier relevé mesuré · {stamp(result.last_reading_at)} · {result.readings_last_day}/24 relevés disponibles sur la journée précédente</p>
      <p className="note">Générée le {stamp(result.generated_at)} UTC · {modelLabel(result.model_name)}</p>
      <p className="note">La période prévue suit le dernier relevé disponible. La météo de la veille sert d’estimation ({result.weather_hours}/24 températures disponibles).</p>
      <TimeChart data={result.points} suffix="kWh" hourly label="Nouvelle prévision horaire de consommation"
        series={[{ key: "predicted_kwh", label: "Consommation prévue", color: "#087e77", area: true }]} />
      <p><strong>Total prévu · {unit(result.points.reduce((sum, point) => sum + point.predicted_kwh, 0), "kWh", 1)}</strong></p>
      <details>
        <summary>Afficher les 24 valeurs horaires</summary>
        <div className="table-wrap"><table>
          <thead><tr><th>Heure prévue</th><th>Consommation prévue</th></tr></thead>
          <tbody>{result.points.map((point) => <tr key={point.timestamp}>
            <th scope="row">{stamp(point.timestamp)}</th><td>{unit(point.predicted_kwh, "kWh", 2)}</td>
          </tr>)}</tbody>
        </table></div>
      </details>
    </>}
  </Panel>;
}
