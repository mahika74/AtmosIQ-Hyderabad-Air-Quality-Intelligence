import { useEffect, useMemo, useState, type ChangeEvent, type ReactNode } from "react";
import { AlertTriangle, CheckCircle2, Database, FileSearch, LoaderCircle, ShieldCheck } from "lucide-react";
import { EChart } from "./EChart";
import { getModuleData, type ApiPayload } from "../lib/api";

type ModuleId = "stations" | "analytics" | "hyperlocal" | "events" | "forecast" | "models" | "methodology";
type Row = Record<string, unknown>;

const moduleCopy: Record<ModuleId, { eyebrow: string; title: string; description: string }> = {
  stations: {
    eyebrow: "Monitoring network",
    title: "Station Explorer",
    description: "Review station-level pollutant coverage and summary statistics. These values describe the monitoring sites, not every nearby neighbourhood.",
  },
  analytics: {
    eyebrow: "Historical measurements",
    title: "Pollution Analytics",
    description: "Explore monthly pollutant behaviour and temporal profiles using the curated 15-minute observations. Historical AQI remains a separate index dataset.",
  },
  hyperlocal: {
    eyebrow: "Concurrent station comparison",
    title: "Hyperlocal Intelligence",
    description: "Compare station readings only where observations share the same timestamp. The coordinate references remain unverified.",
  },
  events: {
    eyebrow: "Statistical monitoring",
    title: "Pollution Event Intelligence",
    description: "Inspect grouped unusual-measurement candidates generated from past-only, station-specific baselines.",
  },
  forecast: {
    eyebrow: "Retrospective forecast evaluation",
    title: "Forecast Centre",
    description: "Review out-of-sample PM2.5 forecast performance against recorded test-period observations. This is not a live forecast feed.",
  },
  models: {
    eyebrow: "Candidate model governance",
    title: "Model Intelligence",
    description: "Inspect station/horizon performance and prediction-interval calibration before any model can be considered for operational use.",
  },
  methodology: {
    eyebrow: "Data provenance and safeguards",
    title: "Data & Methodology",
    description: "Review verified source files, processing boundaries, model safeguards and known limitations.",
  },
};

function records(value: unknown): Row[] {
  return Array.isArray(value) ? value.filter((item): item is Row => typeof item === "object" && item !== null && !Array.isArray(item)) : [];
}

function object(value: unknown): Row {
  return typeof value === "object" && value !== null && !Array.isArray(value) ? value as Row : {};
}

function string(value: unknown, fallback = "—"): string {
  if (value === null || value === undefined || value === "") return fallback;
  if (typeof value === "number") return new Intl.NumberFormat("en-IN", { maximumFractionDigits: 2 }).format(value);
  if (typeof value === "boolean") return value ? "Yes" : "No";
  return String(value);
}

function dataUnavailable(payload: ApiPayload | null): boolean {
  return payload?.status === "unavailable" || payload?.status === "awaiting_audit";
}

export function IntegratedModule({ moduleId }: { moduleId: ModuleId }) {
  const [payload, setPayload] = useState<ApiPayload | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError(null);
    getModuleData(moduleId)
      .then((result) => {
        if (active) setPayload(result);
      })
      .catch((reason: unknown) => {
        if (active) setError(reason instanceof Error ? reason.message : "Could not load this module.");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => { active = false; };
  }, [moduleId]);

  const copy = moduleCopy[moduleId];
  return (
    <section className="module-page integrated-module">
      <div className="eyebrow"><span className="eyebrow-pulse" /> {copy.eyebrow.toUpperCase()}</div>
      <h1>{copy.title}</h1>
      <p className="module-description">{copy.description}</p>
      {loading ? (
        <div className="module-state"><LoaderCircle size={20} className="spin-icon" /> Loading verified data products…</div>
      ) : error ? (
        <div className="module-state module-state-error"><AlertTriangle size={18} /><div><strong>Could not load module data</strong><span>{error}</span></div></div>
      ) : !payload || dataUnavailable(payload) ? (
        <div className="module-empty-card">
          <div className="module-empty-icon"><Database size={24} /></div>
          <div className="section-kicker">DATA PRODUCT NOT AVAILABLE</div>
          <h2>Verified outputs are not available to this API yet</h2>
          <p>{string(payload?.message, "Run the Phase 2–6 pipeline from the project root, then restart the API server.")}</p>
        </div>
      ) : (
        <ModuleContent moduleId={moduleId} payload={payload} />
      )}
    </section>
  );
}

function ModuleContent({ moduleId, payload }: { moduleId: ModuleId; payload: ApiPayload }) {
  if (moduleId === "stations") return <StationsContent payload={payload} />;
  if (moduleId === "analytics") return <AnalyticsContent payload={payload} />;
  if (moduleId === "hyperlocal") return <HyperlocalContent payload={payload} />;
  if (moduleId === "events") return <EventsContent payload={payload} />;
  if (moduleId === "forecast") return <ForecastContent payload={payload} />;
  if (moduleId === "models") return <ModelsContent payload={payload} />;
  return <MethodologyContent payload={payload} />;
}

function SectionPanel({ title, kicker, children }: { title: string; kicker?: string; children: ReactNode }) {
  return (
    <section className="panel data-panel">
      <div className="panel-heading"><div>{kicker && <div className="section-kicker">{kicker}</div>}<h3>{title}</h3></div></div>
      {children}
    </section>
  );
}

function DataTable({ rows, columns, empty = "No rows are available." }: { rows: Row[]; columns: string[]; empty?: string }) {
  if (!rows.length) return <div className="table-empty">{empty}</div>;
  return (
    <div className="table-scroll">
      <table className="data-table">
        <thead><tr>{columns.map((column) => <th key={column}>{column.replace(/_/g, " ")}</th>)}</tr></thead>
        <tbody>
          {rows.map((row, index) => (
            <tr key={`${string(row.event_id, "row")}-${index}`}>
              {columns.map((column) => <td key={column}>{string(row[column])}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function StatusNote({ children, warning = false }: { children: ReactNode; warning?: boolean }) {
  return <div className={`integration-note ${warning ? "integration-note-warning" : ""}`}>{warning ? <AlertTriangle size={16} /> : <ShieldCheck size={16} />}<span>{children}</span></div>;
}

function StationsContent({ payload }: { payload: ApiPayload }) {
  const stations = records(payload.stations);
  const rows = stations.map((station) => {
    const pollutants = object(station.pollutants);
    const pm25 = object(pollutants.PM25);
    const pm10 = object(pollutants.PM10);
    return {
      station: station.station,
      pm25_median: pm25.median_ug_m3,
      pm25_p95: pm25.p95_ug_m3,
      pm25_coverage: pm25.coverage_pct,
      pm10_median: pm10.median_ug_m3,
      pm10_p95: pm10.p95_ug_m3,
      pm10_coverage: pm10.coverage_pct,
      coordinate_status: station.coordinate_status,
    };
  });
  return (
    <div className="module-stack">
      <div className="mini-metric-grid">
        <MiniMetric label="MONITORING STATIONS" value={stations.length} />
        <MiniMetric label="POLLUTANTS" value="PM2.5 + PM10" />
        <MiniMetric label="TIME BASIS" value="15-minute source grid" />
      </div>
      <SectionPanel title="Station coverage and concentration summary" kicker="PHASE 6 / STATION INTELLIGENCE">
        <DataTable rows={rows} columns={["station", "pm25_median", "pm25_p95", "pm25_coverage", "pm10_median", "pm10_p95", "pm10_coverage", "coordinate_status"]} />
      </SectionPanel>
      <StatusNote warning>{string(payload.coordinate_warning, "Station coordinates require external verification.")} {string(payload.message, "")}</StatusNote>
    </div>
  );
}

function AnalyticsContent({ payload }: { payload: ApiPayload }) {
  const monthly = records(payload.monthly);
  const yearlyAqi = records(payload.aqi_yearly);
  const [selectedStation, setSelectedStation] = useState("All stations");
  const stationOptions = useMemo(() => ["All stations", ...Array.from(new Set(monthly.map((row) => string(row.station_name, ""))).values()).filter(Boolean).sort()], [monthly]);
  const visible = selectedStation === "All stations" ? monthly : monthly.filter((row) => row.station_name === selectedStation);
  const periods = Array.from(new Set(visible.map((row) => string(row.local_year_month, "")))).filter(Boolean).sort();
  const chartSeries = selectedStation === "All stations" ? stationOptions.slice(1) : [selectedStation];
  const chartOption = {
    tooltip: { trigger: "axis" as const },
    legend: { bottom: 0, textStyle: { color: "#718579", fontSize: 10 } },
    grid: { left: 48, right: 20, top: 24, bottom: 52 },
    xAxis: { type: "category" as const, data: periods, axisLabel: { color: "#84958c", fontSize: 9 } },
    yAxis: { type: "value" as const, name: "µg/m³", nameTextStyle: { color: "#84958c" }, axisLabel: { color: "#84958c", fontSize: 9 }, splitLine: { lineStyle: { color: "#edf2ee" } } },
    series: chartSeries.map((station) => ({
      name: station,
      type: "line" as const,
      smooth: true,
      showSymbol: false,
      connectNulls: false,
      data: periods.map((period) => {
        const row = visible.find((item) => item.station_name === station && item.local_year_month === period);
        const value = row?.pm25_mean_ug_m3;
        return typeof value === "number" && Number.isFinite(value) ? value : null;
      }),
    })),
  };
  return (
    <div className="module-stack">
      <SectionPanel title="Monthly mean PM2.5 by station" kicker="CURATED OBSERVATIONS / ASIA-KOLKATA">
        <div className="panel-toolbar"><label htmlFor="analytics-station">Station</label><select id="analytics-station" value={selectedStation} onChange={(event: ChangeEvent<HTMLSelectElement>) => setSelectedStation(event.target.value)}>{stationOptions.map((station) => <option key={station}>{station}</option>)}</select><span>Observed concentration · µg/m³</span></div>
        {periods.length ? <EChart option={chartOption} height={330} ariaLabel="Monthly mean PM2.5 across Hyderabad monitoring stations" /> : <div className="table-empty">Phase 4 monthly data is not available.</div>}
      </SectionPanel>
      <SectionPanel title="Historical AQI by year" kicker="SEPARATE INDEX DATASET">
        <StatusNote warning>{string(payload.historical_aqi_note, "Historical AQI is not PM2.5 concentration.")}</StatusNote>
        <DataTable rows={yearlyAqi.slice(0, 24)} columns={["station_name", "year", "observations", "aqi_mean", "aqi_median", "aqi_min", "aqi_max"]} />
      </SectionPanel>
      <SectionPanel title="Coverage and sensor review" kicker="DATA QUALITY">
        <DataTable rows={records(payload.quality).slice(0, 24)} columns={["station", "feature", "valid_count", "missing_count", "coverage_pct", "empty_for_entire_station_file"]} />
      </SectionPanel>
    </div>
  );
}

function HyperlocalContent({ payload }: { payload: ApiPayload }) {
  return (
    <div className="module-stack">
      <StatusNote warning>{string(payload.coordinate_warning, "Coordinates remain unverified.")} {string(payload.comparison_scope, "")}</StatusNote>
      <div className="two-panel-grid">
        <SectionPanel title="Station pair distances" kicker="STRAIGHT-LINE APPROXIMATION">
          <DataTable rows={records(payload.distances)} columns={["station_a", "station_b", "straight_line_distance_km", "coordinate_status_a", "coordinate_status_b"]} />
        </SectionPanel>
        <SectionPanel title="Same-time co-movement" kicker="CORRELATION IS NOT CAUSATION">
          <DataTable rows={records(payload.associations)} columns={["pollutant", "station_a", "station_b", "paired_same_timestamp_n", "pearson_r", "spearman_rho"]} />
        </SectionPanel>
      </div>
      <SectionPanel title="Monthly concurrent station comparison" kicker="RELATIVE TO CONCURRENT STATION MEDIAN">
        <DataTable rows={records(payload.monthly_comparison).slice(0, 80)} columns={["month_ist", "station", "pollutant", "valid_same_timestamp_observations", "median_station_value_ug_m3", "median_delta_from_concurrent_station_median_ug_m3", "share_above_concurrent_station_median_pct"]} />
      </SectionPanel>
    </div>
  );
}

function EventsContent({ payload }: { payload: ApiPayload }) {
  const items = records(payload.items);
  return (
    <div className="module-stack">
      <div className="mini-metric-grid"><MiniMetric label="GROUPED CANDIDATES" value={string(payload.total, "0")} /><MiniMetric label="SHOWING" value={items.length} /><MiniMetric label="INTERPRETATION" value="Review only" /></div>
      <StatusNote warning>{string(payload.disclaimer, string(payload.message, "Candidates are not confirmed incidents."))}</StatusNote>
      <SectionPanel title="Most recent grouped candidates" kicker="PHASE 6 / EVENT INTELLIGENCE">
        <DataTable rows={items} columns={["station_name", "pollutant", "start_utc", "end_utc", "duration_minutes", "anomaly_observation_count", "peak_value_ug_m3", "peak_robust_score", "event_strength"]} />
      </SectionPanel>
      <SectionPanel title="Individual anomaly observations" kicker="LATEST INVESTIGATION SIGNALS">
        <div className="inline-link-note">The detailed observation feed is available from <code>/api/v1/anomalies</code>.</div>
      </SectionPanel>
    </div>
  );
}

function ForecastContent({ payload }: { payload: ApiPayload }) {
  const performance = records(payload.by_station_horizon);
  const monthly = records(payload.by_month);
  return (
    <div className="module-stack">
      <StatusNote warning>{string(payload.disclaimer, "Forecasts are retrospective evaluation results, not live predictions.")}</StatusNote>
      <SectionPanel title="Out-of-sample performance by station and horizon" kicker="PHASE 5 MODELS / PHASE 6 RECONCILIATION">
        <DataTable rows={performance} columns={["station", "horizon", "n", "mae_ug_m3", "skill_vs_persistence_pct", "test_interval_coverage_pct", "interval_status"]} />
      </SectionPanel>
      <SectionPanel title="Monthly retrospective error review" kicker="NOT A LIVE DRIFT DETECTOR">
        <DataTable rows={monthly.slice(-60)} columns={["station", "horizon", "target_month_ist", "n", "mae_ug_m3", "rmse_ug_m3", "interval_coverage_pct"]} />
      </SectionPanel>
    </div>
  );
}

function ModelsContent({ payload }: { payload: ApiPayload }) {
  const intervals = records(payload.interval_review);
  const performance = records(payload.station_horizon_performance);
  return (
    <div className="module-stack">
      <div className="mini-metric-grid">
        <MiniMetric label="CANDIDATE MODELS" value={string(payload.candidate_models_trained, "—")} />
        <MiniMetric label="POSITIVE VS PERSISTENCE" value={`${string(payload.test_skill_positive_station_horizons, "—")} / ${string(payload.test_station_horizon_combinations, "—")}`} />
        <MiniMetric label="PRODUCTION PROMOTIONS" value={string(payload.models_promoted_to_production, "0")} />
      </div>
      <StatusNote warning>{string(payload.status_note, "Candidate models only; calibration review remains required.")}</StatusNote>
      <SectionPanel title="Prediction interval calibration" kicker="NOMINAL 90% TEST COVERAGE">
        <DataTable rows={intervals} columns={["station", "horizon", "n", "test_interval_coverage_pct", "mean_interval_width_ug_m3", "interval_status"]} />
      </SectionPanel>
      <SectionPanel title="Station / horizon candidate performance" kicker={string(payload.candidate_model, "CANDIDATE MODEL")}>
        <DataTable rows={performance} columns={["station", "horizon", "n", "mae_ug_m3", "skill_vs_persistence_pct", "test_interval_coverage_pct", "interval_status"]} />
      </SectionPanel>
    </div>
  );
}

function MethodologyContent({ payload }: { payload: ApiPayload }) {
  const summaries = object(payload.phase_summaries);
  const sourceRows = records(payload.source_files);
  const separationRules = Array.isArray(payload.separation_rules) ? payload.separation_rules.map(String) : [];
  const modelSafeguards = Array.isArray(payload.model_safeguards) ? payload.model_safeguards.map(String) : [];
  const spatialLimitations = Array.isArray(payload.spatial_limitations) ? payload.spatial_limitations.map(String) : [];
  const phases = ["phase3", "phase4", "phase5", "phase6"];
  return (
    <div className="module-stack">
      <div className="mini-metric-grid">{phases.map((phase) => <MiniMetric key={phase} label={phase.toUpperCase()} value={string(object(summaries[phase]).status, summaries[phase] ? "Available" : "Not found")} />)}</div>
      <SectionPanel title="Original source-file manifest" kicker="SOURCE PROVENANCE">
        <DataTable rows={sourceRows} columns={["source_file", "station", "dataset_family", "expected_size_bytes", "expected_sha256"]} />
      </SectionPanel>
      <div className="two-panel-grid">
        <SectionPanel title="Data handling rules"><RuleList items={separationRules} /></SectionPanel>
        <SectionPanel title="Model safeguards"><RuleList items={modelSafeguards} /></SectionPanel>
      </div>
      <SectionPanel title="Geospatial limitations"><RuleList items={spatialLimitations} /></SectionPanel>
      <div className="report-links"><a href="/api/v1/reports/3" target="_blank" rel="noreferrer"><FileSearch size={15} /> Phase 3 report</a><a href="/api/v1/reports/4" target="_blank" rel="noreferrer"><FileSearch size={15} /> Phase 4 report</a><a href="/api/v1/reports/5" target="_blank" rel="noreferrer"><FileSearch size={15} /> Phase 5 report</a><a href="/api/v1/reports/6" target="_blank" rel="noreferrer"><FileSearch size={15} /> Phase 6 report</a></div>
    </div>
  );
}

function RuleList({ items }: { items: string[] }) {
  return <ul className="rule-list">{items.map((item) => <li key={item}><CheckCircle2 size={15} />{item}</li>)}</ul>;
}

function MiniMetric({ label, value }: { label: string; value: ReactNode }) {
  return <div className="mini-metric"><span>{label}</span><strong>{value}</strong></div>;
}
