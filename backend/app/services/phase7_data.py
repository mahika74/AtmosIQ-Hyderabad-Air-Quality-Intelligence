from __future__ import annotations

import hashlib
import json
from functools import lru_cache
from pathlib import Path, PurePosixPath
from typing import Any

import pandas as pd

from app.data_pipeline.config import PROJECT_ROOT

REPORTS = PROJECT_ROOT / "data" / "reports"
PROCESSED = PROJECT_ROOT / "data" / "processed"
STATION_GEO_REGISTRY = PROJECT_ROOT / "data" / "config" / "station_geo_registry.json"
STATION_NAMES = ("ECIL Kapra", "IITH Kandi", "New Malakpet", "Zoo Park")
LOCAL_TIMEZONE = "Asia/Kolkata"

PHASE4_TABLES = {
    "monthly": "monthly_pollutant_summary_ist.csv",
    "hourly": "hour_of_day_profile_ist.csv",
    "weekday": "day_of_week_profile_ist.csv",
    "aqi_yearly": "historical_aqi_yearly_summary.csv",
    "quality": "feature_missingness_by_station.csv",
    "sensor_resolution": "sensor_resolution_review.csv",
    "descriptive": "pollutant_descriptive_statistics.csv",
}

PHASE6_TABLES = {
    "stations": "station_hyperlocal_summary.csv",
    "monthly_comparison": "same_timestamp_monthly_station_comparison.csv",
    "associations": "station_pairwise_associations.csv",
    "distances": "station_pairwise_distances.csv",
    "anomalies": "anomaly_observations.csv",
    "events": "pollution_event_candidates.csv",
    "forecast_station_horizon": "forecast_performance_by_station_horizon.csv",
    "forecast_monthly": "forecast_performance_by_month.csv",
    "forecast_bands": "forecast_performance_by_concentration_band.csv",
    "forecast_drift": "forecast_error_drift_review.csv",
    "forecast_intervals": "forecast_interval_calibration_review.csv",
}


class DataProductUnavailable(RuntimeError):
    """A phase output needed by the API has not been generated yet."""


class DataProductIntegrityError(RuntimeError):
    """A published output does not match its saved manifest."""


def _read_json(path: Path) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise DataProductIntegrityError(f"Could not read {path.name}: {exc}") from exc
    if not isinstance(value, dict):
        raise DataProductIntegrityError(f"Expected a JSON object in {path.name}.")
    return value


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _safe_relative_path(raw_path: str) -> Path:
    """Resolve a manifest path while rejecting absolute paths and traversal."""
    candidate = PurePosixPath(str(raw_path).replace("\\", "/"))
    if candidate.is_absolute() or not candidate.parts or any(part in ("", ".", "..") for part in candidate.parts):
        raise DataProductIntegrityError(f"Unsafe output path in manifest: {raw_path!r}")
    return Path(*candidate.parts)


def _load_run_table(phase: str, filename: str) -> pd.DataFrame:
    report_root = REPORTS / phase
    manifest = _read_json(report_root / f"{phase}_manifest.json")
    if not manifest:
        raise DataProductUnavailable(f"{phase.title()} outputs are not available. Run the phase launcher first.")
    if manifest.get("status") != "verified":
        raise DataProductIntegrityError(f"The latest {phase.title()} manifest is not marked verified.")
    run_id = str(manifest.get("run_id", ""))
    if not run_id or any(char not in "0123456789T-Z" for char in run_id):
        raise DataProductIntegrityError(f"Invalid run identifier in {phase.title()} manifest.")
    run_root = report_root / "runs" / run_id
    relative = _safe_relative_path(filename)
    path = run_root / relative
    records = manifest.get("outputs", [])
    record = next((item for item in records if item.get("path") == relative.as_posix()), None)
    if record is None:
        raise DataProductUnavailable(f"{filename} is not listed in the verified {phase.title()} run.")
    if not path.is_file():
        raise DataProductIntegrityError(f"Manifest-listed {phase.title()} output is missing: {filename}")
    if path.stat().st_size != int(record.get("bytes", -1)) or _sha256(path) != record.get("sha256"):
        raise DataProductIntegrityError(f"Manifest verification failed for {phase.title()} output: {filename}")
    try:
        return pd.read_csv(path)
    except Exception as exc:
        raise DataProductIntegrityError(f"Could not parse {filename}: {exc}") from exc


def _load_phase4_table(filename: str) -> pd.DataFrame:
    report_root = REPORTS / "phase4"
    manifest = _read_json(report_root / "phase4_manifest.json")
    if not manifest:
        raise DataProductUnavailable("Phase 4 EDA outputs are not available. Run RUN_PHASE4.bat first.")
    relative = _safe_relative_path(filename).as_posix()
    output_hashes = manifest.get("output_hashes", {})
    expected = output_hashes.get(relative)
    path = report_root / relative
    if not expected or not path.is_file():
        raise DataProductUnavailable(f"Phase 4 output {filename} is not available.")
    expected_hash = expected.get("sha256") if isinstance(expected, dict) else None
    expected_size = expected.get("size_bytes") if isinstance(expected, dict) else None
    if expected_hash and _sha256(path) != expected_hash:
        raise DataProductIntegrityError(f"Phase 4 output hash mismatch: {filename}")
    if expected_size is not None and path.stat().st_size != int(expected_size):
        raise DataProductIntegrityError(f"Phase 4 output size mismatch: {filename}")
    try:
        return pd.read_csv(path)
    except Exception as exc:
        raise DataProductIntegrityError(f"Could not parse Phase 4 output {filename}: {exc}") from exc


def _load_phase5_table(filename: str) -> pd.DataFrame:
    report_root = REPORTS / "phase5"
    manifest = _read_json(report_root / "phase5_manifest.json")
    if not manifest:
        raise DataProductUnavailable("Phase 5 forecast outputs are not available. Run RUN_PHASE5.bat first.")
    if manifest.get("status") != "verified":
        raise DataProductIntegrityError("The latest Phase 5 manifest is not marked verified.")
    run_id = str(manifest.get("run_id", ""))
    if not run_id or any(char not in "0123456789T-Z" for char in run_id):
        raise DataProductIntegrityError("Invalid run identifier in Phase 5 manifest.")
    relative = _safe_relative_path(filename)
    run_root = report_root / "runs" / run_id
    path = run_root / relative
    record = next((item for item in manifest.get("outputs", []) if item.get("path") == relative.as_posix()), None)
    if record is None:
        raise DataProductUnavailable(f"{filename} is not listed in the verified Phase 5 run.")
    if not path.is_file() or path.stat().st_size != int(record.get("bytes", -1)) or _sha256(path) != record.get("sha256"):
        raise DataProductIntegrityError(f"Manifest verification failed for Phase 5 output: {filename}")
    try:
        return pd.read_csv(path)
    except Exception as exc:
        raise DataProductIntegrityError(f"Could not parse Phase 5 output {filename}: {exc}") from exc


def _phase3_parquet_path(dataset: str) -> Path:
    if dataset == "pollutant":
        relative = "data/processed/pollutant_observations/pollutant_observations.parquet"
    elif dataset == "historical_aqi":
        relative = "data/processed/historical_aqi/hourly_aqi.parquet"
    else:
        raise ValueError("Unsupported curated dataset.")
    manifest_path = REPORTS / "phase3" / "pipeline_run_manifest.json"
    manifest = _read_json(manifest_path)
    if not manifest:
        raise DataProductUnavailable("Phase 3 curated datasets are not available. Run RUN_PHASE3.bat first.")
    output_record = manifest.get("outputs", {}).get(relative)
    path = PROJECT_ROOT / relative
    if not output_record or not path.is_file():
        raise DataProductUnavailable(f"The Phase 3 dataset {relative} is not available.")
    actual_hash = _sha256(path)
    if actual_hash != output_record.get("sha256") or path.stat().st_size != int(output_record.get("size_bytes", -1)):
        raise DataProductIntegrityError(f"Phase 3 Parquet integrity check failed: {relative}")
    return path


@lru_cache(maxsize=4)
def _read_parquet_cached(path_text: str, modified_ns: int) -> pd.DataFrame:
    path = Path(path_text)
    try:
        return pd.read_parquet(path, engine="pyarrow")
    except ImportError as exc:
        raise DataProductUnavailable("PyArrow is required to read curated Parquet data. Install backend requirements.") from exc
    except Exception as exc:
        raise DataProductIntegrityError(f"Could not read curated Parquet dataset: {exc}") from exc


def _read_parquet(dataset: str) -> pd.DataFrame:
    path = _phase3_parquet_path(dataset)
    return _read_parquet_cached(str(path), path.stat().st_mtime_ns).copy()


def _to_records(frame: pd.DataFrame) -> list[dict[str, Any]]:
    if frame.empty:
        return []
    # pandas' JSON encoder safely converts numpy scalar types and NaN to JSON primitives/null.
    return json.loads(frame.to_json(orient="records", date_format="iso"))


def _read_geo_registry() -> dict[str, Any]:
    payload = _read_json(STATION_GEO_REGISTRY)
    if not payload:
        raise DataProductUnavailable("Station reference metadata is not available.")
    return payload


def _safe_summary(phase: str, filename: str) -> dict[str, Any] | None:
    """Load the latest phase summary only when its corresponding manifest agrees."""
    report_root = REPORTS / phase
    summary = _read_json(report_root / filename)
    if summary is None:
        return None

    if phase == "phase3":
        manifest = _read_json(report_root / "pipeline_run_manifest.json")
        if not manifest or manifest.get("summary") != summary:
            raise DataProductIntegrityError("Phase 3 summary does not match pipeline_run_manifest.json.")
    elif phase == "phase4":
        manifest = _read_json(report_root / "phase4_manifest.json")
        if not manifest or manifest.get("summary") != summary:
            raise DataProductIntegrityError("Phase 4 summary does not match phase4_manifest.json.")
    elif phase in ("phase5", "phase6"):
        manifest = _read_json(report_root / f"{phase}_manifest.json")
        if not manifest or manifest.get("status") != "verified":
            raise DataProductIntegrityError(f"The latest {phase.title()} manifest is missing or not verified.")
        run_id = str(manifest.get("run_id", ""))
        if not run_id or any(char not in "0123456789T-Z" for char in run_id):
            raise DataProductIntegrityError(f"Invalid run identifier in {phase.title()} manifest.")
        versioned_path = report_root / "runs" / run_id / filename
        latest_path = report_root / filename
        if not versioned_path.is_file() or not latest_path.is_file() or versioned_path.read_bytes() != latest_path.read_bytes():
            raise DataProductIntegrityError(f"Latest {phase.title()} summary does not match its versioned run.")
    return summary


def get_overview() -> dict[str, Any]:
    phase3 = _safe_summary("phase3", "pipeline_summary.json")
    phase4 = _safe_summary("phase4", "phase4_summary.json")
    phase5 = _safe_summary("phase5", "phase5_summary.json")
    phase6 = _safe_summary("phase6", "phase6_summary.json")
    latest_observation_at = None
    date_start = None
    date_end = None
    parquet_available = False
    if phase3:
        try:
            observations = _read_parquet("pollutant")
            timestamps = pd.to_datetime(observations["timestamp_utc"], utc=True, errors="coerce").dropna()
            if not timestamps.empty:
                latest_observation_at = timestamps.max().tz_convert(LOCAL_TIMEZONE).isoformat()
                date_start = timestamps.min().tz_convert(LOCAL_TIMEZONE).isoformat()
                date_end = timestamps.max().tz_convert(LOCAL_TIMEZONE).isoformat()
            parquet_available = True
        except (DataProductUnavailable, DataProductIntegrityError, KeyError):
            parquet_available = False
    return {
        "project_name": "AtmosIQ",
        "city": "Hyderabad",
        "state": "Telangana",
        "country": "India",
        "current_phase": "Phase 7 — Backend and Frontend Integration",
        "data_readiness": "ingested" if phase3 and parquet_available else "audited" if phase3 else "awaiting_audit",
        "station_count": (phase6 or phase5 or phase4 or {}).get("station_count"),
        "source_files_verified": (phase3 or phase4 or phase5 or phase6 or {}).get("source_files_verified"),
        "historical_aqi_observations": (phase3 or {}).get("historical_aqi_observations"),
        "pollutant_observations": (phase6 or phase5 or phase4 or phase3 or {}).get("pollutant_observations", (phase4 or {}).get("pollutant_observations_analysed")),
        "latest_observation_at": latest_observation_at,
        "observation_range_start": date_start,
        "observation_range_end": date_end,
        "anomaly_observation_count": (phase6 or {}).get("anomaly_observation_count"),
        "event_candidate_count": (phase6 or {}).get("event_candidate_count"),
        "forecast_prediction_rows_evaluated": (phase6 or {}).get("forecast_prediction_rows_evaluated"),
        "forecast_combinations_evaluated": (phase6 or {}).get("forecast_combinations_evaluated"),
        "forecast_intervals_below_nominal_90_pct": (phase6 or {}).get("forecast_intervals_below_nominal_90_pct"),
        "forecast_intervals_below_80_pct": (phase6 or {}).get("forecast_intervals_below_80_pct"),
        "coordinate_status": (phase6 or {}).get("coordinate_status", "not_verified"),
        "phase_status": {
            "phase3": bool(phase3),
            "phase4": bool(phase4),
            "phase5": bool(phase5),
            "phase6": bool(phase6),
            "parquet_available": parquet_available,
        },
        "review_notes": [
            "Anomaly flags are statistical investigation signals, not health or regulatory alerts.",
            "Station coordinate references are unverified against the TSPCB station register.",
            "Forecast metrics describe retrospective test-period evaluation, not live forecasts.",
            "No candidate model has been promoted to production.",
        ],
        "message": (
            "Verified Phase 3–6 products are connected. Forecasts remain retrospective evaluation outputs; "
            "station coordinates and forecast interval coverage require review."
            if phase6 else "Run the Phase 2–6 data pipeline to generate verified products for the dashboard."
        ),
    }


def get_sources() -> list[dict[str, Any]]:
    phase3 = _safe_summary("phase3", "pipeline_summary.json")
    verified = bool(phase3 and int(phase3.get("source_files_verified", 0)) == 8)
    return [
        {
            "id": "opencity-hyderabad-2017-2023",
            "name": "OpenCity — Hyderabad Hourly AQI Resources",
            "category": "air_quality",
            "url": "https://data.opencity.in/dataset/hyderabad-hourly-air-quality-reports",
            "status": "verified" if verified else "pending_audit",
            "note": "2017–2023 hourly AQI remains a separate index dataset; it is not treated as PM2.5 concentration.",
        },
        {
            "id": "opencity-hyderabad-2024-2025",
            "name": "OpenCity — Hyderabad Station Pollutant Resources",
            "category": "air_quality",
            "url": "https://data.opencity.in/",
            "status": "verified" if verified else "candidate",
            "note": "Four station-specific 15-minute pollutant files are checksum-verified and curated separately.",
        },
        {
            "id": "open-meteo",
            "name": "Open-Meteo historical weather",
            "category": "meteorology",
            "url": "https://open-meteo.com/",
            "status": "candidate",
            "note": "No external weather enrichment is connected to the production data pipeline.",
        },
    ]


def get_stations() -> dict[str, Any]:
    try:
        summary_rows = _load_run_table("phase6", PHASE6_TABLES["stations"])
        registry = _read_geo_registry()
    except DataProductUnavailable as exc:
        phase3_ready = bool(_safe_summary("phase3", "pipeline_summary.json"))
        return {"status": "unavailable" if phase3_ready else "awaiting_audit", "stations": [], "message": str(exc)}
    except DataProductIntegrityError:
        raise
    registry_by_name = {str(item.get("station")): item for item in registry.get("stations", [])}
    stations: dict[str, dict[str, Any]] = {}
    for row in _to_records(summary_rows):
        name = str(row.get("station", ""))
        if not name:
            continue
        station = stations.setdefault(name, {"station": name, "station_id": row.get("station_id"), "pollutants": {}})
        pollutant = str(row.get("pollutant", "")).upper().replace(".", "")
        station["pollutants"][pollutant] = {
            "source_rows": row.get("source_rows"),
            "valid_count": row.get("valid_count"),
            "coverage_pct": row.get("coverage_pct"),
            "median_ug_m3": row.get("median_ug_m3"),
            "p75_ug_m3": row.get("p75_ug_m3"),
            "p95_ug_m3": row.get("p95_ug_m3"),
        }
    result = []
    for name in STATION_NAMES:
        row = stations.get(name)
        if not row:
            continue
        geo = registry_by_name.get(name, {})
        row.update({
            "latitude_reference_candidate": geo.get("latitude"),
            "longitude_reference_candidate": geo.get("longitude"),
            "coordinate_status": geo.get("coordinate_status", "unverified"),
            "coordinate_source_url": geo.get("coordinate_source_url"),
        })
        result.append(row)
    return {
        "status": "available" if result else "unavailable",
        "stations": result,
        "coordinate_warning": "Coordinates are external reference candidates and have not been verified against the TSPCB station register.",
        "message": "Station-level summaries describe the monitoring points only, not every surrounding neighbourhood.",
    }


def get_trends(station: str | None = None, pollutant: str = "pm25", grain: str = "day", limit: int = 180) -> dict[str, Any]:
    feature_map = {"pm25": "pm25_ug_m3", "pm10": "pm10_ug_m3"}
    if pollutant not in feature_map:
        raise ValueError("pollutant must be 'pm25' or 'pm10'.")
    if grain not in ("day", "month"):
        raise ValueError("grain must be 'day' or 'month'.")
    limit = max(1, min(int(limit), 500))
    try:
        frame = _read_parquet("pollutant")
    except DataProductUnavailable as exc:
        return {"status": "unavailable", "series": [], "message": str(exc), "unit": "µg/m³", "timezone": LOCAL_TIMEZONE}
    if station and station not in STATION_NAMES:
        raise ValueError("Unknown station name.")
    work = frame[["station_name", "timestamp_utc", feature_map[pollutant]]].copy()
    if station:
        work = work.loc[work["station_name"].eq(station)]
    work["timestamp_ist"] = pd.to_datetime(work["timestamp_utc"], utc=True, errors="coerce").dt.tz_convert(LOCAL_TIMEZONE)
    work["value"] = pd.to_numeric(work[feature_map[pollutant]], errors="coerce")
    work = work.dropna(subset=["timestamp_ist", "value"])
    work["period"] = work["timestamp_ist"].dt.strftime("%Y-%m-%d" if grain == "day" else "%Y-%m")
    grouped = work.groupby(["station_name", "period"], as_index=False).agg(
        mean_ug_m3=("value", "mean"), median_ug_m3=("value", "median"), observations=("value", "count")
    )
    series = []
    for name, group in grouped.groupby("station_name", sort=True):
        rows = group.sort_values("period").tail(limit)
        for record in rows.to_dict("records"):
            series.append({"station": name, "period": record["period"], "mean_ug_m3": record["mean_ug_m3"], "median_ug_m3": record["median_ug_m3"], "observations": int(record["observations"])})
    return {"status": "available", "pollutant": pollutant.upper().replace("PM", "PM"), "unit": "µg/m³", "timezone": LOCAL_TIMEZONE, "grain": grain, "series": series}


def get_analytics() -> dict[str, Any]:
    result: dict[str, Any] = {"status": "available", "monthly": [], "hourly": [], "historical_aqi_yearly": [], "quality": []}
    for key, filename in PHASE4_TABLES.items():
        try:
            frame = _load_phase4_table(filename)
        except DataProductUnavailable:
            result["status"] = "partial"
            continue
        result[key] = _to_records(frame)
    result["historical_aqi_note"] = "Historical AQI is an index series with unresolved source timezone; it is not PM2.5 concentration."
    return result


def get_hyperlocal() -> dict[str, Any]:
    result: dict[str, Any] = {"status": "available"}
    mapping = {
        "stations": "stations",
        "monthly_comparison": "monthly_comparison",
        "associations": "associations",
        "distances": "distances",
    }
    for key, table_key in mapping.items():
        try:
            result[key] = _to_records(_load_run_table("phase6", PHASE6_TABLES[table_key]))
        except DataProductUnavailable:
            result["status"] = "partial"
            result[key] = []
    result["coordinate_warning"] = "All station pins are unverified external reference candidates. No spatial interpolation or neighbourhood concentration estimate is provided."
    result["comparison_scope"] = "Comparisons include only station observations recorded at the same timestamp."
    return result


def get_events(station: str | None = None, pollutant: str | None = None, limit: int = 50, offset: int = 0) -> dict[str, Any]:
    limit = max(1, min(int(limit), 200))
    offset = max(0, int(offset))
    try:
        frame = _load_run_table("phase6", PHASE6_TABLES["events"])
    except DataProductUnavailable as exc:
        return {"status": "unavailable", "total": 0, "items": [], "message": str(exc)}
    if station:
        frame = frame.loc[frame["station_name"].astype(str).eq(station)]
    if pollutant:
        frame = frame.loc[frame["pollutant"].astype(str).str.upper().eq(pollutant.upper())]
    if "start_utc" in frame.columns:
        frame = frame.sort_values("start_utc", ascending=False)
    total = len(frame)
    return {
        "status": "available",
        "total": total,
        "limit": limit,
        "offset": offset,
        "items": _to_records(frame.iloc[offset: offset + limit]),
        "disclaimer": "Grouped statistical candidates for investigation only; not confirmed incidents, regulatory exceedances or health alerts.",
    }


def get_anomalies(station: str | None = None, pollutant: str | None = None, limit: int = 50, offset: int = 0) -> dict[str, Any]:
    limit = max(1, min(int(limit), 200))
    offset = max(0, int(offset))
    try:
        frame = _load_run_table("phase6", PHASE6_TABLES["anomalies"])
    except DataProductUnavailable as exc:
        return {"status": "unavailable", "total": 0, "items": [], "message": str(exc)}
    if station:
        frame = frame.loc[frame["station_name"].astype(str).eq(station)]
    if pollutant:
        frame = frame.loc[frame["pollutant"].astype(str).str.upper().eq(pollutant.upper())]
    if "timestamp_utc" in frame.columns:
        frame = frame.sort_values("timestamp_utc", ascending=False)
    total = len(frame)
    return {
        "status": "available", "total": total, "limit": limit, "offset": offset,
        "items": _to_records(frame.iloc[offset: offset + limit]),
        "disclaimer": "Anomaly flags indicate unusual measurements against a past-only station baseline; they do not establish source, cause or exposure.",
    }


def get_forecasts() -> dict[str, Any]:
    phase5 = _safe_summary("phase5", "phase5_summary.json")
    phase6 = _safe_summary("phase6", "phase6_summary.json")
    try:
        by_station = _load_run_table("phase6", PHASE6_TABLES["forecast_station_horizon"])
    except DataProductUnavailable:
        by_station = pd.DataFrame()
    try:
        by_month = _load_run_table("phase6", PHASE6_TABLES["forecast_monthly"])
    except DataProductUnavailable:
        by_month = pd.DataFrame()
    try:
        intervals = _load_run_table("phase6", PHASE6_TABLES["forecast_intervals"])
    except DataProductUnavailable:
        intervals = pd.DataFrame()
    return {
        "status": "available" if not by_station.empty else "unavailable",
        "phase5_summary": phase5,
        "phase6_summary": phase6,
        "by_station_horizon": _to_records(by_station),
        "by_month": _to_records(by_month),
        "interval_review": _to_records(intervals),
        "forecast_type": "retrospective_out_of_sample_test_evaluation",
        "production_predictions_available": False,
        "disclaimer": "These are retrospective test-set forecasts reconciled against recorded actual observations. They are not live predictions. No model has been promoted to production.",
    }


def get_methodology() -> dict[str, Any]:
    phase3 = _safe_summary("phase3", "pipeline_summary.json")
    phase4 = _safe_summary("phase4", "phase4_summary.json")
    phase5 = _safe_summary("phase5", "phase5_summary.json")
    phase6 = _safe_summary("phase6", "phase6_summary.json")
    source_manifest_path = PROJECT_ROOT / "data" / "source_manifest.csv"
    sources = pd.read_csv(source_manifest_path).to_dict("records") if source_manifest_path.is_file() else []
    return {
        "phase_summaries": {"phase3": phase3, "phase4": phase4, "phase5": phase5, "phase6": phase6},
        "source_files": sources,
        "separation_rules": [
            "Historical hourly AQI and modern 15-minute pollutant concentrations are separate data products.",
            "Original source CSVs are immutable and are checksum-verified by the engineering pipeline.",
            "Missing measurements remain missing; no imputation or forward-fill is performed.",
            "Modern source timestamps are retained in UTC and presented in Asia/Kolkata for local summaries.",
        ],
        "model_safeguards": [
            "Chronological 70/15/15 target-time split; no random row split.",
            "Persistence, rolling one-hour mean and previous-day seasonal-naive baselines are compared.",
            "No future weather or future pollutant observations are used as model features.",
            "Forecast interval coverage is reviewed per station and horizon; undercovered intervals are not cleared for operational use.",
            "No model is currently promoted to production.",
        ],
        "spatial_limitations": [
            "Station reference coordinates are unverified against the TSPCB station register.",
            "No spatial interpolation, citywide surface or neighbourhood-level estimate is generated.",
            "Same-time comparisons use only stations with measurements at the corresponding timestamp.",
        ],
    }


def get_models() -> dict[str, Any]:
    phase5 = _safe_summary("phase5", "phase5_summary.json")
    try:
        intervals = _load_run_table("phase6", PHASE6_TABLES["forecast_intervals"])
        performance = _load_run_table("phase6", PHASE6_TABLES["forecast_station_horizon"])
    except DataProductUnavailable:
        intervals = pd.DataFrame()
        performance = pd.DataFrame()
    return {
        "status": "available" if phase5 else "unavailable",
        "candidate_model": (phase5 or {}).get("candidate_model"),
        "candidate_models_trained": (phase5 or {}).get("candidate_models_trained"),
        "stations": (phase5 or {}).get("stations", list(STATION_NAMES)),
        "horizons": (phase5 or {}).get("horizons", ["1h", "3h", "6h", "12h", "24h"]),
        "test_skill_positive_station_horizons": (phase5 or {}).get("test_skill_positive_station_horizons"),
        "test_station_horizon_combinations": (phase5 or {}).get("test_station_horizon_combinations"),
        "prediction_interval_undercoverage_combinations": (phase5 or {}).get("prediction_interval_undercoverage_combinations"),
        "prediction_interval_material_undercoverage_combinations_below_80_pct": (phase5 or {}).get("prediction_interval_material_undercoverage_combinations_below_80_pct"),
        "stations_with_material_interval_undercoverage": (phase5 or {}).get("stations_with_material_interval_undercoverage", []),
        "models_promoted_to_production": (phase5 or {}).get("models_promoted_to_production", 0),
        "interval_review": _to_records(intervals),
        "station_horizon_performance": _to_records(performance),
        "status_note": "Candidate models only. No production model is approved; interval calibration concerns remain station/horizon-specific.",
    }


def get_report_text(phase: int) -> str:
    phase_map = {3: ("phase3", "PHASE3_DATA_ENGINEERING_REPORT.md"),
                 4: ("phase4", "PHASE4_EDA_REPORT.md"),
                 5: ("phase5", "PHASE5_FORECAST_REPORT.md"),
                 6: ("phase6", "PHASE6_INTELLIGENCE_REPORT.md")}
    if phase not in phase_map:
        raise ValueError("phase must be one of 3, 4, 5, or 6.")
    folder, filename = phase_map[phase]
    root = REPORTS / folder
    manifest = _read_json(root / f"{folder}_manifest.json")
    if folder == "phase3":
        manifest = _read_json(root / "pipeline_run_manifest.json")
    path = root / filename
    if not path.is_file():
        raise DataProductUnavailable(f"Phase {phase} report is not available yet.")
    if folder in ("phase5", "phase6") and manifest:
        run_id = str(manifest.get("run_id", ""))
        versioned = root / "runs" / run_id / filename
        if not versioned.is_file() or versioned.read_bytes() != path.read_bytes():
            raise DataProductIntegrityError(f"Latest Phase {phase} report does not match its versioned run.")
    return path.read_text(encoding="utf-8")
