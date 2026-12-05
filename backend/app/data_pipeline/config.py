from __future__ import annotations
import json
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[3]
RAW_DIR = PROJECT_ROOT / "data" / "raw" / "opencity"
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
REPORT_DIR = PROJECT_ROOT / "data" / "reports" / "phase3"
CONFIG_DIR = PROJECT_ROOT / "data" / "config"

NUMERIC_COLUMNS = {
    "PM2.5 (µg/m³)": ("pm25_ug_m3", "µg/m³", "Fine particulate matter (PM2.5)"),
    "PM10 (µg/m³)": ("pm10_ug_m3", "µg/m³", "Particulate matter (PM10)"),
    "NO (µg/m³)": ("no_ug_m3", "µg/m³", "Nitric oxide"),
    "NO2 (µg/m³)": ("no2_ug_m3", "µg/m³", "Nitrogen dioxide"),
    "NOx (ppb)": ("nox_ppb", "ppb", "Nitrogen oxides as reported by source"),
    "NH3 (µg/m³)": ("nh3_ug_m3", "µg/m³", "Ammonia"),
    "SO2 (µg/m³)": ("so2_ug_m3", "µg/m³", "Sulphur dioxide"),
    "CO (mg/m³)": ("co_mg_m3", "mg/m³", "Carbon monoxide"),
    "Ozone (µg/m³)": ("ozone_ug_m3", "µg/m³", "Ozone"),
    "Benzene (µg/m³)": ("benzene_ug_m3", "µg/m³", "Benzene"),
    "Toluene (µg/m³)": ("toluene_ug_m3", "µg/m³", "Toluene"),
    "Xylene (µg/m³)": ("xylene_ug_m3", "µg/m³", "Xylene"),
    "O Xylene (µg/m³)": ("o_xylene_ug_m3", "µg/m³", "o-Xylene"),
    "Eth-Benzene (µg/m³)": ("ethylbenzene_ug_m3", "µg/m³", "Ethylbenzene"),
    "MP-Xylene (µg/m³)": ("mp_xylene_ug_m3", "µg/m³", "m,p-Xylene"),
    "AT (°C)": ("air_temperature_c", "°C", "Ambient temperature"),
    "RH (%)": ("relative_humidity_pct", "%", "Relative humidity"),
    "WS (m/s)": ("wind_speed_m_s", "m/s", "Wind speed"),
    "WD (deg)": ("wind_direction_deg", "degrees", "Wind direction"),
    "RF (mm)": ("rainfall_mm", "mm", "Rainfall"),
    "TOT-RF (mm)": ("total_rainfall_mm", "mm", "Total rainfall as reported"),
    "SR (W/mt2)": ("solar_radiation_w_m2", "W/m²", "Solar radiation"),
    "BP (mmHg)": ("barometric_pressure_mmhg", "mmHg", "Barometric pressure"),
    "VWS (m/s)": ("vertical_wind_speed_m_s", "m/s", "Vertical wind speed"),
}

REQUIRED_NEW_COLUMNS = ["Station ID", "State", "City", "Station Name", "Timestamp", "PM2.5 (µg/m³)", "PM10 (µg/m³)"]

def load_registry() -> list[dict[str, Any]]:
    path = CONFIG_DIR / "station_registry.json"
    if not path.exists():
        raise FileNotFoundError(f"Station registry not found: {path}")
    return json.loads(path.read_text(encoding="utf-8"))
