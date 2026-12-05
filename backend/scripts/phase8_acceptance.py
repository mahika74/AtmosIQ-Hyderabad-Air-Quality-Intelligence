from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = PROJECT_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from fastapi.testclient import TestClient  # noqa: E402
from app.main import app  # noqa: E402


def _expect(condition: bool, message: str, failures: list[str]) -> None:
    marker = "PASS" if condition else "FAIL"
    print(f"[{marker}] {message}")
    if not condition:
        failures.append(message)


def run_acceptance() -> int:
    failures: list[str] = []
    client = TestClient(app)

    print("\nAtmosIQ Phase 8 — local data/API acceptance\n")
    health = client.get("/api/v1/health")
    _expect(health.status_code == 200 and health.json().get("status") == "ok", "API health", failures)

    overview_response = client.get("/api/v1/overview")
    _expect(overview_response.status_code == 200, "Overview endpoint responds", failures)
    overview: dict[str, Any] = overview_response.json() if overview_response.status_code == 200 else {}
    phase_status = overview.get("phase_status", {})
    for phase in ("phase3", "phase4", "phase5", "phase6", "parquet_available"):
        _expect(phase_status.get(phase) is True, f"{phase} products detected", failures)
    _expect(overview.get("station_count") == 4, "Four monitoring stations", failures)
    _expect(overview.get("pollutant_observations") == 280704, "280,704 pollutant observations", failures)
    _expect(overview.get("anomaly_observation_count") == 15260, "15,260 anomaly observations", failures)
    _expect(overview.get("event_candidate_count") == 1642, "1,642 grouped event candidates", failures)

    endpoints = {
        "sources": "/api/v1/sources",
        "stations": "/api/v1/stations",
        "monthly PM2.5 trends": "/api/v1/observations/trends?pollutant=pm25&grain=month&limit=500",
        "pollution analytics": "/api/v1/analytics",
        "hyperlocal comparisons": "/api/v1/hyperlocal",
        "event candidates": "/api/v1/events?limit=5",
        "anomaly observations": "/api/v1/anomalies?limit=5",
        "forecast evaluation": "/api/v1/forecasts",
        "model governance": "/api/v1/models",
        "methodology": "/api/v1/methodology",
        "Phase 3 report": "/api/v1/reports/3",
        "Phase 4 report": "/api/v1/reports/4",
        "Phase 5 report": "/api/v1/reports/5",
        "Phase 6 report": "/api/v1/reports/6",
    }
    payloads: dict[str, Any] = {}
    for label, path in endpoints.items():
        response = client.get(path)
        _expect(response.status_code == 200, f"{label} ({response.status_code})", failures)
        if response.status_code == 200 and "application/json" in response.headers.get("content-type", ""):
            payloads[label] = response.json()

    stations = payloads.get("stations", {})
    _expect(stations.get("status") == "available" and len(stations.get("stations", [])) == 4,
            "Station Explorer returns four station summaries", failures)
    trends = payloads.get("monthly PM2.5 trends", {})
    _expect(trends.get("status") == "available" and len(trends.get("series", [])) > 0,
            "Pollution trend series is populated", failures)
    analytics = payloads.get("pollution analytics", {})
    _expect(analytics.get("status") == "available" and len(analytics.get("monthly", [])) > 0,
            "Phase 4 monthly analytics are populated", failures)
    hyperlocal = payloads.get("hyperlocal comparisons", {})
    _expect(hyperlocal.get("status") == "available" and len(hyperlocal.get("distances", [])) > 0,
            "Hyperlocal comparison and distance tables are populated", failures)
    events = payloads.get("event candidates", {})
    _expect(events.get("status") == "available" and events.get("total") == 1642,
            "Event endpoint reports 1,642 candidates", failures)
    forecasts = payloads.get("forecast evaluation", {})
    _expect(forecasts.get("status") == "available" and len(forecasts.get("by_station_horizon", [])) == 20,
            "20 retrospective forecast combinations are available", failures)
    models = payloads.get("model governance", {})
    _expect(models.get("status") == "available" and models.get("models_promoted_to_production") == 0,
            "Model governance keeps production promotions at zero", failures)

    print("\nAcceptance result:", "PASS" if not failures else f"FAIL ({len(failures)} issue(s))")
    if failures:
        print("\nItems requiring investigation:")
        for failure in failures:
            print(f" - {failure}")
        return 1
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate AtmosIQ Phase 3–7 data products and API endpoints.")
    parser.parse_args()
    return run_acceptance()


if __name__ == "__main__":
    raise SystemExit(main())
