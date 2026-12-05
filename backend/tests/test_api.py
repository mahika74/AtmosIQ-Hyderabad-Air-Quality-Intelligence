from fastapi.testclient import TestClient

from app.main import app
from app.api import routes

client = TestClient(app)


def test_health_endpoint() -> None:
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_metadata_does_not_invent_station_counts(monkeypatch) -> None:
    # This Phase 2 contract test deliberately simulates the pre-ingestion state.
    # The integrated Phase 7+ application has a real station registry and generated
    # data products, so the production data service must be isolated for this test.
    monkeypatch.setattr(
        routes.data,
        "get_overview",
        lambda: {
            "current_phase": "Phase 2 — Data Audit",
            "data_readiness": "awaiting_audit",
            "station_count": None,
            "latest_observation_at": None,
            "message": "No curated data products have been generated.",
        },
    )
    response = client.get("/api/v1/meta")
    payload = response.json()
    assert response.status_code == 200
    assert payload["city"] == "Hyderabad"
    assert payload["station_count"] is None
    assert payload["latest_observation_at"] is None
    assert payload["data_readiness"] == "awaiting_audit"


def test_station_endpoint_is_empty_until_ingestion(monkeypatch) -> None:
    # Keep this legacy pre-ingestion API contract deterministic even when the
    # full AtmosIQ project data is present in the repository.
    monkeypatch.setattr(
        routes.data,
        "get_stations",
        lambda: {
            "stations": [],
            "status": "awaiting_audit",
            "message": "Station summaries are not available until ingestion.",
        },
    )
    payload = client.get("/api/v1/stations").json()
    assert payload["stations"] == []
    assert payload["status"] == "awaiting_audit"
