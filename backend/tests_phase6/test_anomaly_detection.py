from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from app.intelligence.anomalies import (
    AnomalyDataError,
    _score_series,
    detect_anomaly_observations,
    group_pollution_event_candidates,
)


def test_past_only_baseline_excludes_current_spike():
    values = pd.Series([20.0] * 150 + [90.0] + [20.0] * 10)
    result = _score_series(values, "pm25_ug_m3")
    assert result.loc[150, "baseline_median_ug_m3"] == pytest.approx(20.0)
    assert result.loc[150, "anomaly_flag"]


def test_future_mutation_does_not_change_earlier_baseline_or_score():
    original = pd.Series([20.0] * 160 + [25.0] * 10)
    modified = original.copy()
    modified.iloc[170:] = 500.0
    left = _score_series(original, "pm25_ug_m3")
    right = _score_series(modified, "pm25_ug_m3")
    pd.testing.assert_series_equal(left.loc[:169, "baseline_median_ug_m3"], right.loc[:169, "baseline_median_ug_m3"])
    pd.testing.assert_series_equal(left.loc[:169, "robust_score"], right.loc[:169, "robust_score"])


def test_constant_values_do_not_create_anomalies():
    result = _score_series(pd.Series([18.0] * 250), "pm25_ug_m3")
    assert int(result["anomaly_flag"].sum()) == 0


def test_station_grid_must_be_regular(synthetic_station_frame):
    frame = synthetic_station_frame.copy()
    station_mask = frame["station_name"].eq("ECIL Kapra")
    index = frame.loc[station_mask].index[120]
    frame.loc[index, "timestamp_utc"] += pd.Timedelta(minutes=5)
    with pytest.raises(AnomalyDataError, match="not strictly 15-minute regular"):
        detect_anomaly_observations(frame)


def test_anomalies_are_grouped_into_review_candidates(synthetic_station_frame):
    anomalies = detect_anomaly_observations(synthetic_station_frame)
    events = group_pollution_event_candidates(anomalies)
    assert not anomalies.empty
    assert not events.empty
    assert set(events["interpretation"].str.contains("Not proof").tolist()) == {True}
    assert events["anomaly_observation_count"].ge(2).all()
    assert events["event_id"].is_unique


def test_anomaly_flags_preserve_source_quality_context(synthetic_station_frame):
    frame = synthetic_station_frame.copy()
    frame.loc[frame["station_name"].eq("Zoo Park"), "quality_flags"] = "sensor_note_review"
    anomalies = detect_anomaly_observations(frame)
    if not anomalies.empty:
        assert "quality_flags" in anomalies.columns
        assert anomalies["detection_method"].eq("past_only_7d_rolling_median_iqr").all()
