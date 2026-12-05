from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from app.forecasting.features import (
    ForecastingDataError,
    assert_no_future_feature_leakage,
    build_supervised_data,
    chronological_split,
)


def test_horizon_target_and_timestamp_alignment(synthetic_pollutant_frame):
    data = build_supervised_data(synthetic_pollutant_frame, "Test Station", "1h", 4)
    first_origin = synthetic_pollutant_frame.loc[0, "timestamp_utc"]
    expected_target = synthetic_pollutant_frame.loc[4, "pm25_ug_m3"]
    row = data.samples.loc[data.samples["origin_timestamp_utc"].eq(first_origin)].iloc[0]
    assert row["target_timestamp_utc"] == first_origin + pd.Timedelta(hours=1)
    assert row["target_pm25_ug_m3"] == pytest.approx(expected_target)


def test_future_measurement_mutation_does_not_change_origin_features(synthetic_pollutant_frame):
    changed = synthetic_pollutant_frame.copy()
    changed.loc[250, "pm25_ug_m3"] = 9999.0
    changed.loc[250, "air_temperature_c"] = -999.0
    assert_no_future_feature_leakage(
        synthetic_pollutant_frame,
        changed,
        "Test Station",
        "1h",
        4,
        origin_row=190,
    )


def test_future_weather_is_not_an_input_feature(synthetic_pollutant_frame):
    data = build_supervised_data(synthetic_pollutant_frame, "Test Station", "3h", 12)
    assert "origin_air_temperature_c" in data.feature_columns
    assert "target_air_temperature_c" not in data.feature_columns
    assert "future_air_temperature_c" not in data.feature_columns


def test_negative_pm25_is_masked_for_labels_and_lags(synthetic_pollutant_frame):
    changed = synthetic_pollutant_frame.copy()
    changed.loc[500, "pm25_ug_m3"] = -8.0
    data = build_supervised_data(changed, "Test Station", "1h", 4)
    assert data.negative_pm25_rows == 1
    assert not data.samples["target_pm25_ug_m3"].lt(0).any()
    row = data.samples.loc[data.samples["origin_timestamp_utc"].eq(changed.loc[500, "timestamp_utc"])].iloc[0]
    assert pd.isna(row["pm25_lag_0_steps"])


def test_chronological_split_has_non_overlapping_target_periods(synthetic_pollutant_frame):
    data = build_supervised_data(synthetic_pollutant_frame, "Test Station", "6h", 24)
    train, validation, test, bounds = chronological_split(data.samples, synthetic_pollutant_frame["timestamp_utc"])
    assert train["target_timestamp_utc"].max() < validation["target_timestamp_utc"].min()
    assert validation["target_timestamp_utc"].max() < test["target_timestamp_utc"].min()
    assert bounds["train_target_end_utc"] < bounds["validation_target_end_utc"]
    assert len(train) > len(validation) > 0


def test_missing_timestamps_fail_closed(synthetic_pollutant_frame):
    changed = synthetic_pollutant_frame.drop(index=100).reset_index(drop=True)
    with pytest.raises(ForecastingDataError, match="continuous 15-minute grid"):
        build_supervised_data(changed, "Test Station", "1h", 4)
