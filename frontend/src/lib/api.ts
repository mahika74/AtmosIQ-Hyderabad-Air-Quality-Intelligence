export type ProjectMetadata = {
  project_name: string;
  city: string;
  state: string;
  country: string;
  current_phase: string;
  data_readiness: "awaiting_audit" | "audited" | "ingested";
  primary_forecast_target: string;
  station_count: number | null;
  latest_observation_at: string | null;
  message: string;
};

export type SourceRecord = {
  id: string;
  name: string;
  category: "air_quality" | "meteorology";
  url: string;
  status: "pending_audit" | "candidate" | "verified";
  note: string;
};

export type OverviewResponse = {
  project_name: string;
  city: string;
  current_phase: string;
  data_readiness: "awaiting_audit" | "audited" | "ingested";
  station_count: number | null;
  source_files_verified: number | null;
  historical_aqi_observations: number | null;
  pollutant_observations: number | null;
  latest_observation_at: string | null;
  observation_range_start: string | null;
  observation_range_end: string | null;
  anomaly_observation_count: number | null;
  event_candidate_count: number | null;
  forecast_prediction_rows_evaluated: number | null;
  forecast_combinations_evaluated: number | null;
  forecast_intervals_below_nominal_90_pct: number | null;
  forecast_intervals_below_80_pct: number | null;
  coordinate_status: string;
  phase_status: Record<string, boolean>;
  review_notes: string[];
  message: string;
};

export type TrendPoint = {
  station: string;
  period: string;
  mean_ug_m3: number;
  median_ug_m3: number;
  observations: number;
};

export type TrendResponse = {
  status: "available" | "unavailable";
  pollutant: string;
  unit: string;
  timezone: string;
  grain: "day" | "month";
  series: TrendPoint[];
  message?: string;
};

export type ApiPayload = Record<string, unknown>;

async function request<T>(path: string): Promise<T> {
  const response = await fetch(path, { headers: { Accept: "application/json" } });
  if (!response.ok) {
    const detail = await response.text().catch(() => "");
    throw new Error(detail || `API request failed (${response.status})`);
  }
  return response.json() as Promise<T>;
}

export function getMetadata(): Promise<ProjectMetadata> {
  return request<ProjectMetadata>("/api/v1/meta");
}

export function getSources(): Promise<SourceRecord[]> {
  return request<SourceRecord[]>("/api/v1/sources");
}

export function getOverview(): Promise<OverviewResponse> {
  return request<OverviewResponse>("/api/v1/overview");
}

export function getTrends(options: { pollutant?: "pm25" | "pm10"; grain?: "day" | "month"; station?: string; limit?: number } = {}): Promise<TrendResponse> {
  const query = new URLSearchParams();
  if (options.pollutant) query.set("pollutant", options.pollutant);
  if (options.grain) query.set("grain", options.grain);
  if (options.station) query.set("station", options.station);
  if (options.limit != null) query.set("limit", String(options.limit));
  return request<TrendResponse>(`/api/v1/observations/trends?${query.toString()}`);
}

export function getModuleData(moduleId: string): Promise<ApiPayload> {
  const endpoint: Record<string, string> = {
    stations: "/api/v1/stations",
    analytics: "/api/v1/analytics",
    hyperlocal: "/api/v1/hyperlocal",
    events: "/api/v1/events?limit=100",
    forecast: "/api/v1/forecasts",
    models: "/api/v1/models",
    methodology: "/api/v1/methodology",
  };
  const path = endpoint[moduleId];
  if (!path) return Promise.reject(new Error(`Unknown dashboard module: ${moduleId}`));
  return request<ApiPayload>(path);
}
