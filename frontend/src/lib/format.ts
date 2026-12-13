export const number = (value?: number | null, digits = 0) =>
  value == null ? "—" : new Intl.NumberFormat("fr-FR", { maximumFractionDigits: digits }).format(value);
export const unit = (value: number | null | undefined, suffix: string, digits = 0) =>
  value == null ? "—" : `${number(value, digits)} ${suffix}`;

export function date(value: string, options: Intl.DateTimeFormatOptions = { day: "numeric", month: "short", year: "numeric" }) {
  const timestamp = value.includes("T") && !/(?:Z|[+-]\d{2}:?\d{2})$/i.test(value) ? value + "Z" : value;
  return new Intl.DateTimeFormat("fr-FR", { ...options, timeZone: "UTC" }).format(new Date(timestamp));
}

const uses: Record<string, string> = {
  Education: "Enseignement", Office: "Bureaux", "Entertainment/public assembly": "Culture et événements",
  "Public services": "Services publics", "Lodging/residential": "Hébergement et logement",
  "Healthcare": "Santé", "Parking": "Stationnement", "Manufacturing/industrial": "Industrie",
  "Food sales and service": "Restauration et alimentation", "Retail": "Commerce",
  "Warehouse/storage": "Entrepôt", "Services": "Services", "Technology/science": "Sciences et technologie",
  "Utility": "Services techniques", "Other": "Autre", "Religious worship": "Culte",
};
export const useLabel = (value: string) => uses[value] ?? "Autre usage";

const models: Record<string, string> = {
  random_forest: "Forêt aléatoire", ridge: "Régression Ridge", hist_gradient_boosting: "Boosting par histogrammes",
  seasonal_naive_24h: "Même heure la veille", seasonal_naive_168h: "Même heure la semaine précédente",
  hour_of_week_profile: "Profil horaire hebdomadaire",
};
export const modelLabel = (value: string) => models[value] ?? value;
