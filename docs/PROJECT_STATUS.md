# AtmosIQ Project Status

**Current phase:** Phase 8 — Testing and Deployment

## Completed phases

- Phase 1: React/FastAPI project foundation.
- Phase 2: Eight Hyderabad source resources downloaded, verified and audited locally; historical hourly AQI and modern 15-minute pollutant structures documented separately.
- Phase 3: Historical AQI and modern pollutant datasets curated into integrity-checked Parquet products.
- Phase 4: EDA completed with station-level, temporal, weather-association and data-quality outputs. Review flags remain documented.
- Phase 5: Twenty station/horizon PM2.5 candidate models evaluated against persistence and other baselines using chronological splits. No model promoted to production; interval calibration issues remain.
- Phase 6: Statistical anomaly review, grouped event candidates, same-time station comparisons and retrospective forecast evaluation completed with review flags.

## Phase 7 scope

- Read-only FastAPI endpoints expose manifest-verified Phase 3–6 outputs.
- React dashboard modules consume the API for overview, station summaries, trends, analytics, hyperlocal comparisons, event candidates, forecast evaluation, model governance and methodology.
- Dashboard labels historical AQI separately from PM2.5, anomalies as review signals, forecast outputs as retrospective test evaluations, and station coordinates as unverified candidates.
- API does not mutate source data, retrain models, provide live predictions or issue health alerts.

## Phase 7 acceptance

- All eight dashboard pages were visually checked in the user's Windows browser.
- The API health endpoint returned `status=ok` and the overview showed all Phase 3–6 readiness flags as true.
- Formal release acceptance, regression verification and production deployment are covered by Phase 8.

## Phase 8 scope

- Regression tests across Phases 2–8.
- Real-data API acceptance against the local Phase 3–6 manifests and datasets.
- Same-origin production serving of the React build and read-only API.
- Security headers, read-only API checks, Windows production launcher and Docker Compose configuration.
- Deployment documentation and explicit production limitations.

## Remaining acceptance

- Run `VERIFY_PHASE8.bat` and `RUN_PHASE8.bat` on the user's Windows project copy.
- If using Docker, build and start with `docker compose up --build -d` on a machine with Docker Desktop/Engine.
- Public hosting, domain and TLS setup remain provider-specific and have not been performed.

## Outstanding scientific/data limitations

- Historical AQI source timezone remains unresolved.
- External station coordinate candidates require confirmation against the TSPCB station register.
- Some station/horizon forecast intervals are materially undercovered; no candidate is approved for production.
- Live sensor ingestion, external weather enrichment and real-time inference are not included in the current prototype.
