"""AtmosIQ Phase 2: catalogue and audit Hyderabad source CSVs supplied locally.

No remote source host is contacted. Raw source files are read-only; this tool
profiles metadata and quality only, without aggregation, imputation or model training.
"""
from __future__ import annotations

import argparse
import codecs
import csv
import gzip
import hashlib
import json
import logging
import re
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
DATA_RAW = ROOT / "data" / "raw" / "opencity"
REPORTS = ROOT / "data" / "reports" / "phase2"
CONFIG_PATH = ROOT / "data" / "opencity_sources.json"
DATASET_PAGE = "https://data.opencity.in/dataset/hyderabad-hourly-air-quality-reports"
PACKAGE_ID = "7a729fcc-f39e-498d-a577-1393a6e873b7"
CHUNK_SIZE = 50_000

QUICK_STATIONS = {
    "ecil kapra": ["ecil kapra", "ecil"],
    "iith kandi": ["iith kandi", "iith"],
    "zoo park": ["zoo park"],
    "new malakpet": ["new malakpet", "malakpet"],
}

POLLUTANT_PATTERNS = {
    "PM2.5": [r"pm\s*2\s*[._-]?\s*5", r"pm25", r"particulate.*2.*5"],
    "PM10": [r"pm\s*10", r"pm10", r"particulate.*10"],
    "NO2": [r"\bno2\b", r"nitrogen dioxide"],
    "NO": [r"(^|_)no($|_)", r"nitric oxide"],
    "NOx": [r"\bnox\b", r"nitrogen oxides"],
    "SO2": [r"\bso2\b", r"sulfur dioxide", r"sulphur dioxide"],
    "CO": [r"\bco\b", r"carbon monoxide"],
    "O3": [r"\bo3\b", r"ozone"],
    "NH3": [r"\bnh3\b", r"ammonia"],
    "Benzene": [r"benzene"],
    "Toluene": [r"toluene"],
    "Xylene": [r"xylene"],
}


def configure_logging() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")


def load_config() -> dict[str, Any]:
    """Load the bundled, source-linked catalogue without making network requests."""
    if CONFIG_PATH.exists():
        return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    return {
        "dataset_page": DATASET_PAGE,
        "package_id": PACKAGE_ID,
        "station_aliases": QUICK_STATIONS,
        "resource_fallback": [],
    }


def curated_resource_fallback(config: dict[str, Any], reason: str | None = None) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Return the audited, bundled OpenCity resource catalogue; never contact the host."""
    resources = config.get("resource_fallback") or []
    package = {
        "id": config.get("package_id", PACKAGE_ID),
        "name": "hyderabad-hourly-air-quality-reports",
        "title": "Hyderabad Hourly Air Quality Reports",
        "url": config.get("dataset_page", DATASET_PAGE),
        "license_title": "Other (Public Domain)",
        "license_id": "Public Domain",
        "author": "CPCB / source credit as shown on OpenCity resource pages",
        "metadata_source": "bundled_source_catalogue",
        "metadata_note": reason or "Bundled source-linked catalogue; live API and file hosts are not contacted automatically.",
    }
    if not resources:
        logging.warning("The bundled OpenCity catalogue contains no resources. See data/opencity_sources.json.")
    else:
        logging.info("Loaded %d source-linked resource records locally; no OpenCity network requests will be made.", len(resources))
    return package, [dict(resource) for resource in resources]


def normalise_text(value: str) -> str:
    value = value.lower().replace("&", " and ")
    value = re.sub(r"[^a-z0-9]+", " ", value)
    return re.sub(r"\s+", " ", value).strip()


def classify_period(resource: dict[str, Any]) -> str:
    text = normalise_text(" ".join(str(resource.get(k, "")) for k in ("name", "description", "url")))
    if re.search(r"2024\s*(?:25|2025)|2024 to 2025", text):
        return "2024-2025_15min_candidate"
    if "2017 2023" in text or ("2017" in text and "2023" in text):
        return "2017-2023_hourly_candidate"
    if "15 minute" in text or "15min" in text:
        return "15min_period_unspecified"
    return "period_unclassified"


def station_match(resource: dict[str, Any]) -> str | None:
    text = normalise_text(" ".join(str(resource.get(k, "")) for k in ("name", "description", "url")))
    aliases_by_station = load_config().get("station_aliases", QUICK_STATIONS)
    for canonical, aliases in aliases_by_station.items():
        for alias in aliases:
            alias_text = normalise_text(str(alias))
            if alias_text and re.search(rf"(?<![a-z0-9]){re.escape(alias_text)}(?![a-z0-9])", text):
                return canonical
    return None


def choose_resources(resources: list[dict[str, Any]], profile: str) -> list[dict[str, Any]]:
    for resource in resources:
        resource["atmosiq_period_candidate"] = classify_period(resource)
        resource["atmosiq_station_match"] = station_match(resource)
    if profile == "full":
        return resources
    if profile == "recent-four":
        return [r for r in resources if r.get("atmosiq_station_match") and r.get("atmosiq_period_candidate") == "2024-2025_15min_candidate"]
    return [r for r in resources if r.get("atmosiq_station_match")]


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def canonical_long_parameter(value: Any) -> str | None:
    """Map long-format pollutant labels, tolerating a separated unit suffix."""
    text = str(value).strip().casefold().replace("µ", "u").replace("μ", "u")
    # Require a delimiter between the pollutant token and any unit suffix. This avoids
    # classifying CO2 as CO, while accepting labels such as "NO2 (ppb)" or "PM10 ug/m3".
    suffix = r"(?:\s|\(|\[|_|-|$)"
    patterns = [
        (rf"^pm\s*2[._-]?\s*5{suffix}", "PM2.5"),
        (rf"^pm\s*10{suffix}", "PM10"),
        (rf"^(?:nitrogen\s*dioxide|no2){suffix}", "NO2"),
        (rf"^(?:nitrogen\s*monoxide|nitric\s*oxide|no){suffix}", "NO"),
        (rf"^(?:nitrogen\s*oxides|nox){suffix}", "NOx"),
        (rf"^(?:sulfur\s*dioxide|sulphur\s*dioxide|so2){suffix}", "SO2"),
        (rf"^(?:carbon\s*monoxide|co){suffix}", "CO"),
        (rf"^(?:ozone|o3){suffix}", "O3"),
        (rf"^(?:ammonia|nh3){suffix}", "NH3"),
        (rf"^benzene{suffix}", "Benzene"),
        (rf"^toluene{suffix}", "Toluene"),
        (rf"^xylene{suffix}", "Xylene"),
    ]
    return next((canonical for pattern, canonical in patterns if re.search(pattern, text)), None)


def normalise_column(column: Any) -> str:
    text = str(column).strip().lower().replace("µ", "u").replace("μ", "u")
    text = re.sub(r"\([^)]*\)", " ", text)
    return re.sub(r"[^a-z0-9]+", "_", text).strip("_")


def identify_hour_columns(columns: list[str]) -> list[str]:
    """Identify explicit hour-of-day headers such as 00:00:00 or 13:00."""
    pattern = re.compile(r"^(?:[01]?\d|2[0-3])_[0-5]\d(?:_[0-5]\d)?$")
    return [column for column in columns if pattern.fullmatch(normalise_column(column))]


def identify_timestamp(columns: list[str]) -> str | None:
    scored: list[tuple[int, str]] = []
    for original in columns:
        key = normalise_column(original)
        score = 0
        if "timestamp" in key:
            score = 115
        elif key.startswith("datetime_from") or key.startswith("period_start"):
            score = 110
        elif "datetime" in key or "date_time" in key:
            score = 100
        elif key in {"date", "time", "from_date", "to_date", "sampling_date"}:
            score = 75
        elif "date" in key and "time" in key:
            score = 80
        elif "date" in key and not any(token in key for token in ("created", "updated", "published", "month", "year")):
            score = 70
        if score:
            scored.append((score, original))
    return sorted(scored, reverse=True)[0][1] if scored else None


def find_column(columns: list[str], patterns: list[str]) -> str | None:
    for original in columns:
        key = normalise_column(original)
        if any(re.search(pattern, key) for pattern in patterns):
            return original
    return None


def pollutant_columns(columns: list[str]) -> dict[str, str]:
    found: dict[str, str] = {}
    for canonical, patterns in POLLUTANT_PATTERNS.items():
        col = find_column(columns, patterns)
        if col:
            found[canonical] = col
    return found


def header_unit(column: str) -> str:
    match = re.search(r"\(([^)]*)\)", str(column))
    if match:
        return match.group(1).strip()
    match = re.search(r"\[([^]]*)\]", str(column))
    return match.group(1).strip() if match else "not specified in column header"


def parse_timestamp(series: pd.Series) -> tuple[pd.Series, str, str]:
    """Parse mixed timestamp strings while distinguishing timezone mode safely.

    Invalid placeholders such as "N/A" do not determine the timezone mode. Offset-aware
    timestamps are normalised to UTC; naive timestamps remain naive and timezone-unknown.
    """
    values = series.astype("string").str.strip()
    aware_mask = values.str.contains(r"(?:Z|[+-]\d{2}:?\d{2})$", case=False, regex=True, na=False)

    # Parse to UTC first only to identify which non-empty strings are valid datetimes.
    valid_probe = pd.to_datetime(values, errors="coerce", utc=True, format="mixed")
    parseable = valid_probe.notna()
    has_aware = bool((aware_mask & parseable).any())
    has_naive = bool((~aware_mask & parseable).any())
    mixed = has_aware and has_naive

    if not parseable.any():
        return valid_probe, "timestamp column contains no parseable values", "empty"
    if mixed:
        return valid_probe, "mixed offset-aware and naive timestamps; comparable ranges and intervals suppressed", "mixed"
    if has_aware:
        return valid_probe, "offset-aware timestamps; normalised to UTC for audit range", "offset_aware"

    parsed_naive = pd.to_datetime(values, errors="coerce", format="mixed")
    return parsed_naive, "naive timestamps; timezone not declared in values (do not assume IST)", "naive"



def _open_source_bytes(path: Path):
    """Open a CSV or CSV.GZ source as a binary stream for safe encoding sniffing."""
    if path.name.casefold().endswith(".csv.gz"):
        return gzip.open(path, "rb")
    return path.open("rb")


def detect_text_encoding(path: Path) -> str:
    """Validate UTF-8 incrementally; fall back to Windows-1252, then Latin-1."""
    for encoding in ("utf-8-sig", "cp1252"):
        decoder = codecs.getincrementaldecoder(encoding)(errors="strict")
        try:
            with _open_source_bytes(path) as handle:
                for block in iter(lambda: handle.read(1024 * 1024), b""):
                    decoder.decode(block, final=False)
                decoder.decode(b"", final=True)
            return encoding
        except UnicodeDecodeError:
            continue
    return "latin-1"  # final lossless byte-to-codepoint fallback; no source bytes are changed


def detect_csv_delimiter(path: Path, encoding: str) -> str:
    """Sniff common CSV separators from a bounded sample, defaulting to comma."""
    with _open_source_bytes(path) as handle:
        raw_sample = handle.read(64 * 1024)
    # The sample can end in the middle of a multi-byte UTF-8 character; ignoring
    # that final partial character is safe for delimiter sniffing only. Pandas still
    # reads the complete original file using the strictly validated encoding.
    sample = raw_sample.decode(encoding, errors="ignore")
    try:
        return csv.Sniffer().sniff(sample, delimiters=",;\t|").delimiter
    except csv.Error:
        return ","

def audit_one_file(path: Path) -> dict[str, Any]:
    logging.info("Auditing %s", path.name)
    encoding = detect_text_encoding(path)
    delimiter = detect_csv_delimiter(path, encoding)
    header = pd.read_csv(path, nrows=0, encoding=encoding, sep=delimiter)
    columns = [str(c) for c in header.columns]
    hour_columns = identify_hour_columns(columns)
    pivoted_hourly_candidate = len(hour_columns) >= 18
    detected_date_or_period_column = identify_timestamp(columns)
    # A date column plus a spread of hour-of-day columns is a pivoted hourly table,
    # not a single timestamp series. Do not mislabel the date column as a timestamp.
    timestamp_col = None if pivoted_hourly_candidate else detected_date_or_period_column
    period_columns = [column for column in columns if column not in hour_columns]
    station_id_col = find_column(columns, [r"station_id", r"station_code", r"^site_id$", r"^location_id$"])
    station_name_col = find_column(columns, [r"station_name", r"^station$", r"monitoring_station", r"site_name", r"^location$"])
    lat_col = find_column(columns, [r"^station_latitude$", r"^latitude$", r"^lat$"])
    lon_col = find_column(columns, [r"^station_longitude$", r"^longitude$", r"^lon$", r"^lng$"])
    sensor_id_col = find_column(columns, [r"sensor_id", r"sensors_id"])
    parameter_col = find_column(columns, [r"^parameter$", r"^parameter_name$", r"pollutant_name"])
    value_col = find_column(columns, [r"^value$", r"measurement_value", r"concentration"])
    unit_col = find_column(columns, [r"^unit$", r"^units$", r"measurement_unit"])
    pollutants = pollutant_columns(columns)
    is_long = bool(parameter_col and value_col)

    null_counts: Counter[str] = Counter()
    numeric_valid: Counter[str] = Counter()
    parameter_row_counts: Counter[str] = Counter()
    numeric_min: dict[str, float] = {}
    numeric_max: dict[str, float] = {}
    unit_hints: dict[str, set[str]] = {}
    hour_numeric_valid: Counter[str] = Counter()
    hour_numeric_min: dict[str, float] = {}
    hour_numeric_max: dict[str, float] = {}
    stations: set[str] = set()
    station_ids: set[str] = set()
    coordinate_samples: set[tuple[float, float]] = set()
    exact_row_hashes: set[int] = set()
    timestamp_keys: set[str] = set()
    duplicate_rows = 0
    repeated_timestamps = 0
    total_rows = 0
    timestamp_valid = 0
    timestamp_invalid = 0
    timestamp_min: str | None = None
    timestamp_max: str | None = None
    timezone_note = "timestamp column not identified"
    timestamp_modes: set[str] = set()
    interval_minutes: list[float] = []
    previous_by_series: dict[str, pd.Timestamp] = {}

    # Read as strings to preserve station IDs with leading zeroes; numeric fields are parsed explicitly.
    reader_kwargs = {
        "chunksize": CHUNK_SIZE,
        "low_memory": False,
        "dtype": "string",
        "encoding": encoding,
        "sep": delimiter,
    }
    reader = pd.read_csv(path, **reader_kwargs)

    for chunk in reader:
        total_rows += len(chunk)
        for col in columns:
            if col in chunk.columns:
                null_counts[col] += int(chunk[col].isna().sum())

        row_hashes = pd.util.hash_pandas_object(chunk.astype("string").fillna("<NA>"), index=False)
        for row_hash in row_hashes.tolist():
            value_hash = int(row_hash)
            if value_hash in exact_row_hashes:
                duplicate_rows += 1
            else:
                exact_row_hashes.add(value_hash)

        for col, target in ((station_name_col, stations), (station_id_col, station_ids)):
            if col and col in chunk.columns:
                target.update(str(v).strip() for v in chunk[col].dropna().unique() if str(v).strip())

        if lat_col and lon_col and lat_col in chunk and lon_col in chunk:
            coords = pd.DataFrame({
                "lat": pd.to_numeric(chunk[lat_col], errors="coerce"),
                "lon": pd.to_numeric(chunk[lon_col], errors="coerce"),
            }).dropna().drop_duplicates()
            for row in coords.head(1000).itertuples(index=False):
                coordinate_samples.add((round(float(row.lat), 6), round(float(row.lon), 6)))

        for hour_col in hour_columns:
            numeric_hour = pd.to_numeric(chunk[hour_col], errors="coerce")
            hour_numeric_valid[hour_col] += int(numeric_hour.notna().sum())
            if numeric_hour.notna().any():
                low, high = float(numeric_hour.min()), float(numeric_hour.max())
                hour_numeric_min[hour_col] = min(hour_numeric_min.get(hour_col, low), low)
                hour_numeric_max[hour_col] = max(hour_numeric_max.get(hour_col, high), high)

        for canonical, col in pollutants.items():
            numeric = pd.to_numeric(chunk[col], errors="coerce")
            numeric_valid[canonical] += int(numeric.notna().sum())
            if numeric.notna().any():
                low, high = float(numeric.min()), float(numeric.max())
                numeric_min[canonical] = min(numeric_min.get(canonical, low), low)
                numeric_max[canonical] = max(numeric_max.get(canonical, high), high)

        if is_long and parameter_col in chunk and value_col in chunk:
            raw_parameters = chunk[parameter_col].astype("string").str.strip().str.lower()
            canonical_parameters = raw_parameters.map(canonical_long_parameter)
            numeric_values = pd.to_numeric(chunk[value_col], errors="coerce")
            for canonical in sorted(set(canonical_parameters.dropna().tolist())):
                mask = canonical_parameters.eq(canonical)
                values = numeric_values.loc[mask]
                parameter_row_counts[canonical] += int(mask.sum())
                numeric_valid[canonical] += int(values.notna().sum())
                if values.notna().any():
                    low, high = float(values.min()), float(values.max())
                    numeric_min[canonical] = min(numeric_min.get(canonical, low), low)
                    numeric_max[canonical] = max(numeric_max.get(canonical, high), high)
                if unit_col and unit_col in chunk:
                    unit_hints.setdefault(canonical, set()).update(
                        str(v).strip() for v in chunk.loc[mask, unit_col].dropna().unique() if str(v).strip()
                    )

        if timestamp_col and timestamp_col in chunk:
            parsed, timezone_note, timestamp_mode = parse_timestamp(chunk[timestamp_col])
            if timestamp_mode != "empty":
                timestamp_modes.add(timestamp_mode)
            valid_mask = parsed.notna()
            valid = parsed.loc[valid_mask]
            timestamp_valid += len(valid)
            timestamp_invalid += len(parsed) - len(valid)
            # Never compare naive local times with offset-aware timestamps. If modes differ
            # across chunks, all temporal range/interval conclusions are suppressed below.
            temporal_comparable = len(timestamp_modes) == 1 and timestamp_mode != "mixed"
            if not valid.empty and temporal_comparable:
                current_min = valid.min()
                current_max = valid.max()
                current_min_text = current_min.isoformat()
                current_max_text = current_max.isoformat()
                timestamp_min = min(timestamp_min, current_min_text) if timestamp_min else current_min_text
                timestamp_max = max(timestamp_max, current_max_text) if timestamp_max else current_max_text

                if is_long:
                    base_series = chunk[station_id_col].astype("string") if station_id_col else chunk[station_name_col].astype("string") if station_name_col else pd.Series("station_unknown", index=chunk.index, dtype="string")
                    sensor_series = chunk[sensor_id_col].astype("string") if sensor_id_col else chunk[parameter_col].astype("string")
                    series_values = (base_series.fillna("station_unknown") + "|" + sensor_series.fillna("sensor_unknown")).astype("string")
                else:
                    key_col = station_id_col or station_name_col
                    series_values = chunk[key_col].astype("string").fillna("station_unknown") if key_col else pd.Series("station_unknown", index=chunk.index, dtype="string")
                    if sensor_id_col:
                        series_values = (series_values + "|" + chunk[sensor_id_col].astype("string").fillna("sensor_unknown")).astype("string")

                timing = pd.DataFrame({"series": series_values.loc[valid_mask], "timestamp": valid})
                for series_name, group in timing.groupby("series", sort=False):
                    ordered = group["timestamp"].sort_values()
                    for timestamp in ordered.tolist():
                        timestamp_key = f"{series_name}|{timestamp}"
                        if timestamp_key in timestamp_keys:
                            repeated_timestamps += 1
                        else:
                            timestamp_keys.add(timestamp_key)
                    previous = previous_by_series.get(str(series_name))
                    timestamps = ordered.tolist()
                    if previous is not None and timestamps:
                        delta = (timestamps[0] - previous).total_seconds() / 60
                        if delta > 0:
                            interval_minutes.append(delta)
                    for left, right in zip(timestamps, timestamps[1:]):
                        delta = (right - left).total_seconds() / 60
                        if delta > 0:
                            interval_minutes.append(delta)
                    if timestamps:
                        last_seen = previous_by_series.get(str(series_name))
                        previous_by_series[str(series_name)] = max(last_seen, timestamps[-1]) if last_seen is not None else timestamps[-1]

    if len(timestamp_modes) > 1 or "mixed" in timestamp_modes:
        timestamp_min = None
        timestamp_max = None
        interval_minutes = []
        repeated_timestamps = 0
        timezone_note = "mixed offset-aware and naive timestamps across file; comparable ranges and intervals suppressed"

    if total_rows == 0:
        raise ValueError("CSV contains a header but no measurement rows.")

    pollutants_summary: dict[str, Any] = {}
    for canonical, col in pollutants.items():
        valid = numeric_valid[canonical]
        pollutants_summary[canonical] = {
            "column": col,
            "unit_hint_from_header": header_unit(col),
            "numeric_values": valid,
            "null_or_non_numeric_values": total_rows - valid,
            "numeric_coverage_pct": round((valid / total_rows) * 100, 3) if total_rows else 0,
            "minimum_observed": numeric_min.get(canonical),
            "maximum_observed": numeric_max.get(canonical),
            "unit_verified": False,
        }
    if is_long:
        for canonical, row_count in parameter_row_counts.items():
            valid = numeric_valid[canonical]
            pollutant_key = canonical
            pollutants_summary[pollutant_key] = {
                "column": value_col,
                "parameter_column": parameter_col,
                "parameter_rows": row_count,
                "unit_hints_from_source_column": sorted(unit_hints.get(canonical, set())),
                "numeric_values": valid,
                "null_or_non_numeric_values": row_count - valid,
                "numeric_coverage_pct": round((valid / row_count) * 100, 3) if row_count else 0,
                "minimum_observed": numeric_min.get(canonical),
                "maximum_observed": numeric_max.get(canonical),
                "unit_verified": False,
            }

    interval_counter = Counter(round(v, 3) for v in interval_minutes if v > 0)
    modal_interval = interval_counter.most_common(1)[0][0] if interval_counter else None
    median_interval = float(pd.Series(interval_minutes).median()) if interval_minutes else None
    max_interval = max(interval_minutes) if interval_minutes else None
    likely_gaps = sum(1 for value in interval_minutes if modal_interval and value > modal_interval * 1.5)
    file_station = path.stem.split("__", 1)[-1]
    return {
        "file": str(path.relative_to(ROOT)).replace("\\", "/"),
        "file_size_bytes": path.stat().st_size,
        "sha256": sha256_file(path),
        "rows": total_rows,
        "column_count": len(columns),
        "columns": columns,
        "text_encoding": encoding,
        "delimiter": "\\t" if delimiter == "\t" else delimiter,
        "data_layout": (
            "hourly_wide_pivot_candidate" if pivoted_hourly_candidate
            else "long_measurements" if is_long
            else "wide_observations"
        ),
        "hour_column_count": len(hour_columns),
        "hour_columns": hour_columns,
        "period_column_candidates": period_columns if pivoted_hourly_candidate else [],
        "hourly_pivot_numeric_summary": {
            column: {
                "numeric_values": hour_numeric_valid[column],
                "null_or_non_numeric_values": total_rows - hour_numeric_valid[column],
                "numeric_coverage_pct": round((hour_numeric_valid[column] / total_rows) * 100, 3) if total_rows else 0,
                "minimum_observed": hour_numeric_min.get(column),
                "maximum_observed": hour_numeric_max.get(column),
            }
            for column in hour_columns
        },
        "timestamp_column": timestamp_col,
        "timestamp_timezone_note": timezone_note,
        "timestamp_timezone_mode": next(iter(timestamp_modes)) if len(timestamp_modes) == 1 else "mixed_or_unavailable",
        "timestamp_valid_rows": timestamp_valid,
        "timestamp_invalid_rows": timestamp_invalid,
        "timestamp_min": timestamp_min,
        "timestamp_max": timestamp_max,
        "modal_interval_minutes": modal_interval,
        "median_positive_interval_minutes": round(median_interval, 3) if median_interval is not None else None,
        "maximum_positive_interval_minutes": round(max_interval, 3) if max_interval is not None else None,
        "intervals_over_1_5x_modal_count": likely_gaps,
        "duplicate_full_rows": duplicate_rows,
        "repeated_timestamps_within_file": repeated_timestamps,
        "station_id_column": station_id_col,
        "station_name_column": station_name_col,
        "sensor_id_column": sensor_id_col,
        "parameter_column": parameter_col,
        "value_column": value_col,
        "station_names_observed": sorted(stations),
        "station_ids_observed": sorted(station_ids),
        "filename_station_hint": file_station,
        "latitude_column": lat_col,
        "longitude_column": lon_col,
        "coordinate_samples": [{"latitude": a, "longitude": b} for a, b in sorted(coordinate_samples)[:100]],
        "pollutants": pollutants_summary,
        "null_counts": dict(null_counts),
        "notes": [
            "Raw source files are not modified.",
            "Unit labels are source/header hints only and have not been independently verified.",
            "Timezone-aware timestamps are retained as parsed; naive timestamps remain timezone-unknown.",
            "Min/max ranges are descriptive checks, not proof of physically valid measurements.",
            "For long-format sources, sampling intervals are evaluated separately by station and sensor.",
            "Hour-of-day columns are flagged as a pivoted candidate; the auditor does not reconstruct timestamps or infer whether values are AQI or pollutant concentrations.",
        ],
    }


def write_outputs(results: list[dict[str, Any]]) -> None:
    REPORTS.mkdir(parents=True, exist_ok=True)
    (REPORTS / "resource_audit.json").write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")

    summary_fields = [
        "file", "rows", "column_count", "data_layout", "text_encoding", "delimiter", "timestamp_column", "timestamp_valid_rows", "timestamp_invalid_rows", "timestamp_min", "timestamp_max",
        "timestamp_timezone_note", "hour_column_count", "hour_columns", "period_column_candidates", "modal_interval_minutes", "median_positive_interval_minutes",
        "maximum_positive_interval_minutes", "intervals_over_1_5x_modal_count",
        "duplicate_full_rows", "repeated_timestamps_within_file", "station_name_column",
        "station_names_observed", "station_ids_observed", "latitude_column", "longitude_column",
        "pm25_numeric_coverage_pct", "pm10_numeric_coverage_pct", "sha256",
    ]
    with (REPORTS / "resource_audit_summary.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=summary_fields)
        writer.writeheader()
        for result in results:
            row = {key: result.get(key) for key in summary_fields}
            row["station_names_observed"] = " | ".join(result.get("station_names_observed", []))
            row["station_ids_observed"] = " | ".join(result.get("station_ids_observed", []))
            row["hour_columns"] = " | ".join(result.get("hour_columns", []))
            row["period_column_candidates"] = " | ".join(result.get("period_column_candidates", []))
            row["pm25_numeric_coverage_pct"] = result.get("pollutants", {}).get("PM2.5", {}).get("numeric_coverage_pct")
            row["pm10_numeric_coverage_pct"] = result.get("pollutants", {}).get("PM10", {}).get("numeric_coverage_pct")
            writer.writerow(row)

    station_rows: list[dict[str, str]] = []
    for result in results:
        names = result.get("station_names_observed") or [result.get("filename_station_hint", "")]
        ids = result.get("station_ids_observed") or [""]
        for name in names:
            station_rows.append({
                "station_name_candidate": name,
                "station_id_candidate": " | ".join(ids),
                "source_file": result["file"],
                "timestamp_start": result.get("timestamp_min") or "",
                "timestamp_end": result.get("timestamp_max") or "",
                "latitude_available": "yes" if result.get("latitude_column") else "no",
                "longitude_available": "yes" if result.get("longitude_column") else "no",
                "coordinate_samples": json.dumps(result.get("coordinate_samples", []), ensure_ascii=False),
            })
    with (REPORTS / "station_registry_candidates.csv").open("w", encoding="utf-8", newline="") as handle:
        fields = ["station_name_candidate", "station_id_candidate", "source_file", "timestamp_start", "timestamp_end", "latitude_available", "longitude_available", "coordinate_samples"]
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(station_rows)

    (REPORTS / "FEASIBILITY_REPORT.md").write_text(build_report(results), encoding="utf-8")


def build_report(results: list[dict[str, Any]]) -> str:
    discovery_path = REPORTS / "source_discovery.json"
    intake_path = REPORTS / "source_intake_status.json"
    failure_path = REPORTS / "audit_failures.json"

    discovery_state: dict[str, Any] = {}
    intake_state: dict[str, Any] = {}
    audit_failures: list[dict[str, Any]] = []
    for path, target in ((discovery_path, discovery_state), (intake_path, intake_state)):
        if path.exists():
            try:
                target.update(json.loads(path.read_text(encoding="utf-8")))
            except (OSError, ValueError, TypeError):
                target["report_read_error"] = True
    if failure_path.exists():
        try:
            audit_failures = json.loads(failure_path.read_text(encoding="utf-8"))
        except (OSError, ValueError, TypeError):
            audit_failures = [{"message": "audit_failures.json could not be parsed"}]

    total_rows = sum(int(r.get("rows", 0)) for r in results)
    timestamp_files = sum(bool(r.get("timestamp_column")) for r in results)
    pm25_files = sum("PM2.5" in r.get("pollutants", {}) for r in results)
    pm10_files = sum("PM10" in r.get("pollutants", {}) for r in results)
    coordinate_files = sum(bool(r.get("latitude_column") and r.get("longitude_column")) for r in results)
    duplicate_files = sum(int(r.get("duplicate_full_rows", 0)) > 0 for r in results)
    unique_station_candidates = sorted({
        name for r in results for name in (r.get("station_names_observed") or []) if name
    })
    selected_resources = discovery_state.get("selected_resources", [])
    current_input_files = []
    for path in local_source_files():
        try:
            if path.stat().st_size > 0:
                current_input_files.append(path)
        except OSError:
            current_input_files.append(path)
    input_file_count = len(current_input_files)

    lines = [
        "# AtmosIQ — Phase 2 Hyderabad Data Feasibility Report",
        "",
        f"Generated (UTC): {datetime.now(timezone.utc).isoformat(timespec='seconds')}",
        "",
        "> This report describes only local source files actually present at audit time. It does not certify measurement accuracy, legal rights, station continuity, public-health safety, or forecasting suitability.",
        "",
        "## Executive summary",
        "",
        f"- Non-empty CSV files found in raw intake: **{input_file_count}**",
        f"- Measurement files successfully audited: **{len(results)}**",
        f"- Total measurement rows: **{total_rows:,}**",
        f"- Files with a detected timestamp: **{timestamp_files}**",
        f"- Files containing PM2.5: **{pm25_files}**",
        f"- Files containing PM10: **{pm10_files}**",
        f"- Files with both latitude and longitude columns: **{coordinate_files}**",
        f"- Files with duplicate full rows: **{duplicate_files}**",
        f"- Distinct station-name candidates found: **{len(unique_station_candidates)}**",
        "",
        "## Source access status",
        "",
        "- Catalogue: `bundled_source_catalogue` (loaded locally; no CKAN request was made).",
        "- Automatic OpenCity downloads: `disabled_after_user_confirmed_HTTP_403`.",
        "- OpenCity direct-download URLs are retained for provenance only. AtmosIQ does not retry them, rotate identities, use proxies, or attempt to bypass access controls.",
        f"- Local file intake: `{intake_state.get('status', 'not_run')}`.",
    ]
    if intake_state.get("message"):
        lines.append(f"- Intake note: {intake_state['message']}")
    if audit_failures:
        lines.append(f"- Files requiring intake/parse review: **{len(audit_failures)}** (see `audit_failures.json`).")

    if not results:
        lines += [
            "",
            "## Current state",
            "",
            "**No measurement data has been audited yet.** The Phase 2 tooling and source catalogue ran successfully, but no usable source CSV rows were available under `data/raw/opencity/`.",
            "",
            "This is an input-availability or file-quality state, not a Python or audit-program failure. No observations, coverage, pollutant values, AQI values, or forecasts were fabricated or substituted.",
        ]

    lines += [
        "",
        "## Resource-level findings",
        "",
        "| File | Layout | Rows | Hour cols | Timestamp range | Modal interval (min) | PM2.5 numeric coverage | PM10 numeric coverage | Duplicate rows | Long gaps |",
        "|---|---|---:|---:|---|---:|---:|---:|---:|---:|",
    ]
    for result in results:
        pollutants = result.get("pollutants", {})
        pm25 = pollutants.get("PM2.5", {}).get("numeric_coverage_pct")
        pm10 = pollutants.get("PM10", {}).get("numeric_coverage_pct")
        interval = result.get("modal_interval_minutes")
        span = f"{result.get('timestamp_min') or 'unknown'} → {result.get('timestamp_max') or 'unknown'}"
        lines.append(
            f"| `{Path(result['file']).name}` | {result.get('data_layout', 'unknown')} | {result.get('rows', 0):,} | {result.get('hour_column_count', 0)} | {span} | "
            f"{interval if interval is not None else 'unknown'} | "
            f"{f'{pm25:.1f}%' if pm25 is not None else 'not found'} | "
            f"{f'{pm10:.1f}%' if pm10 is not None else 'not found'} | "
            f"{result.get('duplicate_full_rows', 0):,} | {result.get('intervals_over_1_5x_modal_count', 0):,} |"
        )
    if not results:
        lines.append("| — | — | 0 | 0 | — | — | — | — | — | — |")

    lines += [
        "",
        "## Selected source resources",
        "",
        "These resources are the four-station pilot candidates. The selected profile controls this catalogue list only; all local CSV/CSV.GZ files under data/raw/opencity are audited. Use normal browser Download controls where permitted. Direct URLs already returned HTTP 403 and are not retried automatically.",
        "",
        "| Station | Period candidate | Resource page | Catalogue licence label |",
        "|---|---|---|---|",
    ]
    for resource in selected_resources:
        name = str(resource.get("name", "Unknown resource"))
        station = str(resource.get("atmosiq_station_match") or "unmatched")
        period = str(resource.get("atmosiq_period_candidate") or "unclassified")
        page = str(resource.get("resource_page") or discovery_state.get("dataset_page") or DATASET_PAGE)
        license_label = str(resource.get("license_title") or resource.get("license_id") or "not specified")
        lines.append(f"| {station} | {period} | [{name}]({page}) | {license_label} |")
    if not selected_resources:
        lines.append(f"| — | — | [OpenCity dataset page]({DATASET_PAGE}) | — |")

    lines += [
        "",
        "## Data-quality and compatibility rules",
        "",
        "1. **Do not merge the 2017–2023 hourly candidates with the 2024–2025 15-minute candidates yet.** Validate station identity, time semantics, units, coverage and overlaps first.",
        "2. **Do not interpret naive timestamps as IST automatically.** Confirm timezone and source semantics for each file.",
        "3. **Do not infer verified units from a column label.** Treat header units as hints until confirmed against source documentation.",
        "4. **Do not treat out-of-range values as errors automatically.** Review source flags and measurement context before filtering.",
        "5. **A matching station name is not proof of continuous station identity.** Check identifiers, coordinates, relocations, provider changes and gaps.",
        "6. **No imputation, resampling, station averaging, AQI calculation, interpolation, weather join or model training was performed in Phase 2.**",
        "",
        "## Initial forecast-readiness checklist",
        "",
        "| Requirement | Evidence in this audit |",
        "|---|---|",
        f"| Timestamp field identifiable | {'Detected in one or more files; inspect each source' if timestamp_files else 'Not established'} |",
        f"| PM2.5 available | {'Found in one or more files; continuity not approved' if pm25_files else 'Not established'} |",
        f"| PM10 available | {'Found in one or more files; continuity not approved' if pm10_files else 'Not established'} |",
        f"| Station names/IDs | {'Candidate values detected; identity not yet verified' if unique_station_candidates or any(r.get('station_ids_observed') for r in results) else 'Not established'} |",
        f"| Coordinates | {'Coordinate columns detected; verify values' if coordinate_files else 'Not established'} |",
        "| Timezone and period semantics | **Must be confirmed source by source** |",
        "| Units independently verified | **Not yet confirmed** |",
        "| Cross-source station continuity | **Not yet established** |",
        "| Weather alignment | **Not yet approved** |",
        "| Model training | **Not approved in Phase 2** |",
        "",
        "## Files generated",
        "",
        "- `source_discovery.csv` / `.json` — local source-linked resource catalogue.",
        "- `source_intake_status.json` — source file intake status; no automated download attempt is made.",
        "- `resource_audit.json` / `resource_audit_summary.csv` — file-level schema, missingness, timestamp range, intervals, pollutant coverage, duplicates and SHA-256.",
        "- `station_registry_candidates.csv` — station identity and coordinate candidates found in source CSVs.",
        "- `audit_failures.json` — empty, unreadable or malformed files, if any.",
        "- `FEASIBILITY_REPORT.md` — this report.",
        "",
        "## Source and licence notes",
        "",
        f"- OpenCity dataset catalogue: {DATASET_PAGE}",
        "- The catalogue lists historical AQI-labelled resources described as hourly for 2017–2023, and newer station-specific resources catalogued as 15-minute AQI data. Check each resource page and original CSV/data dictionary for exact schema and value semantics.",
        "- The catalogue displays a Public Domain licence label for these resources. Preserve CPCB/source credit and verify the individual resource's current terms before redistribution.",
        "- OpenAQ is not an automatic replacement source in this package; no OpenAQ API integration or data retrieval is performed.",
        "",
        "## Exact next action",
        "",
    ]
    if results:
        lines += [
            "1. Review `resource_audit_summary.csv` and `station_registry_candidates.csv` against the original source pages.",
            "2. Resolve any entries in `audit_failures.json` without editing raw source files.",
            "3. Verify station identity, timestamps/timezone, units, period coverage and source attribution before considering a cross-period merge.",
            "4. Share the report files for a Phase 2 review. Phase 3 remains blocked until the exit conditions in `docs/PHASE_2_DATA_AUDIT.md` are met.",
        ]
        phase_status = "source_files_audited_review_required"
    elif input_file_count > 0 or audit_failures:
        lines += [
            "1. Open `audit_failures.json` and review each file-level issue (for example an empty or unreadable file).",
            "2. Re-download the affected original file through the source's authorized browser interface if it is incomplete; do not edit or overwrite the original copy.",
            "3. Rerun `RUN_PHASE2_QUICK.bat` after correcting the intake files.",
        ]
        phase_status = "source_files_present_review_required"
    else:
        lines += [
            "1. Open `OPEN_OPENCITY_RESOURCE_PAGES.bat` from the project root, or open the source links in the table above.",
            "2. In your normal browser, download the four 2017–2023 hourly CSVs and four 2024–2025 15-minute CSVs where the provider makes them available.",
            "3. Save the original CSV files unchanged in `data/raw/opencity/`. Do not open and resave them in Excel, because that can alter dates, encodings or numeric precision.",
            "4. Rerun `RUN_PHASE2_QUICK.bat`. It will audit all CSV files found in the raw intake folder and update this report.",
            "5. If the resource pages or browser downloads are also blocked with HTTP 403, this is a source-host/network access restriction. Obtain the files through an authorized CPCB/OpenCity channel; the project will not bypass it.",
        ]
        phase_status = "awaiting_authorized_source_files"
    lines += [
        "",
        f"**Phase 2 status:** `{phase_status}`. Do not start Phase 3 until source data has been audited and the exit conditions in `docs/PHASE_2_DATA_AUDIT.md` are met.",
        "",
    ]
    return "\n".join(lines)

def audit_local_files() -> list[dict[str, Any]]:
    """Audit only user-supplied CSV/CSV.GZ files under data/raw/opencity; never change source bytes."""
    paths = local_source_files()
    results: list[dict[str, Any]] = []
    failures: list[dict[str, str]] = []
    for path in paths:
        try:
            if path.stat().st_size == 0:
                failures.append({
                    "file": str(path.relative_to(ROOT)).replace("\\", "/"),
                    "error_type": "EmptySourceFile",
                    "message": "The source file is empty (0 bytes); no data rows can be audited.",
                })
                continue
            results.append(audit_one_file(path))
        except Exception as exc:
            failures.append({
                "file": str(path.relative_to(ROOT)).replace("\\", "/"),
                "error_type": type(exc).__name__,
                "message": str(exc),
            })
            logging.warning("A source file could not be profiled; the original was left untouched: %s", path.name)
    REPORTS.mkdir(parents=True, exist_ok=True)
    (REPORTS / "audit_failures.json").write_text(json.dumps(failures, indent=2, ensure_ascii=False), encoding="utf-8")
    write_outputs(results)
    if results:
        logging.info("Audit complete: %d file(s), %d input issue(s). Report: %s", len(results), len(failures), REPORTS / "FEASIBILITY_REPORT.md")
    elif failures:
        logging.info("No usable measurement CSVs were profiled; %d input issue(s) need review. See audit_failures.json.", len(failures))
    else:
        logging.info("No measurement CSVs are present. The report explains how to add source files: %s", REPORTS / "FEASIBILITY_REPORT.md")
    return results

def save_discovery_report(package: dict[str, Any], all_resources: list[dict[str, Any]], selected: list[dict[str, Any]], profile: str) -> None:
    REPORTS.mkdir(parents=True, exist_ok=True)
    serialisable = {
        "package": {k: package.get(k) for k in ("id", "name", "title", "url", "license_title", "license_id", "metadata_created", "metadata_modified", "author", "maintainer")},
        "profile": profile,
        "discovery_method": package.get("metadata_source", "bundled_source_catalogue"),
        "metadata_note": package.get("metadata_note", "No live network request was made."),
        "dataset_page": package.get("url", DATASET_PAGE),
        "resource_count_csv": len(all_resources),
        "selected_count": len(selected),
        "selected_resources": [
            {k: r.get(k) for k in ("id", "name", "format", "url", "resource_page", "size", "hash", "license_title", "license_id", "last_modified", "created", "metadata_last_updated", "credit", "atmosiq_period_candidate", "atmosiq_station_match")}
            for r in selected
        ],
    }
    (REPORTS / "source_discovery.json").write_text(json.dumps(serialisable, indent=2, ensure_ascii=False), encoding="utf-8")
    with (REPORTS / "source_discovery.csv").open("w", encoding="utf-8", newline="") as handle:
        fields = ["id", "name", "format", "size", "license_title", "license_id", "last_modified", "metadata_last_updated", "period_candidate", "station_match", "resource_page", "url"]
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for r in selected:
            writer.writerow({
                "id": r.get("id", ""), "name": r.get("name", ""), "format": r.get("format", ""),
                "size": r.get("size", ""), "license_title": r.get("license_title", ""),
                "license_id": r.get("license_id", ""), "last_modified": r.get("last_modified", ""),
                "metadata_last_updated": r.get("metadata_last_updated", ""),
                "period_candidate": r.get("atmosiq_period_candidate", ""), "station_match": r.get("atmosiq_station_match", ""),
                "resource_page": r.get("resource_page", ""), "url": r.get("url", ""),
            })


def local_source_files() -> list[Path]:
    """Return CSV/CSV.GZ files from the dedicated OpenCity intake folder only."""
    if not DATA_RAW.exists():
        return []
    candidates = []
    for path in DATA_RAW.rglob("*"):
        if not path.is_file():
            continue
        lowered_name = path.name.casefold()
        if lowered_name.endswith(".csv") or lowered_name.endswith(".csv.gz"):
            candidates.append(path)
    return sorted(set(candidates))


def _write_manual_intake_state(selected: list[dict[str, Any]]) -> dict[str, Any]:
    REPORTS.mkdir(parents=True, exist_ok=True)
    csv_files = local_source_files()
    local_files = []
    empty_files = []
    for path in csv_files:
        try:
            (local_files if path.stat().st_size > 0 else empty_files).append(path)
        except OSError:
            # The audit path reports file access errors with the filename.
            local_files.append(path)
    payload = {
        "provider": "OpenCity/CPCB source files supplied by the user",
        "status": "local_files_present" if local_files else "empty_files_only" if empty_files else "manual_browser_download_required",
        "network_requests_made": False,
        "selected_resource_count": len(selected),
        "local_csv_count": len(local_files),
        "empty_csv_count": len(empty_files),
        "message": (
            f"Found {len(local_files)} non-empty local CSV file(s) and {len(empty_files)} empty file(s) under data/raw/opencity; original files will not be modified."
            if local_files else
            f"Found {len(empty_files)} empty file(s) and no usable CSV content. See audit_failures.json; source files were not modified."
            if empty_files else
            "OpenCity returned HTTP 403 from the metadata API and all eight direct download URLs in the user's prior run. Automatic retrieval is disabled. Download files through the source's normal browser interface if permitted, then place original CSVs in data/raw/opencity/."
        ),
        "generated_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    (REPORTS / "source_intake_status.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return payload


def run_pipeline(profile: str, perform_audit: bool = True) -> list[dict[str, Any]]:
    """Refresh the resource shortlist and optionally audit every local intake CSV.

    The profile controls the catalogue shortlist only. Audit commands inspect all CSV and
    CSV.GZ files under data/raw/opencity because a locally named file is not assumed to
    correspond to a catalogue resource until provenance is confirmed.
    """
    REPORTS.mkdir(parents=True, exist_ok=True)
    config = load_config()
    package, resources = curated_resource_fallback(config)
    selected = choose_resources(resources, profile)
    save_discovery_report(package, resources, selected, profile)
    logging.info("Loaded %d catalogue resources; profile '%s' selected %d.", len(resources), profile, len(selected))

    state = _write_manual_intake_state(selected)
    logging.info("Source intake status: %s. No network request or blocked URL retry was made.", state["status"])

    if perform_audit:
        results = audit_local_files()
    else:
        # Catalogue refresh must not erase or replace an existing measurement audit.
        results = []
    return results


def main() -> int:
    configure_logging()
    parser = argparse.ArgumentParser(description="AtmosIQ Phase 2 Hyderabad data discovery and audit")
    subparsers = parser.add_subparsers(dest="command", required=True)

    for name in ("catalogue", "audit", "all"):
        sub = subparsers.add_parser(name)
        sub.add_argument("--profile", choices=["quick", "recent-four", "full"], default="quick")

    args = parser.parse_args()
    try:
        if args.command == "catalogue":
            audit_file = REPORTS / "resource_audit.json"
            previous_results: list[dict[str, Any]] = []
            if audit_file.exists():
                try:
                    loaded = json.loads(audit_file.read_text(encoding="utf-8"))
                    if isinstance(loaded, list):
                        previous_results = loaded
                except (OSError, ValueError, TypeError):
                    logging.warning("Existing audit result could not be loaded; it was not used for the refreshed report.")
            run_pipeline(args.profile, perform_audit=False)
            if not (REPORTS / "audit_failures.json").exists():
                (REPORTS / "audit_failures.json").write_text("[]", encoding="utf-8")
            write_outputs(previous_results)
        else:
            run_pipeline(args.profile, perform_audit=True)
        print(f"Phase 2 report: {REPORTS / 'FEASIBILITY_REPORT.md'}")
        print("The report distinguishes audited source data from files that are still awaiting authorized intake.")
        return 0
    except (KeyboardInterrupt, SystemExit):
        raise
    except Exception as exc:
        logging.exception("A local Phase 2 application defect occurred: %s", exc)
        logging.error("Original source files were not modified. Review the report and diagnostics.")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
