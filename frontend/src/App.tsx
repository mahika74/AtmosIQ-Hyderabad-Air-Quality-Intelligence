import { useEffect, useState, type ReactNode } from "react";
import {
  Activity,
  AlertTriangle,
  ArrowUpRight,
  BarChart3,
  CloudSun,
  Database,
  ExternalLink,
  Gauge,
  MapPinned,
  Menu,
  RadioTower,
  ShieldCheck,
  Sparkles,
  Wind,
  X,
  type LucideIcon,
} from "lucide-react";
import { EChart } from "./components/EChart";
import { IntegratedModule } from "./components/IntegratedModule";
import {
  getOverview,
  getSources,
  getTrends,
  type OverviewResponse,
  type SourceRecord,
  type TrendResponse,
} from "./lib/api";

type ModuleId = "overview" | "stations" | "analytics" | "hyperlocal" | "events" | "forecast" | "models" | "methodology";
type NavigationItem = { id: ModuleId; label: string; icon: LucideIcon };

const navigation: NavigationItem[] = [
  { id: "overview", label: "Overview", icon: Gauge },
  { id: "stations", label: "Station Explorer", icon: RadioTower },
  { id: "analytics", label: "Pollution Analytics", icon: BarChart3 },
  { id: "hyperlocal", label: "Hyperlocal Intelligence", icon: MapPinned },
  { id: "events", label: "Event Intelligence", icon: AlertTriangle },
  { id: "forecast", label: "Forecast Centre", icon: CloudSun },
  { id: "models", label: "Model Intelligence", icon: Activity },
  { id: "methodology", label: "Data & Methodology", icon: Database },
];

const fallbackOverview: OverviewResponse = {
  project_name: "AtmosIQ",
  city: "Hyderabad",
  current_phase: "Phase 7 — Backend and Frontend Integration",
  data_readiness: "awaiting_audit",
  station_count: null,
  source_files_verified: null,
  historical_aqi_observations: null,
  pollutant_observations: null,
  latest_observation_at: null,
  observation_range_start: null,
  observation_range_end: null,
  anomaly_observation_count: null,
  event_candidate_count: null,
  forecast_prediction_rows_evaluated: null,
  forecast_combinations_evaluated: null,
  forecast_intervals_below_nominal_90_pct: null,
  forecast_intervals_below_80_pct: null,
  coordinate_status: "not_verified",
  phase_status: { phase3: false, phase4: false, phase5: false, phase6: false, parquet_available: false },
  review_notes: ["Run the Phase 2–6 data pipeline to generate verified dashboard data."],
  message: "The dashboard is waiting for the verified local data products.",
};

const fallbackSources: SourceRecord[] = [
  { id: "opencity-hyderabad-2017-2023", name: "OpenCity — Hyderabad Hourly AQI Resources", category: "air_quality", url: "https://data.opencity.in/dataset/hyderabad-hourly-air-quality-reports", status: "pending_audit", note: "Historical AQI is a separate index dataset, not PM2.5 concentration." },
  { id: "opencity-hyderabad-2024-2025", name: "OpenCity — Hyderabad Station Pollutant Resources", category: "air_quality", url: "https://data.opencity.in/", status: "candidate", note: "Four station-specific 15-minute pollutant files are checksum-verified and curated separately." },
  { id: "open-meteo", name: "Open-Meteo historical weather", category: "meteorology", url: "https://open-meteo.com/", status: "candidate", note: "External weather enrichment is not currently connected." },
];

function App() {
  const [activeModule, setActiveModule] = useState<ModuleId>("overview");
  const [overview, setOverview] = useState<OverviewResponse>(fallbackOverview);
  const [sources, setSources] = useState<SourceRecord[]>(fallbackSources);
  const [apiConnected, setApiConnected] = useState(false);
  const [mobileNavOpen, setMobileNavOpen] = useState(false);

  useEffect(() => {
    let active = true;
    Promise.all([getOverview(), getSources()])
      .then(([nextOverview, nextSources]) => {
        if (!active) return;
        setOverview(nextOverview);
        setSources(nextSources);
        setApiConnected(true);
      })
      .catch(() => {
        if (active) setApiConnected(false);
      });
    return () => { active = false; };
  }, []);

  const activeLabel = navigation.find((item) => item.id === activeModule)?.label ?? "Overview";
  const navigate = (module: ModuleId) => {
    setActiveModule(module);
    setMobileNavOpen(false);
  };

  return (
    <div className="app-shell">
      {mobileNavOpen && <button className="mobile-scrim" aria-label="Close menu" onClick={() => setMobileNavOpen(false)} />}
      <aside className={`sidebar ${mobileNavOpen ? "sidebar-open" : ""}`}>
        <div className="brand-lockup">
          <div className="brand-mark"><Wind size={22} strokeWidth={2.1} /></div>
          <div><div className="brand-name">Atmos<span>IQ</span></div><div className="brand-caption">ATMOSPHERIC INTELLIGENCE</div></div>
          <button className="icon-button sidebar-close" aria-label="Close navigation" onClick={() => setMobileNavOpen(false)}><X size={18} /></button>
        </div>
        <div className="workspace-label">WORKSPACE</div>
        <nav className="primary-nav" aria-label="Main navigation">
          {navigation.map((item) => {
            const Icon = item.icon;
            return <button key={item.id} className={`nav-item ${activeModule === item.id ? "active" : ""}`} onClick={() => navigate(item.id)}><Icon size={18} strokeWidth={1.9} /><span>{item.label}</span>{item.id === "overview" && <span className="nav-live-dot" />}</button>;
          })}
        </nav>
        <div className="sidebar-bottom">
          <div className="location-card"><div className="location-icon"><MapPinned size={17} /></div><div className="location-copy"><span>INITIAL REGION</span><strong>Hyderabad, India</strong></div><span className="location-chevron">⌄</span></div>
          <div className="sidebar-footnote"><span className="footnote-dot" /> Data quality comes first.</div>
          <div className="sidebar-version">ATMOSIQ / PHASE 7</div>
        </div>
      </aside>

      <main className="main-area">
        <header className="topbar">
          <div className="topbar-left"><button className="icon-button mobile-menu" aria-label="Open navigation" onClick={() => setMobileNavOpen(true)}><Menu size={19} /></button><div className="breadcrumb"><span>AtmosIQ</span><span className="breadcrumb-divider">/</span><strong>{activeLabel}</strong></div></div>
          <div className="topbar-right"><span className={`api-indicator ${apiConnected ? "connected" : "disconnected"}`}><span className="indicator-dot" /> {apiConnected ? "API connected" : "API unavailable"}</span><div className="topbar-avatar">H</div></div>
        </header>
        <div className="page-content">
          {activeModule === "overview" ? <OverviewPage overview={overview} sources={sources} apiConnected={apiConnected} /> : <IntegratedModule moduleId={activeModule} />}
          <footer className="page-footer"><span>© 2026 AtmosIQ</span><span>Observed data ≠ model prediction</span><span>Built for transparent environmental intelligence</span></footer>
        </div>
      </main>
    </div>
  );
}

function OverviewPage({ overview, sources, apiConnected }: { overview: OverviewResponse; sources: SourceRecord[]; apiConnected: boolean }) {
  const [trend, setTrend] = useState<TrendResponse | null>(null);
  const [trendError, setTrendError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    getTrends({ pollutant: "pm25", grain: "month", limit: 24 })
      .then((result) => { if (active) setTrend(result); })
      .catch((reason: unknown) => { if (active) setTrendError(reason instanceof Error ? reason.message : "Trend data unavailable."); });
    return () => { active = false; };
  }, []);

  const trendPeriods = Array.from(new Set((trend?.series ?? []).map((point) => point.period))).sort();
  const trendStations = Array.from(new Set((trend?.series ?? []).map((point) => point.station))).sort();
  const trendOption = {
    tooltip: { trigger: "axis" as const },
    legend: { bottom: 0, textStyle: { color: "#718579", fontSize: 10 } },
    grid: { left: 48, right: 18, top: 20, bottom: 48 },
    xAxis: { type: "category" as const, data: trendPeriods, axisLabel: { color: "#84958c", fontSize: 9 } },
    yAxis: { type: "value" as const, name: "µg/m³", nameTextStyle: { color: "#84958c" }, axisLabel: { color: "#84958c", fontSize: 9 }, splitLine: { lineStyle: { color: "#edf2ee" } } },
    series: trendStations.map((station) => ({
      name: station,
      type: "line" as const,
      smooth: true,
      showSymbol: false,
      connectNulls: false,
      data: trendPeriods.map((period) => trend?.series.find((point) => point.station === station && point.period === period)?.mean_ug_m3 ?? null),
    })),
  };
  const hasData = overview.data_readiness === "ingested";
  const latestText = overview.latest_observation_at ? new Date(overview.latest_observation_at).toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short" }) : "Not available";
  const steps = [
    ["01", "Data audit", true],
    ["02", "Curated data products", Boolean(overview.phase_status.phase3)],
    ["03", "Exploratory analysis", Boolean(overview.phase_status.phase4)],
    ["04", "Forecast evaluation", Boolean(overview.phase_status.phase5)],
    ["05", "Original intelligence", Boolean(overview.phase_status.phase6)],
    ["06", "Application integration", apiConnected],
  ] as const;

  return (
    <>
      <section className="welcome-row">
        <div>
          <div className="eyebrow"><span className="eyebrow-pulse" /> CITY INTELLIGENCE / {overview.city.toUpperCase()}</div>
          <h1>Understand the air.<br /><span>Predict with evidence.</span></h1>
          <p className="welcome-description">Hyperlocal air-quality analysis for Hyderabad, built from audited monitoring data, explainable machine learning and transparent uncertainty.</p>
        </div>
        <div className="hero-orbit" aria-hidden="true"><div className="orbit-ring orbit-ring-one" /><div className="orbit-ring orbit-ring-two" /><div className="orbit-core"><Wind size={34} strokeWidth={1.4} /></div><span className="orbit-label orbit-label-top">PM2.5</span><span className="orbit-label orbit-label-bottom">HYD / IN</span></div>
      </section>

      <section className={`data-banner ${hasData ? "data-banner-ready" : ""}`}>
        <div className="banner-icon">{hasData ? <ShieldCheck size={19} /> : <AlertTriangle size={19} />}</div>
        <div className="banner-copy"><strong>{hasData ? "Verified data products connected" : "Waiting for generated data products"}</strong><span>{overview.message}</span></div>
        <span className="banner-phase">{apiConnected ? "PHASE 7 / CONNECTED" : "API UNAVAILABLE"}</span>
      </section>

      <section className="section-heading-row"><div><div className="section-kicker">PROJECT SNAPSHOT</div><h2>Hyderabad at a glance</h2></div><div className="snapshot-date"><CloudSun size={15} /> Latest source observation: {latestText}</div></section>
      <section className="metric-grid">
        <MetricCard icon={<RadioTower size={18} />} label="MONITORING STATIONS" value={formatMetric(overview.station_count)} foot="Four pilot monitoring locations" accent="green" />
        <MetricCard icon={<Database size={18} />} label="POLLUTANT OBSERVATIONS" value={formatMetric(overview.pollutant_observations)} foot="15-minute source observations" accent="blue" />
        <MetricCard icon={<Activity size={18} />} label="ANOMALY OBSERVATIONS" value={formatMetric(overview.anomaly_observation_count)} foot="Statistical review signals only" accent="amber" />
        <MetricCard icon={<Sparkles size={18} />} label="EVENT CANDIDATES" value={formatMetric(overview.event_candidate_count)} foot="Grouped investigation candidates" accent="violet" />
      </section>

      <section className="content-grid">
        <div className="panel trend-panel">
          <div className="panel-heading"><div><div className="section-kicker">OBSERVED CONCENTRATIONS</div><h3>Monthly PM2.5 trend by station</h3></div><span className="panel-tag">µg/m³ · IST</span></div>
          {trend?.status === "available" && trendPeriods.length ? <EChart option={trendOption} height={240} ariaLabel="Monthly observed PM2.5 trends by station" /> : <div className="chart-empty-state"><div className="chart-grid-lines"><span /><span /><span /><span /></div><div className="empty-chart-content"><div className="empty-chart-icon"><BarChart3 size={22} /></div><strong>{trendError ? "Trend service unavailable" : "No trend series available"}</strong><span>{trendError ?? trend?.message ?? "Generate Phase 3 curated Parquet outputs and ensure PyArrow is installed."}</span></div></div>}
          <div className="panel-footnote"><span className="legend-dot" /> Observed PM2.5 concentrations <span className="footnote-separator">·</span> Not AQI</div>
        </div>
        <div className="panel pipeline-panel">
          <div className="panel-heading"><div><div className="section-kicker">DELIVERY PROGRESS</div><h3>Project pipeline</h3></div><span className="readiness-count">{steps.filter((step) => step[2]).length} / 6</span></div>
          <div className="pipeline-list">{steps.map(([number, label, done]) => <div className={`pipeline-step ${done ? "pipeline-done" : ""}`} key={number}><span className="pipeline-number">{number}</span><span className="pipeline-label">{label}</span><span className="pipeline-status">{done ? "Complete" : "Pending"}</span></div>)}</div>
          <div className="pipeline-note"><ShieldCheck size={15} /> Original measurements remain unmodified.</div>
        </div>
      </section>

      <section className="section-heading-row source-heading"><div><div className="section-kicker">PROVENANCE FIRST</div><h2>Data sources</h2></div><span className="source-caption">Status reflects local audit evidence</span></section>
      <section className="source-grid">{sources.map((source) => <SourceCard key={source.id} source={source} />)}</section>
      <section className="review-strip"><strong>Important interpretation notes</strong><ul>{overview.review_notes.slice(0, 4).map((note) => <li key={note}>{note}</li>)}</ul><span>Historical AQI remains separate from PM2.5 concentration.</span></section>
      <div className="bottom-note"><ShieldCheck size={16} /><span>AtmosIQ displays verified measurements and test-set evaluation transparently; it does not invent live readings or health alerts.</span><ArrowUpRight size={15} /></div>
    </>
  );
}

function formatMetric(value: number | null): string {
  return value == null ? "—" : new Intl.NumberFormat("en-IN").format(value);
}

function MetricCard({ icon, label, value, foot, accent }: { icon: ReactNode; label: string; value: string; foot: string; accent: string }) {
  return <div className="metric-card"><div className={`metric-icon metric-${accent}`}>{icon}</div><div className="metric-label">{label}</div><div className="metric-value">{value}</div><div className="metric-foot">{foot}</div></div>;
}

function SourceCard({ source }: { source: SourceRecord }) {
  const statusLabel = source.status === "pending_audit" ? "AUDIT PENDING" : source.status === "candidate" ? "CANDIDATE" : "VERIFIED";
  return <article className="source-card"><div className="source-card-top"><div className={`source-icon ${source.category === "meteorology" ? "source-weather" : ""}`}>{source.category === "meteorology" ? <CloudSun size={19} /> : <Activity size={19} />}</div><span className={`source-status source-${source.status}`}>{statusLabel}</span></div><h3>{source.name}</h3><p>{source.note}</p><a href={source.url} target="_blank" rel="noreferrer">View source <ExternalLink size={13} /></a></article>;
}

export default App;
