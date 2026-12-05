from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services import phase7_data


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(phase7_data, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(phase7_data, "REPORTS", tmp_path / "data" / "reports")
    monkeypatch.setattr(phase7_data, "PROCESSED", tmp_path / "data" / "processed")
    monkeypatch.setattr(phase7_data, "STATION_GEO_REGISTRY", tmp_path / "data" / "config" / "station_geo_registry.json")
    return TestClient(app)


def test_health_reports_phase7_version(client):
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "atmosiq-api", "version": "0.7.0"}


def test_root_exposes_api_docs_and_phase(client):
    payload = client.get("/").json()
    assert payload["name"] == "AtmosIQ API"
    assert payload["phase"] == "7"
    assert payload["docs"] == "/docs"


def test_meta_marks_phase7_and_safe_default_readiness(client):
    payload = client.get("/api/v1/meta").json()
    assert payload["current_phase"] == "Phase 7 — Backend and Frontend Integration"
    assert payload["data_readiness"] == "awaiting_audit"
    assert payload["primary_forecast_target"] == "PM2.5"


def test_overview_does_not_invent_unavailable_outputs(client):
    payload = client.get("/api/v1/overview").json()
    assert payload["pollutant_observations"] is None
    assert payload["anomaly_observation_count"] is None
    assert payload["phase_status"]["phase6"] is False
    assert payload["data_readiness"] == "awaiting_audit"


def test_sources_reflect_phase3_source_verification(client, tmp_path):
    report = tmp_path / "data" / "reports" / "phase3"
    report.mkdir(parents=True)
    summary = {"source_files_verified": 8}
    (report / "pipeline_summary.json").write_text(json.dumps(summary), encoding="utf-8")
    (report / "pipeline_run_manifest.json").write_text(json.dumps({"summary": summary, "outputs": {}}), encoding="utf-8")
    rows = client.get("/api/v1/sources").json()
    assert rows[0]["status"] == "verified"
    assert rows[1]["status"] == "verified"
    assert rows[2]["status"] == "candidate"


def test_stations_return_unavailable_instead_of_fake_measurements(client):
    payload = client.get("/api/v1/stations").json()
    assert payload["status"] == "awaiting_audit"
    assert payload["stations"] == []


def test_events_return_unavailable_until_phase6_manifest_exists(client):
    payload = client.get("/api/v1/events").json()
    assert payload["status"] == "unavailable"
    assert payload["total"] == 0
    assert payload["items"] == []


def test_trends_return_unavailable_until_phase3_parquet_exists(client):
    payload = client.get("/api/v1/observations/trends").json()
    assert payload["status"] == "unavailable"
    assert payload["series"] == []
    assert payload["unit"] == "µg/m³"


def test_invalid_trend_pollutant_is_rejected(client):
    response = client.get("/api/v1/observations/trends?pollutant=aqi")
    assert response.status_code == 422


def test_event_pagination_is_bounded(client):
    response = client.get("/api/v1/events?limit=999")
    assert response.status_code == 422


def test_manifest_paths_reject_traversal():
    with pytest.raises(phase7_data.DataProductIntegrityError):
        phase7_data._safe_relative_path("../../outside.csv")


def test_report_route_rejects_unknown_phase(client):
    response = client.get("/api/v1/reports/2")
    assert response.status_code == 422


def test_methodology_explains_aqi_separation(client):
    payload = client.get("/api/v1/methodology").json()
    assert any("Historical hourly AQI" in rule for rule in payload["separation_rules"])
    assert any("No spatial interpolation" in rule for rule in payload["spatial_limitations"])


def _write_phase6_table(tmp_path, name: str, csv_text: str):
    import hashlib

    report = tmp_path / "data" / "reports" / "phase6"
    run_id = "20261205T131757641067Z"
    run_dir = report / "runs" / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    path = run_dir / name
    path.write_text(csv_text, encoding="utf-8")
    content = path.read_bytes()
    manifest = {
        "run_id": run_id,
        "status": "verified",
        "outputs": [{"path": name, "bytes": len(content), "sha256": hashlib.sha256(content).hexdigest()}],
    }
    report.mkdir(parents=True, exist_ok=True)
    (report / "phase6_manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    return report, run_dir


def test_stations_api_reads_manifest_verified_station_table(client, tmp_path):
    _write_phase6_table(
        tmp_path,
        "station_hyperlocal_summary.csv",
        "station,station_id,pollutant,source_rows,valid_count,coverage_pct,median_ug_m3,p75_ug_m3,p95_ug_m3\n"
        "ECIL Kapra,5596,PM2.5,70176,58000,82.6,29.5,37.0,43.8\n"
        "ECIL Kapra,5596,PM10,70176,58100,82.7,74.7,88.0,98.4\n",
    )
    registry = tmp_path / "data" / "config" / "station_geo_registry.json"
    registry.parent.mkdir(parents=True, exist_ok=True)
    registry.write_text(json.dumps({"stations": [{"station": "ECIL Kapra", "latitude": 17.47, "longitude": 78.56, "coordinate_status": "external_reference_candidate_unverified", "coordinate_source_url": "https://example.test/source"}]}), encoding="utf-8")
    payload = client.get("/api/v1/stations").json()
    assert payload["status"] == "available"
    assert payload["stations"][0]["station"] == "ECIL Kapra"
    assert payload["stations"][0]["pollutants"]["PM25"]["median_ug_m3"] == 29.5
    assert "not been verified" in payload["coordinate_warning"]


def test_events_api_reads_only_manifest_verified_csv(client, tmp_path):
    _write_phase6_table(
        tmp_path,
        "pollution_event_candidates.csv",
        "event_id,station_name,pollutant,start_utc,end_utc,peak_value_ug_m3\n"
        "ev-1,ECIL Kapra,PM2.5,2025-01-01T00:00:00Z,2025-01-01T00:30:00Z,51.0\n",
    )
    payload = client.get("/api/v1/events?station=ECIL%20Kapra&limit=10").json()
    assert payload["status"] == "available"
    assert payload["total"] == 1
    assert payload["items"][0]["event_id"] == "ev-1"
    assert "not confirmed" in payload["disclaimer"]


def test_phase6_api_fails_closed_when_manifest_hash_does_not_match(client, tmp_path):
    _report, run_dir = _write_phase6_table(
        tmp_path,
        "pollution_event_candidates.csv",
        "event_id,station_name,pollutant\nev-1,ECIL Kapra,PM2.5\n",
    )
    (run_dir / "pollution_event_candidates.csv").write_text("event_id,station_name,pollutant\nev-2,ECIL Kapra,PM2.5\n", encoding="utf-8")
    response = client.get("/api/v1/events")
    assert response.status_code == 500
    assert "verification failed" in response.json()["detail"].lower()


def test_trends_endpoint_aggregates_observed_parquet_values(client, monkeypatch):
    import pandas as pd

    frame = pd.DataFrame({
        "station_name": ["ECIL Kapra", "ECIL Kapra", "IITH Kandi"],
        "timestamp_utc": pd.to_datetime(["2025-01-01T00:00:00Z", "2025-01-01T00:15:00Z", "2025-01-01T00:00:00Z"], utc=True),
        "pm25_ug_m3": [20.0, 30.0, 40.0],
        "pm10_ug_m3": [50.0, 60.0, 70.0],
    })
    monkeypatch.setattr(phase7_data, "_read_parquet", lambda _dataset: frame.copy())
    payload = client.get("/api/v1/observations/trends?pollutant=pm25&grain=day").json()
    assert payload["status"] == "available"
    assert payload["unit"] == "µg/m³"
    assert len(payload["series"]) == 2
    ecil = next(row for row in payload["series"] if row["station"] == "ECIL Kapra")
    assert ecil["mean_ug_m3"] == 25.0
