import { Lightbulb } from "lucide-react";
import { unit, useLabel } from "@/lib/format";
import type { Recommendations } from "@/types/api";

export function RecommendationPanel({ data, primaryUse }: { data: Recommendations; primaryUse: string }) {
  if (!data.recommendations.length) return <p className="status">Aucune recommandation pour cette période.</p>;
  return <div className="recommendations">
    {data.recommendations.map((item) => <article key={item.code}>
      <h3><Lightbulb size={16} />{item.title}</h3>
      <p>{item.message.replace(`(${primaryUse})`, `(${useLabel(primaryUse).toLowerCase()})`)}</p>
      {item.estimated_saving_kwh != null && <strong>Économie estimée · {unit(item.estimated_saving_kwh, "kWh")}</strong>}
      {item.assumption && <p>{item.assumption}</p>}
    </article>)}
    <p className="note">{data.disclaimer.replace("; ", ". ").replace("elles ne sont pas des économies mesurées.", "Les économies réelles restent à mesurer.")}</p>
  </div>;
}
