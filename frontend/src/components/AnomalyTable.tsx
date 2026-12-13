import { date, unit } from "@/lib/format";
import type { Anomaly } from "@/types/api";

export const severityLabels = { low: "Faible", medium: "Modérée", high: "Élevée" };

export function AnomalyTable({ rows }: { rows: Anomaly[] }) {
  return <div className="table-wrap"><table>
    <thead><tr><th>Début</th><th>Bâtiment</th><th>Gravité</th><th>Sens</th><th>Durée</th><th>Écart d’énergie</th><th>Détails</th></tr></thead>
    <tbody>{rows.map((row) => <tr key={row.anomaly_id}>
      <td>{date(row.start_time, { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" })}</td>
      <th scope="row">Bâtiment {row.building_id}</th>
      <td><span className={`badge severity-${row.severity}`}>{severityLabels[row.severity]}</span></td>
      <td>{row.direction === "high" ? "Surconsommation" : "Sous-consommation"}</td>
      <td>{unit(row.duration_hours, "h")}</td><td>{unit(row.excess_kwh, "kWh", 1)}</td>
      <td><details><summary>Explication</summary><p>{row.explanation}</p><p>Fin · {date(row.end_time, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })}</p></details></td>
    </tr>)}</tbody>
  </table></div>;
}
