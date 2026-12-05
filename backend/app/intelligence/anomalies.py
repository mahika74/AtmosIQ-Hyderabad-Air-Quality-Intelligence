from __future__ import annotations

import hashlib
from typing import Any

import numpy as np
import pandas as pd

from .config import (
    ANOMALY_CLUSTER_GAP,
    ANOMALY_MIN_DELTA,
    ANOMALY_MIN_HISTORY_SLOTS,
    ANOMALY_ROBUST_SCORE_THRESHOLD,
    ANOMALY_SCALE_FLOOR_UG_M3,
    ANOMALY_SINGLETON_EXTREME_SCORE,
    ANOMALY_WINDOW_SLOTS,
)


class AnomalyDataError(ValueError):
    """Raised when station observations cannot support a valid anomaly baseline."""


def _validate_regular_station_grid(group: pd.DataFrame, station: str) -> pd.DataFrame:
    work = group.copy()
    work["timestamp_utc"] = pd.to_datetime(work["timestamp_utc"], utc=True, errors="coerce")
    if work["timestamp_utc"].isna().any():
        raise AnomalyDataError(f"{station}: invalid timestamp found in Phase 3 observations.")
    work = work.sort_values("timestamp_utc").reset_index(drop=True)
    if work["timestamp_utc"].duplicated().any():
        raise AnomalyDataError(f"{station}: duplicate timestamp keys block event detection.")
    deltas = work["timestamp_utc"].diff().dropna()
    if not deltas.empty and not deltas.eq(pd.Timedelta(minutes=15)).all():
        raise AnomalyDataError(f"{station}: source timestamp grid is not strictly 15-minute regular.")
    return work


def _score_series(values: pd.Series, feature: str) -> pd.DataFrame:
    """Compute a past-only robust upper-tail score using the prior 7 days.

    The current observation is excluded by shift(1). A rolling IQR is used as a
    robust scale proxy; the 1.349 divisor maps normal-distribution IQR to sigma.
    A 1 µg/m³ floor avoids division by zero for quantised/constant histories.
    """
    numeric = pd.to_numeric(values, errors="coerce").astype("float64")
    history = numeric.shift(1)
    rolling = history.rolling(window=ANOMALY_WINDOW_SLOTS, min_periods=ANOMALY_MIN_HISTORY_SLOTS)
    baseline = rolling.median()
    lower = history.rolling(
        window=ANOMALY_WINDOW_SLOTS, min_periods=ANOMALY_MIN_HISTORY_SLOTS
    ).quantile(0.25)
    upper = history.rolling(
        window=ANOMALY_WINDOW_SLOTS, min_periods=ANOMALY_MIN_HISTORY_SLOTS
    ).quantile(0.75)
    robust_scale = ((upper - lower) / 1.349).clip(lower=ANOMALY_SCALE_FLOOR_UG_M3)
    delta = numeric - baseline
    score = delta / robust_scale
    minimum_delta = ANOMALY_MIN_DELTA[feature]
    valid = numeric.notna() & baseline.notna() & numeric.ge(0)
    flagged = (
        valid
        & delta.ge(minimum_delta)
        & score.ge(ANOMALY_ROBUST_SCORE_THRESHOLD)
    )
    return pd.DataFrame(
        {
            "observed_value_ug_m3": numeric,
            "baseline_median_ug_m3": baseline,
            "baseline_robust_scale_ug_m3": robust_scale,
            "delta_from_baseline_ug_m3": delta,
            "robust_score": score,
            "anomaly_flag": flagged.fillna(False),
        }
    )


def detect_anomaly_observations(pollutant: pd.DataFrame) -> pd.DataFrame:
    required = {"station_name", "station_id", "timestamp_utc", "pm25_ug_m3", "pm10_ug_m3"}
    missing = required.difference(pollutant.columns)
    if missing:
        raise AnomalyDataError(f"Pollutant data is missing required columns: {sorted(missing)}")
    if pollutant.empty:
        raise AnomalyDataError("Pollutant data is empty; cannot detect anomalous observations.")

    observations: list[pd.DataFrame] = []
    context_columns = [
        "air_temperature_c",
        "relative_humidity_pct",
        "wind_speed_m_s",
        "wind_direction_deg",
        "rainfall_mm",
        "quality_flags",
        "source_file",
        "source_row_number",
    ]
    context_columns = [column for column in context_columns if column in pollutant.columns]

    for station, station_group in pollutant.groupby("station_name", sort=True):
        group = _validate_regular_station_grid(station_group, str(station))
        for feature in ("pm25_ug_m3", "pm10_ug_m3"):
            scored = _score_series(group[feature], feature)
            selected = scored.loc[scored["anomaly_flag"]].copy()
            if selected.empty:
                continue
            selected.insert(0, "pollutant", "PM2.5" if feature == "pm25_ug_m3" else "PM10")
            selected.insert(0, "station_name", str(station))
            selected.insert(0, "station_id", str(group["station_id"].iloc[0]))
            selected.insert(0, "timestamp_utc", group.loc[selected.index, "timestamp_utc"].to_numpy())
            for column in context_columns:
                selected[column] = group.loc[selected.index, column].to_numpy()
            selected["minimum_delta_threshold_ug_m3"] = ANOMALY_MIN_DELTA[feature]
            selected["detection_method"] = "past_only_7d_rolling_median_iqr"
            observations.append(selected.reset_index(drop=True))

    if not observations:
        return pd.DataFrame(
            columns=[
                "station_id", "station_name", "timestamp_utc", "pollutant",
                "observed_value_ug_m3", "baseline_median_ug_m3",
                "baseline_robust_scale_ug_m3", "delta_from_baseline_ug_m3",
                "robust_score", "anomaly_flag", "minimum_delta_threshold_ug_m3",
                "detection_method",
            ]
        )
    result = pd.concat(observations, ignore_index=True)
    return result.sort_values(["station_name", "pollutant", "timestamp_utc"]).reset_index(drop=True)


def group_pollution_event_candidates(anomalies: pd.DataFrame) -> pd.DataFrame:
    """Group adjacent unusual readings into investigation candidates, not confirmed events."""
    if anomalies.empty:
        return pd.DataFrame(
            columns=[
                "event_id", "station_id", "station_name", "pollutant", "start_utc", "end_utc",
                "duration_minutes", "anomaly_observation_count", "peak_timestamp_utc",
                "peak_value_ug_m3", "baseline_at_peak_ug_m3", "peak_robust_score",
                "event_strength", "interpretation", "relative_humidity_pct",
                "air_temperature_c", "wind_speed_m_s", "rainfall_mm",
            ]
        )

    rows: list[dict[str, Any]] = []
    max_gap = pd.Timedelta(ANOMALY_CLUSTER_GAP)
    for (station, pollutant), group in anomalies.groupby(["station_name", "pollutant"], sort=True):
        group = group.sort_values("timestamp_utc").reset_index(drop=True)
        gap = pd.to_datetime(group["timestamp_utc"], utc=True).diff()
        group["_cluster"] = gap.gt(max_gap).cumsum()
        for _cluster_id, cluster in group.groupby("_cluster", sort=True):
            peak_index = cluster["robust_score"].astype(float).idxmax()
            peak = cluster.loc[peak_index]
            peak_score = float(peak["robust_score"])
            if len(cluster) < 2 and peak_score < ANOMALY_SINGLETON_EXTREME_SCORE:
                continue
            start = pd.to_datetime(cluster["timestamp_utc"].min(), utc=True)
            end = pd.to_datetime(cluster["timestamp_utc"].max(), utc=True)
            seed = f"{station}|{pollutant}|{start.isoformat()}".encode("utf-8")
            event_id = "evt_" + hashlib.sha1(seed).hexdigest()[:12]
            if peak_score >= ANOMALY_SINGLETON_EXTREME_SCORE:
                strength = "extreme_deviation"
            elif peak_score >= 5.0:
                strength = "strong_deviation"
            else:
                strength = "moderate_deviation"
            row: dict[str, Any] = {
                "event_id": event_id,
                "station_id": str(peak["station_id"]),
                "station_name": str(station),
                "pollutant": str(pollutant),
                "start_utc": start.isoformat(),
                "end_utc": end.isoformat(),
                "duration_minutes": int((end - start).total_seconds() / 60.0 + 15.0),
                "anomaly_observation_count": int(len(cluster)),
                "peak_timestamp_utc": pd.to_datetime(peak["timestamp_utc"], utc=True).isoformat(),
                "peak_value_ug_m3": float(peak["observed_value_ug_m3"]),
                "baseline_at_peak_ug_m3": float(peak["baseline_median_ug_m3"]),
                "peak_robust_score": peak_score,
                "peak_delta_ug_m3": float(peak["delta_from_baseline_ug_m3"]),
                "event_strength": strength,
                "interpretation": "Unusual station-level measurement pattern; investigate source and sensor context. Not proof of a pollution incident or its cause.",
            }
            for column in ("relative_humidity_pct", "air_temperature_c", "wind_speed_m_s", "rainfall_mm", "quality_flags"):
                if column in peak.index:
                    value = peak[column]
                    row[column] = None if pd.isna(value) else value
            rows.append(row)
    return pd.DataFrame(rows).sort_values(["station_name", "start_utc"]).reset_index(drop=True) if rows else group_pollution_event_candidates(anomalies.iloc[0:0])
