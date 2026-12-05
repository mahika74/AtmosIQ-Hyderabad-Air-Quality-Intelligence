from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd

from .config import (
    LOCAL_TIMEZONE,
    ORIGIN_EXOGENOUS_FEATURES,
    PM25_LAGS,
    ROLLING_WINDOWS,
    SOURCE_INTERVAL_MINUTES,
    TARGET_COLUMN,
)


class ForecastingDataError(RuntimeError):
    """Raised when the Phase 5 input data cannot support a valid forecast experiment."""


@dataclass(frozen=True)
class SupervisedData:
    station: str
    horizon_label: str
    horizon_steps: int
    samples: pd.DataFrame
    feature_columns: tuple[str, ...]
    source_rows: int
    negative_pm25_rows: int
    origin_start_utc: str
    origin_end_utc: str


def _numeric(series: pd.Series) -> pd.Series:
    values = pd.to_numeric(series, errors="coerce").astype("float64")
    return values.replace([np.inf, -np.inf], np.nan)


def _validate_station_frame(frame: pd.DataFrame, station: str) -> pd.DataFrame:
    required = {"station_name", "station_id", "timestamp_utc", TARGET_COLUMN}
    missing = required.difference(frame.columns)
    if missing:
        raise ForecastingDataError(f"Pollutant input is missing required columns: {sorted(missing)}")
    station_frame = frame.loc[frame["station_name"].astype(str).eq(station)].copy()
    if station_frame.empty:
        raise ForecastingDataError(f"No pollutant observations found for station {station!r}.")
    station_frame["timestamp_utc"] = pd.to_datetime(
        station_frame["timestamp_utc"], utc=True, errors="coerce", format="mixed"
    )
    if station_frame["timestamp_utc"].isna().any():
        raise ForecastingDataError(f"Station {station}: invalid UTC timestamps were found.")
    station_frame = station_frame.sort_values("timestamp_utc", kind="stable").reset_index(drop=True)
    if station_frame["timestamp_utc"].duplicated().any():
        raise ForecastingDataError(f"Station {station}: duplicate timestamps are not permitted.")
    deltas = station_frame["timestamp_utc"].diff().dropna()
    expected = pd.Timedelta(minutes=SOURCE_INTERVAL_MINUTES)
    if not deltas.eq(expected).all():
        raise ForecastingDataError(
            f"Station {station}: source timeline is not a continuous {SOURCE_INTERVAL_MINUTES}-minute grid. "
            "Re-run Phase 3 and inspect its quality report before training."
        )
    return station_frame


def build_supervised_data(
    pollutant: pd.DataFrame,
    station: str,
    horizon_label: str,
    horizon_steps: int,
) -> SupervisedData:
    """Create direct multi-horizon samples using only information available at origin time.

    Forecast target is PM2.5 at t+h. Every pollutant/weather predictor is measured at t,
    or is a lag/rolling statistic ending at t. Calendar features are derived from t+h,
    which is known in advance. No future measurement is used as an input feature.
    """
    if horizon_steps <= 0:
        raise ForecastingDataError("Forecast horizon must be a positive number of 15-minute steps.")
    frame = _validate_station_frame(pollutant, station)
    timestamps = pd.Series(frame["timestamp_utc"], dtype="datetime64[ns, UTC]")
    raw_pm25 = _numeric(frame[TARGET_COLUMN])
    negative_count = int(raw_pm25.lt(0).sum())
    # Negative target measurements remain in the raw/curated datasets, but are not treated
    # as physically plausible PM2.5 labels or lag inputs for model fitting.
    pm25 = raw_pm25.mask(raw_pm25.lt(0))

    features: dict[str, pd.Series] = {}
    for lag in PM25_LAGS:
        features[f"pm25_lag_{lag}_steps"] = pm25.shift(lag)

    for window in ROLLING_WINDOWS:
        rolling = pm25.rolling(window=window, min_periods=1)
        features[f"pm25_roll_mean_{window}_steps"] = rolling.mean()
        features[f"pm25_roll_std_{window}_steps"] = rolling.std(ddof=0)
        features[f"pm25_roll_count_{window}_steps"] = rolling.count().astype("float64")

    for column in ORIGIN_EXOGENOUS_FEATURES:
        if column in frame.columns:
            features[f"origin_{column}"] = _numeric(frame[column])
        else:
            features[f"origin_{column}"] = pd.Series(np.nan, index=frame.index, dtype="float64")

    # Wind direction is circular; encode it with sine/cosine, not a linear degree value.
    if "wind_direction_deg" in frame.columns:
        wind_direction = _numeric(frame["wind_direction_deg"])
        radians = np.deg2rad(wind_direction)
        features["origin_wind_direction_sin"] = np.sin(radians)
        features["origin_wind_direction_cos"] = np.cos(radians)
    else:
        features["origin_wind_direction_sin"] = pd.Series(np.nan, index=frame.index, dtype="float64")
        features["origin_wind_direction_cos"] = pd.Series(np.nan, index=frame.index, dtype="float64")

    target_timestamps = timestamps.shift(-horizon_steps)
    target_local = target_timestamps.dt.tz_convert(LOCAL_TIMEZONE)
    minute_of_day = target_local.dt.hour.astype("float64") * 60.0 + target_local.dt.minute.astype("float64")
    hour_angle = 2.0 * np.pi * minute_of_day / 1440.0
    weekday = target_local.dt.day_of_week.astype("float64")
    weekday_angle = 2.0 * np.pi * weekday / 7.0
    day_of_year = target_local.dt.dayofyear.astype("float64")
    year_angle = 2.0 * np.pi * (day_of_year - 1.0) / 365.2425
    month = target_local.dt.month.astype("float64")
    month_angle = 2.0 * np.pi * (month - 1.0) / 12.0
    features["target_hour_sin"] = np.sin(hour_angle)
    features["target_hour_cos"] = np.cos(hour_angle)
    features["target_weekday_sin"] = np.sin(weekday_angle)
    features["target_weekday_cos"] = np.cos(weekday_angle)
    features["target_day_of_year_sin"] = np.sin(year_angle)
    features["target_day_of_year_cos"] = np.cos(year_angle)
    features["target_month_sin"] = np.sin(month_angle)
    features["target_month_cos"] = np.cos(month_angle)
    features["target_is_weekend"] = (weekday >= 5).astype("float64")

    feature_frame = pd.DataFrame(features).replace([np.inf, -np.inf], np.nan).astype("float64")
    target = pm25.shift(-horizon_steps)
    # Seasonal-naive value is the observation at the same quarter-hour on the previous day
    # relative to target time. For a 1–24h horizon, this is always available no later than t.
    seasonal_lag = max(0, 96 - horizon_steps)
    seasonal_naive = pm25.shift(seasonal_lag)
    rolling_1h = pm25.rolling(window=4, min_periods=1).mean()

    samples = feature_frame.copy()
    samples["origin_timestamp_utc"] = timestamps
    samples["target_timestamp_utc"] = target_timestamps
    samples["target_pm25_ug_m3"] = target
    samples["baseline_persistence"] = pm25
    samples["baseline_rolling_1h"] = rolling_1h
    samples["baseline_seasonal_naive_24h"] = seasonal_naive
    samples = samples.loc[samples["target_pm25_ug_m3"].notna() & samples["target_timestamp_utc"].notna()].reset_index(drop=True)
    if samples.empty:
        raise ForecastingDataError(f"Station {station}, horizon {horizon_label}: no valid target samples.")

    return SupervisedData(
        station=station,
        horizon_label=horizon_label,
        horizon_steps=horizon_steps,
        samples=samples,
        feature_columns=tuple(feature_frame.columns),
        source_rows=len(frame),
        negative_pm25_rows=negative_count,
        origin_start_utc=pd.Timestamp(frame["timestamp_utc"].min()).isoformat(),
        origin_end_utc=pd.Timestamp(frame["timestamp_utc"].max()).isoformat(),
    )


def chronological_split(samples: pd.DataFrame, source_timestamps: pd.Series) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, dict[str, str]]:
    """Split on target timestamps, not random rows, so labels cannot leak across periods."""
    unique_times = pd.DatetimeIndex(pd.to_datetime(source_timestamps, utc=True)).sort_values().unique()
    if len(unique_times) < 1000:
        raise ForecastingDataError("Not enough source timestamps for a reliable chronological split.")
    train_pos = max(1, int(np.floor(len(unique_times) * 0.70))) - 1
    validation_pos = max(train_pos + 1, int(np.floor(len(unique_times) * 0.85))) - 1
    validation_pos = min(validation_pos, len(unique_times) - 2)
    train_end = unique_times[train_pos]
    validation_end = unique_times[validation_pos]

    target_ts = pd.to_datetime(samples["target_timestamp_utc"], utc=True)
    train = samples.loc[target_ts.le(train_end)].copy()
    validation = samples.loc[target_ts.gt(train_end) & target_ts.le(validation_end)].copy()
    test = samples.loc[target_ts.gt(validation_end)].copy()
    if not (len(train) and len(validation) and len(test)):
        raise ForecastingDataError("Chronological train/validation/test split produced an empty partition.")
    if train["target_timestamp_utc"].max() >= validation["target_timestamp_utc"].min():
        raise ForecastingDataError("Training and validation target periods overlap.")
    if validation["target_timestamp_utc"].max() >= test["target_timestamp_utc"].min():
        raise ForecastingDataError("Validation and test target periods overlap.")
    bounds = {
        "train_target_end_utc": pd.Timestamp(train_end).isoformat(),
        "validation_target_end_utc": pd.Timestamp(validation_end).isoformat(),
        "validation_target_start_utc": pd.Timestamp(validation["target_timestamp_utc"].min()).isoformat(),
        "test_target_start_utc": pd.Timestamp(test["target_timestamp_utc"].min()).isoformat(),
        "test_target_end_utc": pd.Timestamp(test["target_timestamp_utc"].max()).isoformat(),
    }
    return train, validation, test, bounds


def assert_no_future_feature_leakage(
    original: pd.DataFrame,
    modified: pd.DataFrame,
    station: str,
    horizon_label: str,
    horizon_steps: int,
    origin_row: int,
) -> None:
    """Test helper: changing a future row must not change features at an earlier origin."""
    a = build_supervised_data(original, station, horizon_label, horizon_steps)
    b = build_supervised_data(modified, station, horizon_label, horizon_steps)
    origin = pd.to_datetime(original.loc[origin_row, "timestamp_utc"], utc=True)
    row_a = a.samples.loc[a.samples["origin_timestamp_utc"].eq(origin)]
    row_b = b.samples.loc[b.samples["origin_timestamp_utc"].eq(origin)]
    if row_a.empty or row_b.empty:
        raise ForecastingDataError("Leakage test origin row was not found in both samples.")
    feature_cols = list(a.feature_columns)
    if not np.allclose(
        row_a[feature_cols].to_numpy(dtype="float64"),
        row_b[feature_cols].to_numpy(dtype="float64"),
        equal_nan=True,
    ):
        raise ForecastingDataError("A future source-row mutation changed features at an earlier forecast origin.")
