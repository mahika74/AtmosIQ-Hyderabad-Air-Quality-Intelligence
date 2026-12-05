from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from app.eda.analysis import (
    EDAError,
    _correlation_values,
    feature_missingness,
    historical_aqi_summaries,
    temporal_summaries,
    validate_pollutant_frame,
    weather_relationships,
)


def _small_frame() -> pd.DataFrame:
    timestamps = pd.date_range("2024-01-01T00:00:00Z", periods=8, freq="15min", tz="UTC")
    return pd.DataFrame({
        "station_name": ["ECIL Kapra"] * 8,
        "station_id": ["site_5596"] * 8,
        "timestamp_utc": timestamps,
        "pm25_ug_m3": [10.0, 11.0, np.nan, 13.0, 12.0, 11.0, 10.0, 9.0],
        "pm10_ug_m3": [20.0, 21.0, 22.0, 23.0, 22.0, 21.0, 20.0, 19.0],
        "air_temperature_c": [20.0, 20.2, 20.4, 20.6, 20.8, 21.0, 21.2, 21.4],
        "relative_humidity_pct": [70.0, 69.0, 68.0, 67.0, 66.0, 65.0, 64.0, 63.0],
        "wind_direction_deg": [350.0, 355.0, 0.0, 5.0, 10.0, 15.0, 20.0, 25.0],
    })


def test_validation_preserves_missing_values_and_utc_timestamps():
    frame = _small_frame()
    validated = validate_pollutant_frame(frame)
    assert len(validated) == 8
    assert validated["pm25_ug_m3"].isna().sum() == 1
    assert str(validated["timestamp_utc"].dt.tz) == "UTC"


def test_validation_rejects_duplicate_station_timestamp_keys():
    frame = _small_frame()
    frame.loc[1, "timestamp_utc"] = frame.loc[0, "timestamp_utc"]
    with pytest.raises(EDAError, match="Duplicate station/timestamp"):
        validate_pollutant_frame(frame)


def test_validation_rejects_irregular_source_grid():
    frame = _small_frame()
    frame.loc[3, "timestamp_utc"] = frame.loc[3, "timestamp_utc"] + pd.Timedelta(minutes=5)
    with pytest.raises(EDAError, match="continuous 15-minute"):
        validate_pollutant_frame(frame)


def test_temporal_summaries_use_actual_local_expected_slots_and_do_not_fill():
    result = temporal_summaries(_small_frame())
    daily = result["daily"]
    assert len(daily) == 1
    assert int(daily.iloc[0]["expected_slots"]) == 8
    assert int(daily.iloc[0]["pm25_valid_count"]) == 7
    assert daily.iloc[0]["pm25_coverage_pct"] == 87.5
    # 00:00 UTC starts at 05:30 IST; eight quarter-hour rows stay in the same local hour.
    hourly = result["hour_of_day"]
    assert int(hourly.iloc[0]["local_hour"]) == 5
    assert int(hourly.iloc[0]["expected_slots"]) == 2
    assert hourly.iloc[0]["pm25_valid_count"] == 2


def test_correlation_uses_pairwise_complete_rows_and_minimum_sample_size():
    n, pearson, spearman = _correlation_values(
        pd.Series([1, 2, 3, np.nan, 5]),
        pd.Series([2, 4, 6, 8, 10]),
        minimum_n=4,
    )
    assert n == 4
    assert pearson == pytest.approx(1.0)
    assert spearman == pytest.approx(1.0)

    n_small, p_small, s_small = _correlation_values(
        pd.Series([1, 2, 3]), pd.Series([3, 2, 1]), minimum_n=4
    )
    assert n_small == 3
    assert p_small is None and s_small is None


def test_weather_relationship_uses_sine_cosine_for_circular_wind_direction():
    frame = _small_frame()
    frame = pd.concat([frame] * 20, ignore_index=True)
    # Rebuild timestamp sequence to keep station keys unique and regular.
    frame["timestamp_utc"] = pd.date_range("2024-01-01T00:00:00Z", periods=len(frame), freq="15min", tz="UTC")
    result = weather_relationships(frame)
    assert "wind_direction_sin" in set(result["weather_feature"])
    assert "wind_direction_cos" in set(result["weather_feature"])
    assert "wind_direction_deg" not in set(result["weather_feature"])


def test_feature_missingness_counts_nulls_without_imputation():
    frame = _small_frame()
    result = feature_missingness(frame)
    row = result.loc[(result["station"] == "ECIL Kapra") & (result["feature"] == "pm25_ug_m3")].iloc[0]
    assert row["valid_count"] == 7
    assert row["missing_count"] == 1
    assert row["missing_pct"] == pytest.approx(12.5)
    assert frame["pm25_ug_m3"].isna().sum() == 1


def test_historical_aqi_summaries_keep_timezone_unresolved_and_separate():
    historical = pd.DataFrame({
        "station_name": ["Zoo Park", "Zoo Park", "Zoo Park"],
        "timestamp": pd.to_datetime(["2020-01-01 00:00", "2020-01-01 01:00", "2020-02-01 00:00"]),
        "aqi": [50.0, 60.0, 70.0],
    })
    result = historical_aqi_summaries(historical)
    assert result["overall"].iloc[0]["timezone_status"] == "unresolved_source_timezone"
    assert "pm25_ug_m3" not in result["source_frame"].columns
    assert len(result["yearly"]) == 1
    assert len(result["monthly"]) == 2
