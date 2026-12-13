import { TimeChart } from "@/components/ConsumptionChart";
import type { Weather } from "@/types/api";

export function WeatherChart({ points, monthly }: { points: Weather[]; monthly: boolean }) {
  return <TimeChart label="Température extérieure moyenne" suffix="°C" monthly={monthly}
    data={points.map(({ timestamp, air_temperature }) => ({ timestamp, air_temperature }))}
    series={[{ key: "air_temperature", label: "Température", color: "#ad5e1c", area: true }]} />;
}
