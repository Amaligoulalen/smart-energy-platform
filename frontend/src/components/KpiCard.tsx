import type { LucideIcon } from "lucide-react";

export function KpiCard({ label, value, description, icon: Icon, tone = "teal" }: {
  label: string; value: string; description: string; icon: LucideIcon; tone?: "teal" | "blue" | "amber" | "violet";
}) {
  return <section className="kpi">
    <div className="kpi-label"><span className={`kpi-icon ${tone}`}><Icon size={18} /></span>{label}</div>
    <strong>{value}</strong>
    <p>{description}</p>
  </section>;
}
