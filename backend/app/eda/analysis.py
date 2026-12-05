from __future__ import annotations

import json
import math
import os
import platform
import shutil
from datetime import datetime, timezone
from itertools import combinations
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from app.data_pipeline.config import RAW_DIR
from app.data_pipeline.io_utils import file_hashes, write_csv_atomic, write_json_atomic
from app.eda.config import (
    EXPECTED_HISTORICAL_AQI_ROWS,
    EXPECTED_INTERVAL_MINUTES,
    EXPECTED_POLLUTANT_ROWS,
    EXPECTED_ROWS_PER_STATION,
    EXPECTED_SOURCE_FILE_COUNT,
    EXPECTED_STATIONS,
    FEATURES,
    HISTORICAL_PARQUET,
    LOCAL_TIMEZONE,
    MIN_CORRELATION_PAIRS,
    PHASE3_MANIFEST,
    PHASE3_SUMMARY,
    POLLUTANT_FEATURES,
    POLLUTANT_PARQUET,
    REPORT_DIR,
    TARGET_FEATURES,
    WEATHER_FEATURES,
)


class EDAError(RuntimeError):
    """Actionable Phase 4 validation or analysis error."""


def _finite_numeric(series: pd.Series) -> pd.Series:
    values = pd.to_numeric(series, errors="coerce")
    return values.replace([np.inf, -np.inf], np.nan)


def _load_json(path: Path) -> dict[str, Any]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise EDAError(f"Required Phase 3 file is missing: {path}") from exc
    except (json.JSONDecodeError, OSError) as exc:
        raise EDAError(f"Could not read Phase 3 metadata {path.name}: {exc}") from exc
    if not isinstance(payload, dict):
        raise EDAError(f"Expected a JSON object in {path}")
    return payload


def verify_phase3_artifacts() -> dict[str, Any]:
    """Fail closed unless Phase 3 outputs and all original CSVs match the run manifest."""
    if not POLLUTANT_PARQUET.is_file() or not HISTORICAL_PARQUET.is_file():
        raise EDAError(
            "Phase 3 Parquet datasets are missing. Run RUN_PHASE3.bat first, or use RUN_PHASE4.bat "
            "which executes the Phase 3 build before Phase 4."
        )

    summary = _load_json(PHASE3_SUMMARY)
    manifest = _load_json(PHASE3_MANIFEST)
    embedded_summary = manifest.get("summary", {})
    if summary.get("raw_files_modified") is not False or embedded_summary.get("raw_files_modified") is not False:
        raise EDAError("Phase 3 manifest does not certify that the original raw CSV files remained unchanged.")

    expected_metrics = {
        "source_files_verified": EXPECTED_SOURCE_FILE_COUNT,
        "historical_aqi_observations": EXPECTED_HISTORICAL_AQI_ROWS,
        "pollutant_observations": EXPECTED_POLLUTANT_ROWS,
    }
    for key, expected in expected_metrics.items():
        actual = summary.get(key)
        if actual != expected or embedded_summary.get(key) != expected:
            raise EDAError(
                f"Phase 3 manifest mismatch for {key}: expected {expected}, "
                f"pipeline_summary={actual}, run_manifest={embedded_summary.get(key)}. "
                "Re-run Phase 3 with the original eight CSV files."
            )

    source_records = manifest.get("source_files")
    if not isinstance(source_records, list) or len(source_records) != EXPECTED_SOURCE_FILE_COUNT:
        raise EDAError("Phase 3 run manifest does not contain the expected eight source-file records.")

    verified_sources: list[dict[str, Any]] = []
    for record in source_records:
        name = record.get("source_file")
        if not name:
            raise EDAError("Phase 3 run manifest contains a source record without source_file.")
        path = RAW_DIR / name
        if not path.is_file():
            raise EDAError(f"Original source file is missing: data/raw/opencity/{name}")
        current = file_hashes(path)
        for hash_key in ("sha256", "md5", "size_bytes"):
            if current.get(hash_key) != record.get(hash_key):
                raise EDAError(
                    f"Original CSV integrity check failed for {name} ({hash_key}). "
                    "Restore the exact original file; do not edit or re-save it."
                )
        verified_sources.append({"source_file": name, **current})

    output_records = manifest.get("outputs", {})
    if not isinstance(output_records, dict):
        raise EDAError("Phase 3 run manifest has an invalid outputs section.")
    expected_outputs = (POLLUTANT_PARQUET, HISTORICAL_PARQUET)
    for output_path in expected_outputs:
        matching_record = next(
            (value for key, value in output_records.items() if str(key).replace("\\", "/").rsplit("/", 1)[-1] == output_path.name),
            None,
        )
        if matching_record is None:
            raise EDAError(f"Phase 3 manifest does not record {output_path.name}.")
        current = file_hashes(output_path)
        for hash_key in ("sha256", "md5", "size_bytes"):
            if current.get(hash_key) != matching_record.get(hash_key):
                raise EDAError(
                    f"Phase 3 Parquet integrity check failed for {output_path.name}. "
                    "Re-run Phase 3 to regenerate curated datasets."
                )

    return {
        "phase3_run_id": manifest.get("run_id"),
        "phase3_status": summary.get("status"),
        "source_files_verified": len(verified_sources),
        "historical_rows": summary.get("historical_aqi_observations"),
        "pollutant_rows": summary.get("pollutant_observations"),
        "source_files": verified_sources,
        "pollutant_parquet": file_hashes(POLLUTANT_PARQUET),
        "historical_parquet": file_hashes(HISTORICAL_PARQUET),
    }


def load_phase3_frames() -> tuple[pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    """Load and validate Phase 3 Parquet products without changing them."""
    provenance = verify_phase3_artifacts()
    try:
        pollutant = pd.read_parquet(POLLUTANT_PARQUET, engine="pyarrow")
        historical = pd.read_parquet(HISTORICAL_PARQUET, engine="pyarrow")
    except ImportError as exc:
        raise EDAError("PyArrow is required to read Phase 3 Parquet datasets. Run RUN_PHASE4.bat.") from exc
    except Exception as exc:
        raise EDAError(f"Could not read Phase 3 Parquet datasets: {type(exc).__name__}: {exc}") from exc

    validate_pollutant_frame(pollutant, strict_source=True)
    if len(historical) != EXPECTED_HISTORICAL_AQI_ROWS:
        raise EDAError(
            f"Historical AQI Parquet has {len(historical):,} rows; expected "
            f"{EXPECTED_HISTORICAL_AQI_ROWS:,}. Re-run Phase 3."
        )
    required_historical = {"station_name", "timestamp", "aqi"}
    missing = required_historical.difference(historical.columns)
    if missing:
        raise EDAError(f"Historical AQI Parquet is missing required fields: {sorted(missing)}")
    if historical["timestamp"].isna().any() or historical["aqi"].isna().any():
        raise EDAError("Historical AQI Parquet contains missing timestamps or AQI values.")
    return pollutant, historical, provenance


def validate_pollutant_frame(frame: pd.DataFrame, strict_source: bool = False) -> pd.DataFrame:
    required = {"station_name", "station_id", "timestamp_utc", *TARGET_FEATURES}
    missing = required.difference(frame.columns)
    if missing:
        raise EDAError(f"Pollutant dataset is missing required fields: {sorted(missing)}")
    if frame.empty:
        raise EDAError("Pollutant dataset is empty.")

    # Phase 3 already emits UTC-aware datetimes and float measurements. Avoid copying
    # the full 280k x 46 frame unless a conversion is genuinely required.
    timestamp_values = pd.to_datetime(frame["timestamp_utc"], utc=True, errors="coerce", format="mixed")
    if timestamp_values.isna().any():
        raise EDAError("Pollutant dataset contains invalid timestamps. Re-run Phase 3 and inspect quarantine.")
    if timestamp_values.equals(frame["timestamp_utc"]):
        out = frame
    else:
        out = frame.copy()
        out["timestamp_utc"] = timestamp_values
    if out["station_name"].isna().any() or out["station_name"].astype(str).str.strip().eq("").any():
        raise EDAError("Pollutant dataset contains blank station names.")
    if out.duplicated(["station_id", "timestamp_utc"]).any():
        raise EDAError("Duplicate station/timestamp keys found in Phase 3 pollutant dataset.")

    stations = tuple(sorted(out["station_name"].astype(str).unique()))
    if strict_source and stations != tuple(sorted(EXPECTED_STATIONS)):
        raise EDAError(f"Unexpected station set in Phase 3 Parquet: {stations!r}")

    grid_by_station: dict[str, pd.DatetimeIndex] = {}
    for station, group in out.groupby("station_name", sort=True):
        times = pd.DatetimeIndex(group["timestamp_utc"].sort_values().unique())
        if len(times) < 2:
            raise EDAError(f"Station {station} has fewer than two timestamps.")
        deltas = times.to_series().diff().dropna()
        if not deltas.eq(pd.Timedelta(minutes=EXPECTED_INTERVAL_MINUTES)).all():
            raise EDAError(f"Station {station} does not have a continuous 15-minute source grid.")
        grid_by_station[str(station)] = times
        # Numeric conversions are performed lazily by statistics/correlation helpers.
        # The curated Phase 3 product already stores these fields as nullable floats.

    if strict_source:
        if len(out) != EXPECTED_POLLUTANT_ROWS:
            raise EDAError(
                f"Pollutant Parquet contains {len(out):,} rows; expected {EXPECTED_POLLUTANT_ROWS:,}."
            )
        for station, group in out.groupby("station_name"):
            if len(group) != EXPECTED_ROWS_PER_STATION:
                raise EDAError(
                    f"Station {station} has {len(group):,} rows; expected {EXPECTED_ROWS_PER_STATION:,}."
                )
        reference = next(iter(grid_by_station.values()))
        if not all(times.equals(reference) for times in grid_by_station.values()):
            raise EDAError("The four stations no longer share identical 15-minute timestamp grids.")
    return out


def _summary_stats(values: pd.Series) -> dict[str, Any]:
    x = _finite_numeric(values).dropna()
    n = int(len(x))
    if n == 0:
        return {
            "valid_count": 0, "mean": None, "std": None, "min": None, "p01": None,
            "p05": None, "p25": None, "median": None, "p75": None, "p95": None,
            "p99": None, "max": None, "skewness": None,
        }
    quantiles = x.quantile([0.01, 0.05, 0.25, 0.50, 0.75, 0.95, 0.99])
    return {
        "valid_count": n,
        "mean": float(x.mean()),
        "std": float(x.std(ddof=1)) if n > 1 else None,
        "min": float(x.min()),
        "p01": float(quantiles.loc[0.01]),
        "p05": float(quantiles.loc[0.05]),
        "p25": float(quantiles.loc[0.25]),
        "median": float(quantiles.loc[0.50]),
        "p75": float(quantiles.loc[0.75]),
        "p95": float(quantiles.loc[0.95]),
        "p99": float(quantiles.loc[0.99]),
        "max": float(x.max()),
        "skewness": float(x.skew()) if n > 2 and x.nunique() > 1 else None,
    }


def descriptive_statistics(pollutant: pd.DataFrame) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    available_features = [name for name in FEATURES if name in pollutant.columns]
    for station, group in pollutant.groupby("station_name", sort=True):
        total = len(group)
        for feature in available_features:
            stats = _summary_stats(group[feature])
            count = stats.pop("valid_count")
            rows.append({
                "station": station,
                "feature": feature,
                "description": FEATURES[feature]["description"],
                "unit": FEATURES[feature]["unit"],
                "total_slots": total,
                "valid_count": count,
                "missing_count": total - count,
                "coverage_pct": round(count / total * 100, 4) if total else 0.0,
                **stats,
            })
    return pd.DataFrame(rows)


def _add_local_time_columns(pollutant: pd.DataFrame) -> pd.DataFrame:
    temporal_columns = ["station_name", "timestamp_utc", *TARGET_FEATURES]
    temporal_columns.extend(
        column for column in ("air_temperature_c", "relative_humidity_pct", "wind_speed_m_s", "rainfall_mm")
        if column in pollutant.columns
    )
    work = pollutant.loc[:, temporal_columns].copy()
    utc = pd.to_datetime(work["timestamp_utc"], utc=True)
    local = utc.dt.tz_convert(LOCAL_TIMEZONE)
    work["timestamp_ist"] = local
    work["local_date"] = local.dt.strftime("%Y-%m-%d")
    work["local_year_month"] = local.dt.strftime("%Y-%m")
    work["local_month_number"] = local.dt.month.astype("int8")
    work["local_hour"] = local.dt.hour.astype("int8")
    work["local_day_of_week_number"] = local.dt.dayofweek.astype("int8")
    work["local_day_of_week"] = local.dt.day_name()
    work["is_weekend"] = work["local_day_of_week_number"] >= 5
    return work


def _expected_local_grid(pollutant: pd.DataFrame) -> pd.DataFrame:
    timestamps = pd.DatetimeIndex(pollutant["timestamp_utc"].drop_duplicates().sort_values())
    if len(timestamps) < 2:
        raise EDAError("Not enough unique timestamps to calculate expected source slots.")
    full_grid = pd.date_range(timestamps.min(), timestamps.max(), freq="15min", tz="UTC")
    if len(full_grid) != len(timestamps) or not full_grid.equals(timestamps):
        raise EDAError("Expected source timestamp grid is not a complete 15-minute UTC sequence.")
    local = full_grid.tz_convert(LOCAL_TIMEZONE)
    return pd.DataFrame({
        "local_date": local.strftime("%Y-%m-%d"),
        "local_year_month": local.strftime("%Y-%m"),
        "local_month_number": local.month.astype("int8"),
        "local_hour": local.hour.astype("int8"),
        "local_day_of_week_number": local.dayofweek.astype("int8"),
        "is_weekend": local.dayofweek >= 5,
    })


def _coverage_from_counts(valid_count: pd.Series, expected: pd.Series) -> pd.Series:
    return (valid_count / expected.replace(0, np.nan) * 100).round(3)


def temporal_summaries(pollutant: pd.DataFrame) -> dict[str, pd.DataFrame]:
    work = _add_local_time_columns(pollutant)
    grid = _expected_local_grid(work)

    daily_expected = grid.groupby("local_date", as_index=False).size().rename(columns={"size": "expected_slots"})
    daily_aggregations = {
        "source_records": ("timestamp_utc", "size"),
        "pm25_valid_count": ("pm25_ug_m3", "count"),
        "pm25_mean_ug_m3": ("pm25_ug_m3", "mean"),
        "pm25_median_ug_m3": ("pm25_ug_m3", "median"),
        "pm10_valid_count": ("pm10_ug_m3", "count"),
        "pm10_mean_ug_m3": ("pm10_ug_m3", "mean"),
        "pm10_median_ug_m3": ("pm10_ug_m3", "median"),
    }
    optional_daily_columns = {
        "air_temperature_c": "temperature_mean_c",
        "relative_humidity_pct": "relative_humidity_mean_pct",
        "wind_speed_m_s": "wind_speed_mean_m_s",
        "rainfall_mm": "rainfall_mean_mm",
    }
    for source_column, output_column in optional_daily_columns.items():
        if source_column in work.columns:
            daily_aggregations[output_column] = (source_column, "mean")
    daily = work.groupby(["station_name", "local_date"], as_index=False).agg(**daily_aggregations)
    daily = daily.merge(daily_expected, on="local_date", how="left", validate="many_to_one")
    daily["pm25_coverage_pct"] = _coverage_from_counts(daily["pm25_valid_count"], daily["expected_slots"])
    daily["pm10_coverage_pct"] = _coverage_from_counts(daily["pm10_valid_count"], daily["expected_slots"])

    def profile(
        keys: list[str], expected_keys: list[str], output_name: str,
        source_work: pd.DataFrame | None = None, source_grid: pd.DataFrame | None = None,
    ) -> pd.DataFrame:
        source_work = work if source_work is None else source_work
        source_grid = grid if source_grid is None else source_grid
        grouped = source_work.groupby(["station_name", *keys], as_index=False).agg(
            source_records=("timestamp_utc", "size"),
            pm25_valid_count=("pm25_ug_m3", "count"),
            pm25_mean_ug_m3=("pm25_ug_m3", "mean"),
            pm25_median_ug_m3=("pm25_ug_m3", "median"),
            pm10_valid_count=("pm10_ug_m3", "count"),
            pm10_mean_ug_m3=("pm10_ug_m3", "mean"),
            pm10_median_ug_m3=("pm10_ug_m3", "median"),
        )
        expected = source_grid.groupby(expected_keys, as_index=False).size().rename(columns={"size": "expected_slots"})
        grouped = grouped.merge(expected, on=expected_keys, how="left", validate="many_to_one")
        grouped["pm25_coverage_pct"] = _coverage_from_counts(grouped["pm25_valid_count"], grouped["expected_slots"])
        grouped["pm10_coverage_pct"] = _coverage_from_counts(grouped["pm10_valid_count"], grouped["expected_slots"])
        return grouped

    hourly = profile(["local_hour"], ["local_hour"], "hourly")
    weekday = profile(["local_day_of_week_number", "local_day_of_week", "is_weekend"],
                      ["local_day_of_week_number", "is_weekend"], "weekday")
    monthly = profile(["local_year_month"], ["local_year_month"], "monthly")
    monthly_start = pd.to_datetime(monthly["local_year_month"] + "-01", errors="coerce")
    monthly["calendar_expected_slots"] = monthly_start.dt.days_in_month.astype("int64") * 96
    monthly["is_partial_calendar_month"] = monthly["expected_slots"] < monthly["calendar_expected_slots"]
    complete_months = set(monthly.loc[~monthly["is_partial_calendar_month"], "local_year_month"].tolist())
    complete_work = work.loc[work["local_year_month"].isin(complete_months)]
    complete_grid = grid.loc[grid["local_year_month"].isin(complete_months)]
    month_of_year = profile(
        ["local_month_number"], ["local_month_number"], "month_of_year",
        source_work=complete_work, source_grid=complete_grid,
    )
    complete_month_counts = (
        monthly.loc[~monthly["is_partial_calendar_month"]]
        .assign(local_month_number=lambda frame: pd.to_datetime(frame["local_year_month"] + "-01").dt.month)
        .groupby(["station_name", "local_month_number"])["local_year_month"].nunique()
    )
    month_of_year["complete_months_included"] = [
        int(complete_month_counts.get((row.station_name, row.local_month_number), 0))
        for row in month_of_year.itertuples(index=False)
    ]
    weekend = profile(["is_weekend"], ["is_weekend"], "weekend")

    daily = daily.sort_values(["station_name", "local_date"]).reset_index(drop=True)
    hourly = hourly.sort_values(["station_name", "local_hour"]).reset_index(drop=True)
    weekday = weekday.sort_values(["station_name", "local_day_of_week_number"]).reset_index(drop=True)
    monthly = monthly.sort_values(["station_name", "local_year_month"]).reset_index(drop=True)
    month_of_year = month_of_year.sort_values(["station_name", "local_month_number"]).reset_index(drop=True)
    weekend = weekend.sort_values(["station_name", "is_weekend"]).reset_index(drop=True)

    return {
        "daily": daily,
        "hour_of_day": hourly,
        "day_of_week": weekday,
        "monthly": monthly,
        "month_of_year": month_of_year,
        "weekday_weekend": weekend,
    }


def _correlation_values(left: pd.Series, right: pd.Series, minimum_n: int = MIN_CORRELATION_PAIRS) -> tuple[int, float | None, float | None]:
    pair = pd.DataFrame({"left": _finite_numeric(left), "right": _finite_numeric(right)}).dropna()
    n = len(pair)
    if n < minimum_n or pair["left"].nunique() < 2 or pair["right"].nunique() < 2:
        return n, None, None
    pearson = pair["left"].corr(pair["right"], method="pearson")
    spearman = pair["left"].corr(pair["right"], method="spearman")
    return n, (float(pearson) if pd.notna(pearson) else None), (float(spearman) if pd.notna(spearman) else None)


def pollutant_correlations(pollutant: pd.DataFrame) -> pd.DataFrame:
    available = [
        feature for feature in POLLUTANT_FEATURES
        if feature in pollutant.columns and _finite_numeric(pollutant[feature]).count() >= MIN_CORRELATION_PAIRS
    ]
    rows: list[dict[str, Any]] = []
    correlation_columns = ["station_name", *available]
    for station, group in pollutant.loc[:, correlation_columns].groupby("station_name", sort=True):
        for feature_a, feature_b in combinations(available, 2):
            n, pearson, spearman = _correlation_values(group[feature_a], group[feature_b])
            rows.append({
                "station": station, "feature_a": feature_a, "feature_a_unit": FEATURES[feature_a]["unit"],
                "feature_b": feature_b, "feature_b_unit": FEATURES[feature_b]["unit"],
                "paired_valid_count": n, "pearson_r": pearson, "spearman_rho": spearman,
            })
    return pd.DataFrame(rows)


def weather_relationships(pollutant: pd.DataFrame) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    candidates = [
        feature for feature in WEATHER_FEATURES
        if feature in pollutant.columns and _finite_numeric(pollutant[feature]).count() >= MIN_CORRELATION_PAIRS
    ]
    correlation_columns = ["station_name", *TARGET_FEATURES, *candidates]
    for station, group in pollutant.loc[:, list(dict.fromkeys(correlation_columns))].groupby("station_name", sort=True):
        predictors: list[tuple[str, pd.Series, str, str]] = []
        for feature in candidates:
            values = _finite_numeric(group[feature])
            if feature == "wind_direction_deg":
                radians = np.deg2rad(values)
                predictors.append(("wind_direction_sin", np.sin(radians), "unitless", "circular sine transform of degrees"))
                predictors.append(("wind_direction_cos", np.cos(radians), "unitless", "circular cosine transform of degrees"))
            else:
                predictors.append((feature, values, FEATURES[feature]["unit"], "source value; no lag applied"))
        for target in TARGET_FEATURES:
            if target not in group:
                continue
            for feature, values, unit, method in predictors:
                n, pearson, spearman = _correlation_values(group[target], values)
                rows.append({
                    "station": station, "target": target, "target_unit": FEATURES[target]["unit"],
                    "weather_feature": feature, "weather_unit": unit,
                    "paired_valid_count": n, "pearson_r": pearson, "spearman_rho": spearman,
                    "transform_or_method": method,
                })
    return pd.DataFrame(rows)


def station_pair_comovement(pollutant: pd.DataFrame) -> pd.DataFrame:
    """Same-timestamp cross-station association; this is not measurement agreement."""
    rows: list[dict[str, Any]] = []
    stations = sorted(pollutant["station_name"].astype(str).unique())
    for target in TARGET_FEATURES:
        wide = pollutant.pivot(index="timestamp_utc", columns="station_name", values=target)
        for station_a, station_b in combinations(stations, 2):
            n, pearson, spearman = _correlation_values(wide[station_a], wide[station_b])
            paired = pd.DataFrame({"a": wide[station_a], "b": wide[station_b]}).dropna()
            difference = paired["a"] - paired["b"]
            rows.append({
                "pollutant": target, "station_a": station_a, "station_b": station_b,
                "same_timestamp_pairs": n, "pearson_co_movement_r": pearson,
                "spearman_co_movement_rho": spearman,
                "mean_difference_a_minus_b": float(difference.mean()) if len(difference) else None,
                "median_absolute_difference": float(difference.abs().median()) if len(difference) else None,
                "interpretation": "spatial co-movement only; not sensor agreement or causal evidence",
            })
    return pd.DataFrame(rows)


def feature_missingness(pollutant: pd.DataFrame) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for station, group in pollutant.groupby("station_name", sort=True):
        total = len(group)
        for feature in FEATURES:
            if feature not in group.columns:
                continue
            valid = int(_finite_numeric(group[feature]).notna().sum())
            rows.append({
                "station": station, "feature": feature, "unit": FEATURES[feature]["unit"],
                "expected_slots": total, "valid_count": valid, "missing_count": total - valid,
                "missing_pct": round((total - valid) / total * 100, 4) if total else None,
            })
    return pd.DataFrame(rows)


def quality_flag_summary(pollutant: pd.DataFrame) -> pd.DataFrame:
    flag_columns = [
        "pm25_upper_tail_review", "pm10_upper_tail_review", "pm25_gt_pm10_review",
        "pm25_negative_review", "pm10_negative_review", "is_duplicate_timestamp",
        "pm25_missing", "pm10_missing",
    ]
    rows: list[dict[str, Any]] = []
    for station, group in pollutant.groupby("station_name", sort=True):
        for flag in flag_columns:
            if flag in group.columns:
                count = int(group[flag].fillna(False).astype(bool).sum())
                rows.append({
                    "station": station, "quality_flag": flag, "flagged_rows": count,
                    "total_rows": len(group), "flagged_pct": round(count / len(group) * 100, 4),
                    "handling": "review only; no row deleted or value changed by Phase 4",
                })
    return pd.DataFrame(rows)


def sensor_resolution_summary(pollutant: pd.DataFrame) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for station, group in pollutant.groupby("station_name", sort=True):
        ordered = group.sort_values("timestamp_utc")
        for feature in TARGET_FEATURES:
            values = _finite_numeric(ordered[feature])
            valid = values.dropna()
            adjacent_left = values.iloc[:-1].reset_index(drop=True)
            adjacent_right = values.iloc[1:].reset_index(drop=True)
            comparable = adjacent_left.notna() & adjacent_right.notna()
            integer_pct = float((valid.mod(1).eq(0)).mean() * 100) if len(valid) else None
            repeat_pct = float((adjacent_left[comparable].to_numpy() == adjacent_right[comparable].to_numpy()).mean() * 100) if comparable.any() else None
            rows.append({
                "station": station, "feature": feature, "valid_measurements": len(valid),
                "integer_value_pct": round(integer_pct, 3) if integer_pct is not None else None,
                "adjacent_repeat_pct": round(repeat_pct, 3) if repeat_pct is not None else None,
                "interpretation": "measurement-resolution diagnostic only; repeated values are not automatically errors",
            })
    return pd.DataFrame(rows)


def historical_aqi_summaries(historical: pd.DataFrame) -> dict[str, pd.DataFrame]:
    required = {"station_name", "timestamp", "aqi"}
    missing = required.difference(historical.columns)
    if missing:
        raise EDAError(f"Historical AQI dataset is missing fields: {sorted(missing)}")
    if historical.empty or historical["timestamp"].isna().any() or historical["aqi"].isna().any():
        raise EDAError("Historical AQI dataset is empty or contains missing timestamps/AQI values.")
    work = historical.copy()
    work["timestamp"] = pd.to_datetime(work["timestamp"], errors="coerce")
    if work["timestamp"].isna().any():
        raise EDAError("Historical AQI dataset contains invalid reconstructed timestamps.")
    work["year"] = work["timestamp"].dt.year.astype(int)
    work["month"] = work["timestamp"].dt.month.astype(int)
    work["hour"] = work["timestamp"].dt.hour.astype(int)
    work["aqi"] = _finite_numeric(work["aqi"])

    overall_rows = []
    for station, group in work.groupby("station_name", sort=True):
        stats = _summary_stats(group["aqi"])
        overall_rows.append({"station": station, "timezone_status": "unresolved_source_timezone", **stats})
    yearly = work.groupby(["station_name", "year"], as_index=False).agg(
        observations=("aqi", "count"), aqi_mean=("aqi", "mean"), aqi_median=("aqi", "median"),
        aqi_min=("aqi", "min"), aqi_max=("aqi", "max"),
    )
    monthly = work.groupby(["station_name", "year", "month"], as_index=False).agg(
        observations=("aqi", "count"), aqi_mean=("aqi", "mean"), aqi_median=("aqi", "median"),
    )
    hourly = work.groupby(["station_name", "hour"], as_index=False).agg(
        observations=("aqi", "count"), aqi_mean=("aqi", "mean"), aqi_median=("aqi", "median"),
    )
    return {
        "overall": pd.DataFrame(overall_rows),
        "yearly": yearly,
        "monthly": monthly,
        "hour_of_day": hourly,
        "source_frame": work,
    }


def _write_all_outputs(
    pollutant: pd.DataFrame,
    historical: pd.DataFrame,
    output_dir: Path,
    provenance: dict[str, Any],
) -> dict[str, Any]:
    output_dir.mkdir(parents=True, exist_ok=True)
    chart_dir = output_dir / "charts"
    chart_dir.mkdir(parents=True, exist_ok=True)

    desc = descriptive_statistics(pollutant)
    temporal = temporal_summaries(pollutant)
    pollutant_corr = pollutant_correlations(pollutant)
    weather_corr = weather_relationships(pollutant)
    station_pairs = station_pair_comovement(pollutant)
    missingness = feature_missingness(pollutant)
    quality = quality_flag_summary(pollutant)
    resolution = sensor_resolution_summary(pollutant)
    station_comparison = desc.loc[desc["feature"].isin(TARGET_FEATURES)].copy()
    historical_summaries = historical_aqi_summaries(historical)

    output_frames = {
        "pollutant_descriptive_statistics.csv": desc,
        "station_comparison_pm25_pm10.csv": station_comparison,
        "sensor_resolution_review.csv": resolution,
        "daily_pollutant_summary_ist.csv": temporal["daily"],
        "hour_of_day_profile_ist.csv": temporal["hour_of_day"],
        "day_of_week_profile_ist.csv": temporal["day_of_week"],
        "monthly_pollutant_summary_ist.csv": temporal["monthly"],
        "month_of_year_profile_ist.csv": temporal["month_of_year"],
        "weekday_weekend_comparison_ist.csv": temporal["weekday_weekend"],
        "pollutant_correlations_by_station.csv": pollutant_corr,
        "weather_relationships_by_station.csv": weather_corr,
        "cross_station_same_timestamp_associations.csv": station_pairs,
        "feature_missingness_by_station.csv": missingness,
        "quality_flag_summary.csv": quality,
        "historical_aqi_overall_summary.csv": historical_summaries["overall"],
        "historical_aqi_yearly_summary.csv": historical_summaries["yearly"],
        "historical_aqi_monthly_summary.csv": historical_summaries["monthly"],
        "historical_aqi_hour_of_day_profile.csv": historical_summaries["hour_of_day"],
    }
    for name, frame in output_frames.items():
        write_csv_atomic(frame, output_dir / name)

    from app.eda.plots import generate_all_charts
    chart_files = generate_all_charts(
        pollutant=pollutant,
        historical=historical_summaries["source_frame"],
        temporal=temporal,
        weather_corr=weather_corr,
        missingness=missingness,
        output_dir=chart_dir,
    )

    summary = {
        "phase": "phase4_exploratory_data_analysis",
        "status": "completed_with_review_flags",
        "run_id": datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ"),
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "phase3_run_id": provenance.get("phase3_run_id"),
        "source_files_verified": provenance.get("source_files_verified"),
        "historical_aqi_observations_analysed": int(len(historical)),
        "pollutant_observations_analysed": int(len(pollutant)),
        "station_count": int(pollutant["station_name"].nunique()),
        "stations": sorted(pollutant["station_name"].astype(str).unique().tolist()),
        "pm25_valid_observations": int(_finite_numeric(pollutant["pm25_ug_m3"]).notna().sum()),
        "pm10_valid_observations": int(_finite_numeric(pollutant["pm10_ug_m3"]).notna().sum()),
        "source_interval_minutes": EXPECTED_INTERVAL_MINUTES,
        "local_reporting_timezone": LOCAL_TIMEZONE,
        "source_timestamp_timezone": "UTC, explicit offset retained in Phase 3",
        "historical_aqi_timezone": "unresolved; not converted",
        "missing_values_imputed": False,
        "resampling_performed": False,
        "historical_aqi_merged_with_pollutants": False,
        "causal_claims_made": False,
        "models_trained": False,
        "coordinates_inferred": False,
        "outputs": sorted(list(output_frames.keys()) + [f"charts/{name}" for name in chart_files]),
    }
    write_json_atomic(output_dir / "phase4_summary.json", summary)

    report = _build_markdown_report(
        summary=summary,
        desc=desc,
        daily=temporal["daily"],
        monthly=temporal["monthly"],
        weather_corr=weather_corr,
        missingness=missingness,
        quality=quality,
        historical_overall=historical_summaries["overall"],
        chart_files=chart_files,
    )
    (output_dir / "PHASE4_EDA_REPORT.md").write_text(report, encoding="utf-8")

    output_hashes: dict[str, Any] = {}
    for path in sorted(output_dir.rglob("*")):
        if path.is_file() and path.name != "phase4_manifest.json":
            output_hashes[str(path.relative_to(output_dir)).replace("\\", "/")] = file_hashes(path)
    manifest = {
        "summary": summary,
        "phase3_provenance": provenance,
        "runtime": {"python": platform.python_version(), "pandas": pd.__version__, "numpy": np.__version__},
        "output_hashes": output_hashes,
    }
    write_json_atomic(output_dir / "phase4_manifest.json", manifest)
    return summary



def _markdown_table(frame: pd.DataFrame, float_digits: int = 3) -> str:
    if frame.empty:
        return "No rows available."
    headers = [str(column) for column in frame.columns]
    def render(value: Any) -> str:
        if pd.isna(value):
            return "—"
        if isinstance(value, (float, np.floating)):
            return f"{float(value):.{float_digits}f}"
        return str(value).replace("|", "\\|").replace("\n", " ")
    rows = [[render(value) for value in row] for row in frame.itertuples(index=False, name=None)]
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join(["---"] * len(headers)) + " |"]
    lines.extend("| " + " | ".join(row) + " |" for row in rows)
    return "\n".join(lines)

def _build_markdown_report(
    summary: dict[str, Any],
    desc: pd.DataFrame,
    daily: pd.DataFrame,
    monthly: pd.DataFrame,
    weather_corr: pd.DataFrame,
    missingness: pd.DataFrame,
    quality: pd.DataFrame,
    historical_overall: pd.DataFrame,
    chart_files: list[str],
) -> str:
    key_rows = desc.loc[desc["feature"].isin(TARGET_FEATURES),
                        ["station", "feature", "valid_count", "coverage_pct", "mean", "median", "p95", "p99", "max"]]
    key_table = _markdown_table(key_rows) if not key_rows.empty else "No valid PM summary available."
    hist_table = _markdown_table(historical_overall)
    station_months = monthly.groupby("station_name")["local_year_month"].nunique().to_dict() if not monthly.empty else {}
    missing_top = missingness.loc[missingness["feature"].isin(TARGET_FEATURES)].sort_values(
        ["station", "feature"]
    )[["station", "feature", "valid_count", "missing_count", "missing_pct"]]
    missing_table = _markdown_table(missing_top) if not missing_top.empty else "No missingness records."
    corr_rows = weather_corr.loc[weather_corr["target"].eq("pm25_ug_m3")].copy() if not weather_corr.empty else pd.DataFrame()
    if not corr_rows.empty:
        corr_rows = corr_rows.sort_values(["station", "spearman_rho"], key=lambda col: col.abs() if col.name == "spearman_rho" else col, ascending=[True, False])
        corr_rows = corr_rows.groupby("station", as_index=False).head(3)[["station", "weather_feature", "paired_valid_count", "spearman_rho"]]
        corr_table = _markdown_table(corr_rows)
    else:
        corr_table = "Insufficient paired observations for weather correlations."
    chart_list = "\n".join(f"- `charts/{name}`" for name in chart_files)
    quality_flags = int(quality.loc[~quality["quality_flag"].isin(["pm25_missing", "pm10_missing"]), "flagged_rows"].sum()) if not quality.empty else 0
    daily_count = daily["local_date"].nunique() if not daily.empty else 0
    return f"""# AtmosIQ — Phase 4 Exploratory Data Analysis Report

**Status:** `{summary['status']}`  
**Run ID:** `{summary['run_id']}`  
**Generated (UTC):** {summary['generated_utc']}  
**Phase 3 source run:** `{summary['phase3_run_id']}`

## Executive summary

- Pollutant observations analysed: **{summary['pollutant_observations_analysed']:,}**.
- Historical AQI observations analysed separately: **{summary['historical_aqi_observations_analysed']:,}**.
- Monitoring stations: **{summary['station_count']}**.
- Valid PM2.5 values: **{summary['pm25_valid_observations']:,}**.
- Valid PM10 values: **{summary['pm10_valid_observations']:,}**.
- Source frequency: **15 minutes**; local temporal summaries use **{LOCAL_TIMEZONE}**.
- Daily local dates represented: **{daily_count}**; monthly series counts by station: `{station_months}`.
- No imputation, forecasting, model training, cross-family merge or causal inference was performed.

## PM2.5 and PM10 descriptive statistics

The values below summarise each station independently. Concentration units are inherited unchanged from the Phase 3 source dictionary.

{key_table}

## Temporal analysis

- Daily mean and median summaries include valid observation counts and coverage against the expected 15-minute grid. Partial local boundary days use the number of source slots actually falling within that local day as the denominator.
- Hour-of-day, day-of-week, month and weekday/weekend summaries are calculated using **India Standard Time** converted from source UTC timestamps.
- Local calendar months that are only partially covered at the beginning/end of the source window are flagged in the monthly table. Month-of-year profiles use complete local calendar months only.
- Daily summaries are descriptive aggregations only; no missing source values are filled and no synthetic observations are created.

## Weather and pollutant relationships

Pairwise Pearson and Spearman statistics are calculated from contemporaneous, non-missing 15-minute pairs for each station. Wind direction is represented with sine and cosine transforms because degrees are circular. These associations do **not** establish physical causation, and no lagged weather inference is made.

Top absolute PM2.5/Spearman associations shown for exploration only:

{corr_table}

## Station comparisons

Station summaries use each station's full source period, which shares the same timestamp grid across stations. Cross-station pair calculations use only timestamps where both stations have valid measurements. Such correlations describe spatial co-movement only; they are not sensor agreement or proof that one station represents another location.

## Missing data and quality review

PM coverage by station:

{missing_table}

Non-missing review flags counted across source observations (flags can overlap): **{quality_flags:,}**. These include statistical tails and physical-consistency markers and are not automatic deletion rules. Long missing periods remain unfilled. See `sensor_resolution_review.csv` for integer-value and adjacent-repeat diagnostics; high repeat rates are not automatically classified as sensor faults.

## Historical AQI — separate analysis

Historical AQI is an index, not a PM2.5 concentration. It is summarised separately, and its timezone remains unresolved because the source matrix contains no timezone metadata.

{hist_table}

## Generated visualisations

{chart_list}

## Scientific and engineering limitations

1. Correlation is not causation. No causal claims are made.
2. Missing values remain missing. No forward fill, interpolation or statistical imputation is performed.
3. Historical AQI and modern pollutant concentrations are not merged or treated as equivalent targets.
4. Historical AQI timestamps remain timezone-naive and unresolved; they are not converted to IST.
5. No station coordinates were inferred and no spatial interpolation or hyperlocal map was generated.
6. Outlier and consistency flags are review signals. No observations are clipped or deleted by Phase 4.
7. Monthly and seasonal patterns cover only the source period 2024–2025 and should not be treated as a climatological normal.
8. Weather fields are source observations at the same timestamps. No future weather, external weather forecast or lagged causality is used.
9. This is exploratory analysis, not a public-health alert or validated operational forecasting system.

## Phase 4 exit status

**Exploratory analysis completed with review flags.** Outputs are reproducible from the Phase 3 Parquet files and their source manifest. Forecast model development belongs to Phase 5 and must use chronological evaluation and simple baselines.
"""


def run_eda_from_frames(
    pollutant: pd.DataFrame,
    historical: pd.DataFrame,
    output_dir: Path,
    provenance: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build every Phase 4 table, chart and report from supplied curated frames."""
    pollutant = validate_pollutant_frame(pollutant, strict_source=False)
    provenance = provenance or {"phase3_run_id": "direct-frame-validation", "source_files_verified": 8}
    return _write_all_outputs(pollutant, historical, output_dir, provenance)


def verify_phase4_outputs() -> dict[str, Any]:
    """Verify every Phase 4 output against the published output manifest."""
    manifest = _load_json(REPORT_DIR / "phase4_manifest.json")
    summary = _load_json(REPORT_DIR / "phase4_summary.json")
    hashes = manifest.get("output_hashes", {})
    if not isinstance(hashes, dict) or not hashes:
        raise EDAError("Phase 4 output manifest is missing its file hashes.")
    for relative_name, expected in hashes.items():
        path = REPORT_DIR / Path(relative_name)
        if not path.is_file():
            raise EDAError(f"Phase 4 output is missing: {relative_name}")
        actual = file_hashes(path)
        for key in ("size_bytes", "sha256", "md5"):
            if actual.get(key) != expected.get(key):
                raise EDAError(f"Phase 4 output integrity check failed: {relative_name} ({key}).")
    if summary.get("pollutant_observations_analysed") != EXPECTED_POLLUTANT_ROWS:
        raise EDAError("Phase 4 summary has an unexpected pollutant observation count.")
    if summary.get("historical_aqi_observations_analysed") != EXPECTED_HISTORICAL_AQI_ROWS:
        raise EDAError("Phase 4 summary has an unexpected historical AQI observation count.")
    charts = list((REPORT_DIR / "charts").glob("*.png"))
    if len(charts) != 8 or any(path.stat().st_size < 5_000 for path in charts):
        raise EDAError("Phase 4 chart verification failed: expected eight non-empty PNG charts.")
    if not (REPORT_DIR / "PHASE4_EDA_REPORT.md").is_file():
        raise EDAError("Phase 4 Markdown report is missing.")
    return {"verified_output_files": len(hashes), "verified_charts": len(charts), "summary": summary}

def run_phase4() -> dict[str, Any]:
    """Load immutable Phase 3 products and publish Phase 4 outputs atomically."""
    pollutant, historical, provenance = load_phase3_frames()
    staging = REPORT_DIR.parent / f".phase4_staging_{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')}"
    backup = REPORT_DIR.parent / f".phase4_previous_{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')}"
    try:
        summary = _write_all_outputs(pollutant, historical, staging, provenance)
        # Re-check raw sources after analysis. The analysis must never alter inputs.
        for record in provenance["source_files"]:
            current = file_hashes(RAW_DIR / record["source_file"])
            if current != {k: record[k] for k in ("size_bytes", "sha256", "md5")}:
                raise EDAError(f"Raw source changed during Phase 4: {record['source_file']}")
        if REPORT_DIR.exists():
            os.replace(REPORT_DIR, backup)
        os.replace(staging, REPORT_DIR)
        if backup.exists():
            shutil.rmtree(backup)
        stale_error = REPORT_DIR.parent / "phase4_error.log"
        if stale_error.exists():
            stale_error.unlink()
        return summary
    except Exception:
        if staging.exists():
            shutil.rmtree(staging, ignore_errors=True)
        if backup.exists() and not REPORT_DIR.exists():
            os.replace(backup, REPORT_DIR)
        raise
