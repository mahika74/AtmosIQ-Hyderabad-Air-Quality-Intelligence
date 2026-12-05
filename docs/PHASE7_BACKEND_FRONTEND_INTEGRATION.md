# AtmosIQ — Phase 7: Backend and Frontend Integration

**Status:** Implementation complete; local Windows launch and browser verification remain user-side acceptance checks.

## Objective

Connect the existing React dashboard to the verified outputs from Phases 3–6 through a read-only FastAPI API. Phase 7 does not retrain models, mutate source datasets, generate live forecasts, or promote a candidate model.

## Backend API

All endpoints are served under `/api/v1`:

| Endpoint | Purpose |
|---|---|
| `GET /health` | API health and version |
| `GET /meta` | Project metadata and data readiness |
| `GET /sources` | Source catalogue with audit status |
| `GET /overview` | Phase summaries, counts and review notes |
| `GET /stations` | Station-level PM2.5/PM10 summary and coordinate caveats |
| `GET /observations/trends` | Curated Parquet observations aggregated by local day or month |
| `GET /analytics` | Phase 4 monthly/hourly profiles, historical AQI and quality diagnostics |
| `GET /hyperlocal` | Concurrent station comparisons, pairwise associations and reference distances |
| `GET /events` | Paginated Phase 6 grouped event candidates |
| `GET /anomalies` | Paginated Phase 6 anomaly observations |
| `GET /forecasts` | Phase 5/6 retrospective forecast evaluation |
| `GET /models` | Candidate-model and interval-calibration governance details |
| `GET /methodology` | Source, data-handling, modelling and spatial safeguards |
| `GET /reports/{phase}` | Read-only Phase 3–6 report text (phase 3, 4, 5 or 6) |

### Integrity and safety

- Phase 3 Parquet reads are checked against `pipeline_run_manifest.json` before use.
- Phase 5 and Phase 6 CSV reads resolve through the latest verified versioned run manifest and validate the listed byte size and SHA-256.
- Phase 4 CSV reads validate the hash metadata in `phase4_manifest.json`.
- Manifest paths are restricted to safe relative paths; parent traversal is rejected.
- API routes are GET-only. No source data, model or report is modified by a dashboard request.
- If a required product is missing, the API returns an explicit unavailable/partial state rather than fabricated values.

## Frontend modules

The existing dashboard navigation now loads the API-backed modules:

1. Overview — project readiness, source counts, anomaly/event counts and monthly observed PM2.5 trend.
2. Station Explorer — station coverage, median and P95 values for PM2.5/PM10.
3. Pollution Analytics — Phase 4 monthly PM2.5, annual AQI summaries kept separate, and data coverage review.
4. Hyperlocal Intelligence — same-time comparison, station association and approximate distance tables.
5. Event Intelligence — grouped event candidates with explicit review-only warning.
6. Forecast Centre — retrospective test performance by station/horizon and month.
7. Model Intelligence — candidate model count, baseline skill and interval calibration review.
8. Data & Methodology — source manifest, phase summaries, safeguards and report links.

The map coordinates remain labelled unverified; no neighbourhood pollution surface is presented. Forecast views explicitly state that the underlying values are retrospective test forecasts and are not live forecasts.

## Run Phase 7 on Windows

From the extracted project root in PowerShell or File Explorer, run:

```powershell
.\RUN_PHASE7.bat
```

The launcher:

1. Reuses the existing `.venv` from Phase 6 or creates it if absent.
2. Checks the backend dependencies and installs only if required.
3. Verifies Phase 6 outputs using their published manifest.
4. Runs the Phase 7 API regression tests.
5. Runs `npm install` only when the frontend Vite installation is absent.
6. Opens separate backend and frontend terminal windows and opens the dashboard.

Open directly if needed:

- Dashboard: `http://127.0.0.1:5173`
- API documentation: `http://127.0.0.1:8000/docs`
- Health endpoint: `http://127.0.0.1:8000/api/v1/health`

Keep both terminal windows open while testing. Stop each server with `Ctrl+C`.

To rerun integration checks without launching the app:

```powershell
.\VERIFY_PHASE7.bat
```

## Phase 7 validation completed in the build workspace

- Phase 2 suite: 24 passed.
- Phase 3 suite: 13 passed, 2 skipped (PyArrow-dependent checks skipped in this build workspace because PyArrow was not installed here).
- Phase 4 suite: 12 passed, 1 skipped (PyArrow-dependent check skipped in this build workspace).
- Phase 5 suite: 10 passed.
- Phase 6 suite: 15 passed.
- Phase 7 API suite: 17 passed.
- Total: **91 passed, 3 skipped** when the six suites were run individually.

The Python API modules compile and the API smoke checks return HTTP 200 for the available endpoint routes in the build workspace. The frontend production build could not be run here because the package's `node_modules` dependencies are not present in this workspace. `RUN_PHASE7.bat` installs the frontend dependencies on the Windows machine if Vite is not already installed. Native Windows batch execution and browser visual acceptance are still pending.

## Known limitations carried into Phase 8

- External station coordinate candidates still need confirmation against the TSPCB station register.
- Historical AQI source timezone remains unresolved and AQI is not joined to PM2.5.
- Candidate forecast intervals need additional calibration; no production model is promoted.
- The forecast interface is evaluation-only; a leakage-safe live inference workflow is not included.
- Live sensor ingestion, external weather enrichment, authentication, user accounts, alert delivery and deployment hardening are not part of this Phase 7 integration.
