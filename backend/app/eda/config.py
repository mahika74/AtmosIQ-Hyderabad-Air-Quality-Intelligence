from __future__ import annotations

from pathlib import Path

from app.data_pipeline.config import NUMERIC_COLUMNS, PROJECT_ROOT

PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
POLLUTANT_PARQUET = PROCESSED_DIR / "pollutant_observations" / "pollutant_observations.parquet"
HISTORICAL_PARQUET = PROCESSED_DIR / "historical_aqi" / "hourly_aqi.parquet"
PHASE3_REPORT_DIR = PROJECT_ROOT / "data" / "reports" / "phase3"
PHASE3_MANIFEST = PHASE3_REPORT_DIR / "pipeline_run_manifest.json"
PHASE3_SUMMARY = PHASE3_REPORT_DIR / "pipeline_summary.json"
REPORT_DIR = PROJECT_ROOT / "data" / "reports" / "phase4"

LOCAL_TIMEZONE = "Asia/Kolkata"
EXPECTED_STATIONS = ("ECIL Kapra", "IITH Kandi", "New Malakpet", "Zoo Park")
EXPECTED_POLLUTANT_ROWS = 280_704
EXPECTED_HISTORICAL_AQI_ROWS = 79_545
EXPECTED_ROWS_PER_STATION = 70_176
EXPECTED_SOURCE_FILE_COUNT = 8
EXPECTED_INTERVAL_MINUTES = 15

# Canonical names and units are inherited from the Phase 3 data dictionary.
FEATURES = {
    canonical: {"source_name": source, "unit": unit, "description": description}
    for source, (canonical, unit, description) in NUMERIC_COLUMNS.items()
}

POLLUTANT_FEATURES = (
    "pm25_ug_m3",
    "pm10_ug_m3",
    "no_ug_m3",
    "no2_ug_m3",
    "nox_ppb",
    "nh3_ug_m3",
    "so2_ug_m3",
    "co_mg_m3",
    "ozone_ug_m3",
    "benzene_ug_m3",
    "toluene_ug_m3",
    "xylene_ug_m3",
    "o_xylene_ug_m3",
    "ethylbenzene_ug_m3",
    "mp_xylene_ug_m3",
)

WEATHER_FEATURES = (
    "air_temperature_c",
    "relative_humidity_pct",
    "wind_speed_m_s",
    "wind_direction_deg",
    "rainfall_mm",
    "total_rainfall_mm",
    "solar_radiation_w_m2",
    "barometric_pressure_mmhg",
    "vertical_wind_speed_m_s",
)

TARGET_FEATURES = ("pm25_ug_m3", "pm10_ug_m3")
MIN_CORRELATION_PAIRS = 100
