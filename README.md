# AtmosIQ — Hyderabad Air-Quality Intelligence

**Understand the air. Predict with evidence.**

AtmosIQ is a hyperlocal air-quality analytics and forecasting research dashboard for Hyderabad. It analyses source data from four monitoring stations: ECIL Kapra, IITH Kandi, New Malakpet and Zoo Park.

## Project scope

The project is organised into eight phases:

1. Project foundation
2. Hyderabad source-data audit
3. Data engineering and curated Parquet products
4. Exploratory data analysis
5. PM2.5 forecasting experiments
6. Original intelligence: anomaly review, event candidates, station comparison and forecast evaluation
7. FastAPI + React dashboard integration
8. Regression testing and production deployment configuration

The dashboard contains eight modules: Overview, Station Explorer, Pollution Analytics, Hyperlocal Intelligence, Event Intelligence, Forecast Centre, Model Intelligence, and Data & Methodology.

## Analyst brief and decision-support story

See [AtmosIQ — Hyderabad Air-Quality Data Story](docs/ATMOSIQ_DATA_STORY.md) for a stakeholder-facing summary of station coverage, pollutant patterns, anomaly-review candidates, station/horizon forecast performance, dashboard modules, decision-support use cases, and scientific limitations. The brief links the underlying Phase 3–6 reports and charts so that each conclusion can be traced to its source artefact.

## Deep-learning forecasting extension

The optional PyTorch LSTM research experiment extends Phase 5 with a station-specific multi-horizon neural model while preserving the existing HistGradientBoosting baselines and reports. See [AtmosIQ PyTorch LSTM Forecasting](docs/ATMOSIQ_PYTORCH_LSTM.md) for architecture, leakage safeguards, installation, execution instructions and the recorded evaluation. In the December 7, 2026 run, LSTM achieved positive paired skill against HGB in 5/20 station/horizon evaluations and positive skill against persistence in 9/20. Its sample-count-weighted MAE was 10.835 µg/m³ versus 7.729 µg/m³ for HGB (40.2% higher), so HGB remains the primary candidate. The LSTM is not enabled for live inference or production promotion.

## Data and reproducibility

The repository is designed to retain:

- Eight immutable original CSV source files under `data/raw/opencity/`.
- Their provenance, expected byte sizes and SHA-256/MD5 hashes in `data/source_manifest.csv`.
- Phase 3 curated Parquet datasets under `data/processed/`.
- Phase 3–6 manifests, reports, forecast evaluations, anomaly/event tables and charts under `data/reports/`.

The API verifies manifests and hashes before it serves generated data products. Do not edit or re-save the immutable raw CSV files. Rebuild derived data through the phase runners when required.

## Run locally (Windows)

Use Python 3.13 and Node.js 22+.

```powershell
# Complete the data pipeline through Phase 6 when outputs need to be rebuilt
.\RUN_PHASE6.bat

# Run full regression and production acceptance checks
.\VERIFY_PHASE8.bat

# Build and start the same-origin local production application
.\RUN_PHASE8.bat
```

Local production dashboard: `http://127.0.0.1:8000`

Health endpoint: `http://127.0.0.1:8000/api/v1/health`

## Deploy to Render

The repository includes a Render Blueprint (`render.yaml`) and a multi-stage Dockerfile. The image builds the React frontend and serves it from the FastAPI application. It also includes the verified Phase 3–6 processed datasets and report artefacts needed by the API; the raw CSVs remain in GitHub for traceability and are excluded from the runtime image.

1. Push this repository to GitHub, including `data/raw`, `data/processed` and `data/reports`.
2. Connect the repository to Render.
3. Create a new Blueprint from the repository and apply `render.yaml`.
4. Confirm the service health check at `/api/v1/health` and inspect every dashboard module after deployment.

## 🎥 Project Demo

Watch the complete walkthrough of AtmosIQ:

[▶️ Watch AtmosIQ Project Demo](https://youtu.be/CbHFWCw5nHM)

The Blueprint selects Render's Free instance for an initial demo. Free instances sleep after 15 minutes without inbound traffic and may take about a minute to wake. Upgrade the service plan for an always-on deployment or if memory/CPU testing requires it. See `DEPLOYMENT.md`.

## Scientific and operational limitations

- Anomaly observations and grouped candidates are statistical investigation signals, not confirmed incidents, regulatory exceedances or health alerts.
- Forecast Centre displays retrospective out-of-sample evaluation, not live predictions. No candidate model is approved for production.
- Some station/horizon prediction intervals under-cover their nominal 90% target and remain under review.
- Station coordinates are external reference candidates and require confirmation against the TSPCB station register. The dashboard does not interpolate a neighbourhood pollution surface.
- Historical hourly AQI is a separate index dataset with unresolved source timezone; it is not PM2.5 concentration.
- The current application is read-only and does not include authentication, live sensor ingestion, real-time alerts or live model inference. Do not treat it as a public health warning service.

## Data attribution and third-party notices

Source metadata and resource links are recorded in `data/opencity_sources.json` and `data/source_manifest.csv`. The source catalogue labels the resources as `Other (Public Domain)`, but resource-specific terms should be reconfirmed before making the repository public or redistributing the CSVs. See `THIRD_PARTY_NOTICES.md` and `LICENSES/` for source-code and dataset distinctions.

## Repository hygiene

Do not commit `.env` files, credentials, API keys, private keys, `.venv`, `node_modules`, build caches or editor settings. `.gitignore` is configured to keep the raw and generated data artefacts while excluding local environments and secrets.
