from __future__ import annotations

import pandas as pd
import pytest

from app.intelligence.forecast_evaluation import (
    ForecastEvaluationError,
    evaluate_forecast_predictions,
)


def test_forecast_feedback_evaluation_covers_station_horizon_month_and_interval(synthetic_forecast_predictions):
    result = evaluate_forecast_predictions(synthetic_forecast_predictions)
    assert len(result["by_station_horizon"]) == 20
    assert not result["by_month"].empty
    assert not result["by_concentration_band"].empty
    assert len(result["interval_review"]) == 20
    assert len(result["feedback_template"].columns) >= 10
    assert result["by_station_horizon"]["n"].gt(0).all()


def test_forecast_evaluation_rejects_duplicate_station_horizon_target(synthetic_forecast_predictions):
    frame = pd.concat([synthetic_forecast_predictions, synthetic_forecast_predictions.iloc[[0]]], ignore_index=True)
    with pytest.raises(ForecastEvaluationError, match="Duplicate station/horizon/target"):
        evaluate_forecast_predictions(frame)


def test_forecast_evaluation_rejects_missing_required_fields(synthetic_forecast_predictions):
    frame = synthetic_forecast_predictions.drop(columns=["hgb_prediction"])
    with pytest.raises(ForecastEvaluationError, match="missing columns"):
        evaluate_forecast_predictions(frame)
