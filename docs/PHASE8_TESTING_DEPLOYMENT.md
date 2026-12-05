# AtmosIQ — Phase 8: Testing and Deployment

**Status:** Phase 8 implementation and local regression checks prepared; final Windows acceptance and any public hosting release remain pending.

## Scope

Phase 8 validates the read-only Phase 3–6 data/API integration, adds a production serving mode for the existing React dashboard, and provides Windows and Docker deployment paths. It does not add live sensor ingestion, authentication, alert delivery or live forecast inference.

## Verification performed in the build workspace

Python regression suites were executed individually:

| Suite | Passed | Skipped | Notes |
|---|---:|---:|---|
| Phase 2 | 24 | 0 | Audit and API tests |
| Phase 3 | 13 | 2 | Two PyArrow-dependent tests skipped in the current Linux environment |
| Phase 4 | 12 | 1 | Real-source EDA tests and unit/packaging tests; one PyArrow-dependent test skipped |
| Phase 5 | 10 | 0 | Forecasting features and pipeline |
| Phase 6 | 15 | 0 | Anomaly, spatial and forecast evaluation |
| Phase 7 | 17 | 0 | API contract, data readiness and integrity checks |
| Phase 8 | 8 | 0 | Static serving, security headers, SPA fallback, path safety and read-only API |
| **Total** | **99** | **3** | Suites were run separately |

A combined one-process pytest invocation exceeded the build environment's execution window; it is not represented as a pass. The suites above passed when run separately. The Phase 4 complete suite, including the EDA report-generation and temporal coverage cases, passed against all eight original CSV files.

The browser acceptance review on the user's Windows machine showed all eight Phase 7 modules populated. The user-side API health endpoint returned `status=ok`, and the overview endpoint reported four stations, 280,704 pollutant observations, 15,260 anomaly observations, 1,642 grouped event candidates, and all Phase 3–6 readiness flags true.

## Production behavior added

- FastAPI serves `frontend/dist` from the same origin as `/api/v1` when `ATMOSIQ_ENV=production`.
- Vite's development proxy remains unchanged for Phase 7 development mode.
- Production mode disables interactive API docs and OpenAPI discovery endpoints.
- Unknown API routes return 404 rather than falling back to the React page.
- Frontend paths are constrained to the built distribution directory.
- Standard security headers are added to HTTP responses.
- API methods remain GET-only; write attempts return 405.
- Docker deployment runs as a non-root user, mounts project data read-only, drops Linux capabilities and uses a read-only root filesystem.

## Verification limitations

- The current build workspace did not have PyArrow installed; the three dependency-gated tests were skipped here. The Windows environment had installed PyArrow 24.0.0 during Phase 7 setup.
- The npm install command timed out in this isolated build workspace, so a fresh Vite build could not be repeated here. The React source is unchanged from the Phase 7 implementation that the user's Windows launcher built and served successfully.
- Docker is not installed in the build workspace. Dockerfile and Compose configuration are included but cannot be claimed as container-build verified.
- The real-data acceptance script must be run on the user's project copy because the generated Phase 3 Parquet files and Phase 3–6 manifests remain on the user's Windows machine and were not uploaded into this build workspace.
- No public cloud deployment has been performed; no hosting provider, domain or credentials were supplied.

## Release acceptance

Run `VERIFY_PHASE8.bat` from the project root. It runs the regression suites, builds the frontend and executes `backend/scripts/phase8_acceptance.py` against the local Phase 3–6 artefacts. The data acceptance script fails closed if required phase manifests, dataset counts, station summaries, monthly trends, event totals, retrospective forecast combinations or report endpoints are unavailable.

After verification succeeds, run `RUN_PHASE8.bat`. It serves the production React build and API together at `http://127.0.0.1:8000`.

For Docker, use `docker compose up --build -d` as described in `DEPLOYMENT.md`. Docker deployment requires the generated `data/processed` and `data/reports/phase3` through `data/reports/phase6` directories to exist beside `compose.yaml`.

## Outstanding operational risks

- Forecasts remain retrospective test-set evaluation outputs; no candidate model is approved for production prediction.
- Station coordinates remain external reference candidates pending confirmation against the TSPCB station register.
- Historical AQI timezone remains unresolved and historical AQI is not PM2.5.
- A public deployment needs HTTPS/TLS, firewalling, an access policy and an operational monitoring plan. Authentication and rate limiting are not implemented in this prototype.
