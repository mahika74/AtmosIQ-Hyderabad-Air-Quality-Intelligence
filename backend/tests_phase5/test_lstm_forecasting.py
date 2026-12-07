from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

# PyTorch is an optional Phase 5 extension; the baseline Phase 5 suite must work without it.
pytest.importorskip("torch")

from app.forecasting.lstm import (
    LSTMConfig,
    WindowDataset,
    _prepare_input_features,
    train_station_lstm,
)


def test_window_dataset_uses_only_observations_through_forecast_origin():
    features = np.arange(40 * 3, dtype=np.float32).reshape(40, 3)
    targets = np.zeros((1, 5), dtype=np.float32)
    mask = np.ones((1, 5), dtype=np.float32)
    original = WindowDataset(features, np.array([12]), targets, mask, sequence_length=8)

    changed_future = features.copy()
    changed_future[13:, :] = -99999.0
    modified = WindowDataset(changed_future, np.array([12]), targets, mask, sequence_length=8)

    original_window = original[0][0].numpy()
    modified_window = modified[0][0].numpy()
    np.testing.assert_array_equal(original_window, modified_window)
    assert original_window.shape == (8, 3)
    np.testing.assert_array_equal(original_window, features[5:13])


def test_lstm_preprocessing_statistics_are_fit_only_before_training_cutoff(
    synthetic_pollutant_frame,
):
    frame = synthetic_pollutant_frame.copy()
    timestamps = pd.to_datetime(frame["timestamp_utc"], utc=True)
    cutoff = int(timestamps.iloc[2000].value)

    _matrix_a, metadata_a, _names_a = _prepare_input_features(frame, cutoff)
    future_changed = frame.copy()
    future_mask = timestamps.astype("int64").to_numpy() > cutoff
    future_changed.loc[future_mask, "pm10_ug_m3"] = 999999.0
    future_changed.loc[future_mask, "air_temperature_c"] = -999999.0

    _matrix_b, metadata_b, _names_b = _prepare_input_features(future_changed, cutoff)

    assert metadata_a["training_input_rows"] == metadata_b["training_input_rows"]
    assert metadata_a["imputation_medians"] == metadata_b["imputation_medians"]
    assert metadata_a["scaler_means"] == metadata_b["scaler_means"]
    assert metadata_a["scaler_scales"] == metadata_b["scaler_scales"]


def test_station_lstm_trains_and_evaluates_all_five_horizons(
    synthetic_pollutant_frame,
):
    config = LSTMConfig(
        sequence_length=32,
        hidden_size=8,
        dropout=0.0,
        epochs=2,
        batch_size=64,
        patience=2,
        max_train_windows=512,
        max_validation_windows=256,
        device="cpu",
        torch_threads=1,
    )
    result = train_station_lstm(synthetic_pollutant_frame, "Test Station", config)

    assert result["station"] == "Test Station"
    assert len(result["metrics"]) == 5
    assert set(result["metrics"]["horizon"]) == {"1h", "3h", "6h", "12h", "24h"}
    assert result["metrics"]["test_n"].gt(0).all()
    assert np.isfinite(result["metrics"]["mae"]).all()
    assert result["metadata"]["feature_preprocessing"]["imputation_and_scaling_fit_on_training_period_only"] is True
    assert result["metadata"]["training"]["device_used"] == "cpu"
    assert result["checkpoint"]["architecture"]["horizon_count"] == 5
    assert result["predictions"]["target_timestamp_utc"].gt(
        result["predictions"]["origin_timestamp_utc"]
    ).all()



def test_lstm_comparison_pairs_existing_hgb_rows_by_timestamp_not_string_format():
    from app.forecasting.lstm import _paired_hgb_comparison

    lstm_predictions = pd.DataFrame([
        {
            "station": "Test Station",
            "horizon": "1h",
            "origin_timestamp_utc": "2025-01-01T00:00:00+00:00",
            "target_timestamp_utc": "2025-01-01T01:00:00+00:00",
            "actual_pm25_ug_m3": 10.0,
            "lstm_prediction_pm25_ug_m3": 12.0,
        },
        {
            "station": "Test Station",
            "horizon": "1h",
            "origin_timestamp_utc": "2025-01-01T00:15:00+00:00",
            "target_timestamp_utc": "2025-01-01T01:15:00+00:00",
            "actual_pm25_ug_m3": 20.0,
            "lstm_prediction_pm25_ug_m3": 24.0,
        },
    ])
    hgb_reference = pd.DataFrame([
        {
            "station": "Test Station",
            "horizon": "1h",
            "origin_timestamp_utc": "2025-01-01 00:00:00+00:00",
            "target_timestamp_utc": "2025-01-01 01:00:00+00:00",
            "actual_pm25_ug_m3": 10.0,
            "hgb_prediction": 15.0,
        },
        {
            "station": "Test Station",
            "horizon": "1h",
            "origin_timestamp_utc": "2025-01-01 00:15:00+00:00",
            "target_timestamp_utc": "2025-01-01 01:15:00+00:00",
            "actual_pm25_ug_m3": 20.0,
            "hgb_prediction": 25.0,
        },
    ])

    paired, metrics, run_id = _paired_hgb_comparison(
        lstm_predictions,
        hgb_reference,
        "phase5-test-run",
    )

    assert run_id == "phase5-test-run"
    assert len(paired) == 2
    assert metrics.loc[0, "paired_test_n_vs_hist_gradient_boosting"] == 2
    assert metrics.loc[0, "hist_gradient_boosting_mae_paired"] == 5.0
    assert metrics.loc[0, "paired_lstm_mae"] == 3.0
    assert metrics.loc[0, "skill_vs_hist_gradient_boosting_pct"] == 40.0
    assert bool(metrics.loc[0, "beats_hist_gradient_boosting"]) is True



def test_datetime_resolution_is_normalized_to_nanoseconds_before_split_comparisons():
    from app.forecasting.lstm import _utc_nanoseconds

    times = pd.date_range("2024-01-01T00:00:00Z", periods=4, freq="15min")
    values = _utc_nanoseconds(times)
    expected = np.array([int(pd.Timestamp(value).value) for value in times], dtype=np.int64)

    np.testing.assert_array_equal(values, expected)
    assert np.all(np.diff(values) == 15 * 60 * 1_000_000_000)
