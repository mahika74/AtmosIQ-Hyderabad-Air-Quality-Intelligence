from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from app.data_pipeline.config import PROJECT_ROOT

REPORT_DIR = PROJECT_ROOT / "data" / "reports" / "phase6"
GEO_REGISTRY_PATH = PROJECT_ROOT / "data" / "config" / "station_geo_registry.json"
PHASE5_REPORT_DIR = PROJECT_ROOT / "data" / "reports" / "phase5"

EXPECTED_STATIONS = ("ECIL Kapra", "IITH Kandi", "New Malakpet", "Zoo Park")
EXPECTED_ROWS = 280_704
EXPECTED_ROWS_PER_STATION = 70_176
SOURCE_INTERVAL = "15min"
LOCAL_TIMEZONE = "Asia/Kolkata"

# Anomaly logic is deliberately a review signal, not a health or regulatory alert.
ANOMALY_WINDOW_SLOTS = 7 * 24 * 4  # trailing seven days at 15-minute frequency
ANOMALY_MIN_HISTORY_SLOTS = 96  # minimum 24 hours of prior observations
ANOMALY_ROBUST_SCORE_THRESHOLD = 3.5
ANOMALY_SCALE_FLOOR_UG_M3 = 1.0
ANOMALY_MIN_DELTA = {"pm25_ug_m3": 5.0, "pm10_ug_m3": 10.0}
ANOMALY_CLUSTER_GAP = "30min"
ANOMALY_SINGLETON_EXTREME_SCORE = 7.0


def load_geo_registry() -> dict[str, Any]:
    if not GEO_REGISTRY_PATH.is_file():
        raise FileNotFoundError(f"Station geospatial registry not found: {GEO_REGISTRY_PATH}")
    payload = json.loads(GEO_REGISTRY_PATH.read_text(encoding="utf-8"))
    rows = payload.get("stations", [])
    names = tuple(sorted(str(row.get("station", "")) for row in rows))
    if names != tuple(sorted(EXPECTED_STATIONS)):
        raise ValueError(f"Geospatial registry must contain exactly {EXPECTED_STATIONS}; found {names}.")
    for row in rows:
        lat = float(row["latitude"])
        lon = float(row["longitude"])
        if not (17.0 <= lat <= 18.0 and 78.0 <= lon <= 79.0):
            raise ValueError(f"Station coordinate outside the configured Hyderabad bounding box: {row['station']}")
        if not row.get("coordinate_source_url") or not row.get("coordinate_status"):
            raise ValueError(f"Station {row['station']} is missing coordinate provenance/status.")
    return payload
