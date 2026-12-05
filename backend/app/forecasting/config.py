from __future__ import annotations

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[3]
REPORT_DIR = PROJECT_ROOT / "data" / "reports" / "phase5"

TARGET_COLUMN = "pm25_ug_m3"
TARGET_UNIT = "µg/m³"
SOURCE_INTERVAL_MINUTES = 15
LOCAL_TIMEZONE = "Asia/Kolkata"

# Requested horizons are expressed in real time and mapped to the source's 15-minute grid.
HORIZONS: dict[str, int] = {
    "1h": 4,
    "3h": 12,
    "6h": 24,
    "12h": 48,
    "24h": 96,
}

# Current-observation features are known at forecast origin. No future weather values are used.
ORIGIN_EXOGENOUS_FEATURES: tuple[str, ...] = (
    "pm10_ug_m3",
    "no_ug_m3",
    "no2_ug_m3",
    "nox_ppb",
    "nh3_ug_m3",
    "so2_ug_m3",
    "co_mg_m3",
    "ozone_ug_m3",
    "air_temperature_c",
    "relative_humidity_pct",
    "wind_speed_m_s",
    "rainfall_mm",
    "solar_radiation_w_m2",
    "barometric_pressure_mmhg",
    "vertical_wind_speed_m_s",
)

PM25_LAGS: tuple[int, ...] = (0, 1, 4, 8, 12, 24, 48, 96)
ROLLING_WINDOWS: tuple[int, ...] = (4, 12, 24, 96)

EXPECTED_STATIONS: tuple[str, ...] = (
    "ECIL Kapra",
    "IITH Kandi",
    "New Malakpet",
    "Zoo Park",
)
EXPECTED_ROWS_PER_STATION = 70_176
EXPECTED_POLLUTANT_ROWS = 280_704
EXPECTED_VALID_PM25 = 229_790

TRAIN_FRACTION = 0.70
VALIDATION_FRACTION = 0.15
CONFORMAL_COVERAGE = 0.90
MIN_TRAIN_ROWS = 1_000
MIN_VALIDATION_ROWS = 200
MIN_TEST_ROWS = 200

MODEL_PARAMS = {
    "loss": "squared_error",
    "learning_rate": 0.06,
    "max_iter": 120,
    "max_leaf_nodes": 15,
    "min_samples_leaf": 40,
    "l2_regularization": 1.0,
    "max_bins": 128,
    "early_stopping": False,
    "random_state": 42,
}
