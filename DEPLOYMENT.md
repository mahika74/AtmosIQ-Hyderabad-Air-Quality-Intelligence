# AtmosIQ deployment guide

## Deployment architecture

Render builds the repository's root `Dockerfile`. The multi-stage Docker build:

1. Installs frontend dependencies and builds the React/Vite dashboard.
2. Installs the pinned Python runtime dependencies.
3. Copies the FastAPI application, station configuration, source manifest, curated Phase 3 Parquet files, and verified Phase 3–6 reports into the image.
4. Serves the dashboard and read-only API from the same process and origin.

The eight raw source CSVs remain version-controlled in GitHub for reproducibility, but are excluded from the Docker build context because the deployed read-only API does not read them at runtime.

## Required repository contents

Before deploying, confirm the Git repository contains:

- `data/raw/opencity/` with the eight original CSV files.
- `data/source_manifest.csv`.
- `data/processed/pollutant_observations/pollutant_observations.parquet`.
- `data/processed/historical_aqi/hourly_aqi.parquet`.
- `data/reports/phase3/pipeline_run_manifest.json`.
- `data/reports/phase4/phase4_manifest.json`.
- `data/reports/phase5/phase5_manifest.json`.
- `data/reports/phase6/phase6_manifest.json`.
- The run-specific files listed by the Phase 3, 5 and 6 manifests, plus Phase 4 CSVs/charts.

The Dockerfile copies `data/processed/` and `data/reports/` into the runtime image. `.dockerignore` must not exclude those paths.

## Render Blueprint deployment

The root `render.yaml` describes one Docker Web Service:

- Service: `atmosiq-hyderabad`
- Region: Singapore
- Initial plan: Free (demo/acceptance only)
- Health check: `/api/v1/health`
- Automatic deployments: after linked Git checks pass

Steps:

1. Push the complete project to a GitHub repository.
2. In Render, connect the GitHub account and grant access to the AtmosIQ repository.
3. Choose **New → Blueprint** and select the repository containing `render.yaml`.
4. Review the planned service and apply the Blueprint.
5. Wait for the Docker build and health check to complete.
6. Open the generated `https://<service-name>.onrender.com` URL.
7. Verify `/api/v1/health`, `/api/v1/overview`, and each of the eight dashboard modules.

## Free-plan limitations

Render Free web services have 512 MB RAM and 0.1 CPU, sleep after 15 minutes without inbound traffic, and wake in about a minute. Their filesystem is ephemeral. AtmosIQ's production datasets are baked into the Docker image, so the service does not depend on runtime filesystem writes; however, a paid plan may be needed if memory, CPU, cold-start, availability or usage limits affect acceptance. Do not assume Free is suitable for a dependable production service.

## Security and product limitations

This is a read-only research dashboard, not a regulated air-quality alert service. It currently has no user authentication, rate limiting, live sensor ingestion, real-time alert delivery or live forecast inference. The service will be publicly reachable after a public Render deployment. Do not add secrets to the repository; configure any future secrets in Render environment settings.

Before public GitHub release, reconfirm resource-specific redistribution terms for the bundled OpenCity/TSPCB/CPCB source CSVs. Private GitHub repositories can still be connected to Render after authorizing the GitHub integration.
