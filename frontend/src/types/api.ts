export interface Building {
  building_id: number;
  site_id: number;
  primary_use: string;
  square_feet: number;
  year_built: number | null;
}
export interface Consumption {
  timestamp: string;
  total_kwh: number;
  n_imputed: number;
  n_readings: number;
}
export interface Weather {
  timestamp: string;
  air_temperature: number | null;
}
export interface Kpi {
  building_id: number;
  period_start: string;
  period_end: string;
  total_kwh: number;
  peak_kwh: number;
  mean_kwh: number;
  kwh_per_m2: number;
  completeness: number;
  imputed_share: number;
  mean_change_vs_previous_pct: number | null;
}
export interface Forecast {
  timestamp: string;
  actual_kwh: number;
  predicted_kwh: number;
  mean_abs_error_kwh: number;
  n_hours: number;
}
export interface Metric {
  model_name: string;
  split: "holdout" | "walk_forward" | "building";
  period: string | null;
  building_id: number | null;
  n_obs: number;
  mae: number | null;
  rmse: number | null;
  wape: number | null;
  cv_rmse: number | null;
  nmbe: number | null;
  is_selected: boolean;
}
export interface Anomaly {
  anomaly_id: number;
  building_id: number;
  start_time: string;
  end_time: string;
  duration_hours: number;
  direction: "high" | "low";
  severity: "low" | "medium" | "high";
  excess_kwh: number;
  deviation_pct: number;
  explanation: string;
}
export interface AnomalySummary {
  total: number;
  by_severity: Record<string, number>;
  excess_kwh_high: number;
  buildings_affected: number;
}
export interface Recommendations {
  recommendations: {
    code: string;
    title: string;
    message: string;
    assumption: string | null;
    estimated_saving_kwh: number | null;
  }[];
  disclaimer: string;
}
