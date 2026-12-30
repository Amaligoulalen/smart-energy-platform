import type { LucideIcon } from "lucide-react";

export function KpiCard({ label, value, description, icon: Icon, tone = "teal" }: {
  label: string; value: string; description: string; icon: LucideIcon; tone?: "teal" | "blue" | "amber" | "violet";
}) {
  return <section className={`kpi tone-${tone}`}>
    <div className="kpi-label"><span className={`kpi-icon ${tone}`}><Icon size={23} /></span>{label}</div>
    <strong>{value}</strong>
    <p>{description}</p>
  </section>;
}
