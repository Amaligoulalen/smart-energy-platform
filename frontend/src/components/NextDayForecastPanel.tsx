"use client";

import { Sparkles, Clock, Zap, Gauge } from "lucide-react";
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
  const peak = result?.points.length === 24 && result.points.reduce((best, point) => point.predicted_kwh > best.predicted_kwh ? point : best);

  return <Panel title="Nouvelle prévision sur 24 h" detail={`Bâtiment ${buildingId} · Consommation électrique horaire`}>
    <button className="secondary generate" disabled={request.loading} onClick={() => {
      if (requested) request.retry();
      else setRequested(true);
    }}><Sparkles size={17}/>{request.loading ? "Calcul en cours…" : "Générer la prévision"}</button>
    <RequestState loading={request.loading} error={request.error} />
    {result && !peak && <RequestState error="Prévision incomplète. Relancez le calcul." />}
    {result && peak && <>
      <div className="outlook">
        <div><Clock/>Dernier relevé<strong>{stamp(result.last_reading_at)}</strong></div>
        <div><Zap/>Total prévu sur 24 h<strong>{unit(result.points.reduce((sum, point) => sum + point.predicted_kwh, 0), "kWh", 1)}</strong></div>
        <div><Gauge/>Pointe prévue<strong>{unit(peak.predicted_kwh, "kWh", 1)} à {date(peak.timestamp, {hour:"2-digit", minute:"2-digit"})}</strong></div>
      </div>
      <p className="note">Du {stamp(result.points[0].timestamp)} au {stamp(result.points[23].timestamp)} · {result.readings_last_day}/24 relevés disponibles sur la journée précédente</p>
      <TimeChart data={result.points} suffix="kWh" hourly label="Nouvelle prévision horaire de consommation"
        series={[{ key: "predicted_kwh", label: "Consommation prévue", color: "#087e77", area: true }]} />

      <p className="note">{modelLabel(result.model_name)} · Météo estimée à partir de la veille ({result.weather_hours}/24 températures disponibles) · Calcul du {stamp(result.generated_at)} UTC</p>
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
