from __future__ import annotations

import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import numpy as np
import pandas as pd
import pytest


@pytest.fixture
def synthetic_pollutant_frame() -> pd.DataFrame:
    count = 3_000
    timestamps = pd.date_range("2024-01-01T00:00:00Z", periods=count, freq="15min")
    step = np.arange(count, dtype="float64")
    diurnal = 12.0 * np.sin(2.0 * np.pi * step / 96.0)
    slow = 7.0 * np.sin(2.0 * np.pi * step / (96.0 * 18.0))
    noise = np.random.default_rng(17).normal(0.0, 2.5, count)
    pm25 = np.maximum(0.0, 34.0 + diurnal + slow + noise)
    pm25[::17] = np.nan
    frame = pd.DataFrame({
        "station_name": "Test Station",
        "station_id": "test_001",
        "timestamp_utc": timestamps,
        "pm25_ug_m3": pm25,
        "pm10_ug_m3": 75.0 + 1.9 * pm25 + noise,
        "no_ug_m3": 10.0 + 2.0 * np.sin(step / 30.0),
        "no2_ug_m3": 18.0 + 2.5 * np.cos(step / 45.0),
        "nox_ppb": 21.0 + np.sin(step / 13.0),
        "nh3_ug_m3": 9.0 + np.cos(step / 21.0),
        "so2_ug_m3": 4.0 + np.sin(step / 37.0),
        "co_mg_m3": 0.4 + 0.05 * np.sin(step / 18.0),
        "ozone_ug_m3": 22.0 + 3.0 * np.cos(step / 48.0),
        "air_temperature_c": 27.0 + 3.0 * np.sin(2.0 * np.pi * step / 96.0),
        "relative_humidity_pct": 58.0 + 8.0 * np.cos(2.0 * np.pi * step / 96.0),
        "wind_speed_m_s": 2.0 + 0.4 * np.sin(step / 33.0),
        "wind_direction_deg": np.mod(step * 3.0, 360.0),
        "rainfall_mm": np.where((step.astype(int) % 401) < 3, 0.2, 0.0),
        "solar_radiation_w_m2": np.maximum(0.0, 400.0 * np.sin(2.0 * np.pi * (step % 96.0) / 96.0)),
        "barometric_pressure_mmhg": 750.0 + 2.0 * np.sin(step / 170.0),
        "vertical_wind_speed_m_s": 0.2 + 0.05 * np.cos(step / 31.0),
    })
    return frame
