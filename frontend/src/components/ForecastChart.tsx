import { TimeChart } from "@/components/ConsumptionChart";
import type { Forecast } from "@/types/api";

export function ForecastChart({ points, monthly }: { points: Forecast[]; monthly: boolean }) {
  return <TimeChart label="Comparaison des consommations observées et prévues" suffix="kWh" monthly={monthly}
    data={points.map(({ timestamp, actual_kwh, predicted_kwh }) => ({ timestamp, actual_kwh, predicted_kwh }))}
    series={[
      { key: "actual_kwh", label: "Observée", color: "#087e77", area: true },
      { key: "predicted_kwh", label: "Prévue", color: "#5363be", dashed: true },
    ]} />;
}
