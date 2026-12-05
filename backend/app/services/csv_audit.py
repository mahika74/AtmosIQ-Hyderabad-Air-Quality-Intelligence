"""Read-only CSV profiling used before AtmosIQ ingestion.

This module deliberately does not clean, impute, resample, or standardise data.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pandas as pd

POLLUTANT_ALIASES = {
    "PM2.5": {"pm25", "pm2.5", "pm2_5", "pm2-5"},
    "PM10": {"pm10", "pm_10", "pm-10"},
    "NO2": {"no2", "nitrogendioxide"},
    "NOx": {"nox", "nitrogenoxides"},
    "SO2": {"so2", "sulphurdioxide", "sulfurdioxide"},
    "CO": {"co", "carbonmonoxide"},
    "O3": {"o3", "ozone"},
}

UNIT_PATTERN = re.compile(r"(µg/?m³|ug/?m3|mg/?m3|ppm|ppb)", re.IGNORECASE)


def _normalise_name(value: str) -> str:
    return re.sub(r"[^a-z0-9.]", "", value.casefold())


def audit_csv(csv_path: str | Path) -> dict[str, Any]:
    """Create a schema/quality profile for a CSV without modifying the input file."""
    path = Path(csv_path).expanduser().resolve()
    if not path.exists() or not path.is_file():
        raise FileNotFoundError(f"CSV file not found: {path}")
    if path.suffix.casefold() != ".csv":
        raise ValueError("This first audit utility accepts CSV files only.")

    frame = pd.read_csv(path, low_memory=False, encoding_errors="replace")
    column_profiles: list[dict[str, Any]] = []
    datetime_candidates: list[dict[str, Any]] = []
    station_candidates: list[str] = []
    pollutant_candidates: list[dict[str, str]] = []

    for column in frame.columns:
        series = frame[column]
        non_null = int(series.notna().sum())
        missing = int(series.isna().sum())
        profile: dict[str, Any] = {
            "column": str(column),
            "dtype": str(series.dtype),
            "non_null_count": non_null,
            "missing_count": missing,
            "missing_pct": round((missing / len(frame) * 100), 3) if len(frame) else None,
        }
        if pd.api.types.is_numeric_dtype(series):
            numeric = pd.to_numeric(series, errors="coerce").dropna()
            if not numeric.empty:
                profile["numeric_min"] = float(numeric.min())
                profile["numeric_median"] = float(numeric.median())
                profile["numeric_max"] = float(numeric.max())
        unit_match = UNIT_PATTERN.search(str(column))
        if unit_match:
            profile["unit_hint_from_header"] = unit_match.group(0)
        column_profiles.append(profile)

        lowered = str(column).casefold()
        compact = _normalise_name(str(column))
        if any(token in lowered for token in ("station", "location", "site")):
            station_candidates.append(str(column))

        for pollutant, aliases in POLLUTANT_ALIASES.items():
            normalised_aliases = {_normalise_name(alias) for alias in aliases}
            # Dataset headers commonly append units, e.g. "PM2.5 (ug/m3)".
            # Prefix matching is limited to aliases of at least three characters so
            # short names such as "CO" do not accidentally match unrelated columns.
            if compact in normalised_aliases or any(
                len(alias) >= 3 and compact.startswith(alias) for alias in normalised_aliases
            ):
                pollutant_candidates.append({"column": str(column), "pollutant_candidate": pollutant})
                break

        if any(token in lowered for token in ("date", "time", "timestamp")):
            parsed = pd.to_datetime(series, errors="coerce")
            valid = parsed.dropna()
            datetime_candidates.append(
                {
                    "column": str(column),
                    "parseable_count": int(valid.shape[0]),
                    "unparseable_non_null_count": int(non_null - valid.shape[0]),
                    "min_parsed_value": str(valid.min()) if not valid.empty else None,
                    "max_parsed_value": str(valid.max()) if not valid.empty else None,
                    "timezone_note": "No timezone has been assigned or converted by this audit.",
                }
            )

    return {
        "file": path.name,
        "source_path": str(path),
        "file_size_bytes": path.stat().st_size,
        "row_count": int(frame.shape[0]),
        "column_count": int(frame.shape[1]),
        "duplicate_row_count": int(frame.duplicated().sum()),
        "columns": column_profiles,
        "datetime_candidates": datetime_candidates,
        "station_column_candidates": station_candidates,
        "pollutant_column_candidates": pollutant_candidates,
        "audit_scope": [
            "schema and type profiling",
            "missingness profiling",
            "duplicate-row count",
            "candidate timestamp/station/pollutant column discovery",
            "numeric range profiling",
        ],
        "limitations": [
            "Column-name matches are candidates, not verified semantics.",
            "Units inferred from headers are hints and require source documentation.",
            "No station identity or timezone is inferred.",
            "No cleaning, imputation, resampling, or aggregation is performed.",
            "A successful audit does not establish suitability for forecasting.",
        ],
    }
