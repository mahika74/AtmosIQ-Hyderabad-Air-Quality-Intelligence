from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = PROJECT_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


@pytest.fixture
def synthetic_station_frame() -> pd.DataFrame:
    stations = ["ECIL Kapra", "IITH Kandi", "New Malakpet", "Zoo Park"]
    station_ids = {
        "ECIL Kapra": "site_5596",
        "IITH Kandi": "site_5597",
        "New Malakpet": "site_5595",
        "Zoo Park": "site_298",
    }
    count = 240
    timestamps = pd.date_range("2025-01-01T00:00:00Z", periods=count, freq="15min")
    frames = []
    for i, station in enumerate(stations):
        step = np.arange(count, dtype="float64")
        base = 20.0 + i * 3.0 + 2.0 * np.sin(step / 12.0)
        pm25 = base.copy()
        pm10 = 2.0 * base + 10.0
        pm25[150:153] += 35.0
        pm10[150:153] += 55.0
        frames.append(
            pd.DataFrame(
                {
                    "station_name": station,
                    "station_id": station_ids[station],
                    "timestamp_utc": timestamps,
                    "pm25_ug_m3": pm25,
                    "pm10_ug_m3": pm10,
                    "air_temperature_c": 28.0 + np.sin(step / 24.0),
                    "relative_humidity_pct": 55.0 + np.cos(step / 17.0),
                    "wind_speed_m_s": 1.5 + 0.2 * np.sin(step / 13.0),
                    "wind_direction_deg": np.mod(step * 3.0, 360.0),
                    "rainfall_mm": 0.0,
                    "quality_flags": "",
                    "source_file": f"{station}.csv",
                    "source_row_number": np.arange(2, count + 2),
                }
            )
        )
    return pd.concat(frames, ignore_index=True)


@pytest.fixture
def synthetic_forecast_predictions() -> pd.DataFrame:
    rng = np.random.default_rng(42)
    stations = ["ECIL Kapra", "IITH Kandi", "New Malakpet", "Zoo Park"]
    horizons = ["1h", "3h", "6h", "12h", "24h"]
    rows = []
    for si, station in enumerate(stations):
        for hi, horizon in enumerate(horizons):
            n = 120
            target = pd.date_range("2025-07-01T00:00:00Z", periods=n, freq="h")
            actual = np.maximum(0.0, 25 + si * 4 + 5 * np.sin(np.arange(n) / 9.0) + rng.normal(0, 2, n))
            prediction = actual + rng.normal(0, 2.5 + hi, n)
            for i in range(n):
                rows.append(
                    {
                        "station": station,
                        "horizon": horizon,
                        "origin_timestamp_utc": target[i] - pd.Timedelta(hours=hi + 1),
                        "target_timestamp_utc": target[i],
                        "actual_pm25_ug_m3": actual[i],
                        "persistence_prediction": actual[i] + rng.normal(0, 3, 1)[0],
                        "rolling_1h_prediction": actual[i] + rng.normal(0, 2.5, 1)[0],
                        "seasonal_naive_prediction": actual[i] + rng.normal(0, 5, 1)[0],
                        "hgb_prediction": prediction[i],
                        "prediction_lower_90": prediction[i] - (8 + hi),
                        "prediction_upper_90": prediction[i] + (8 + hi),
                    }
                )
    return pd.DataFrame(rows)
