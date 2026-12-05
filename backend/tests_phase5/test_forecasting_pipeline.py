from __future__ import annotations

import json

import numpy as np
import pandas as pd

from app.forecasting import pipeline


def test_metrics_ignore_non_finite_pairs():
    result = pipeline._score(np.array([1.0, 2.0, np.nan, 4.0]), np.array([1.5, 2.5, 3.0, np.inf]))
    assert result["n"] == 2
    assert result["mae"] == 0.5


def test_conformal_interval_radius_uses_exact_finite_sample_order_statistic():
    actual = np.zeros(300, dtype="float64")
    predicted = np.arange(300, dtype="float64")
    radius, quantile, count = pipeline._conformal_radius(actual, predicted)
    # ceil((n + 1) * 0.90) = 271, so select the 271st sorted absolute residual.
    assert radius == 270.0
    assert quantile == 271 / 300
    assert count == 300


def test_full_training_and_artifact_verification_on_synthetic_data(
    synthetic_pollutant_frame, tmp_path, monkeypatch
):
    monkeypatch.setattr(pipeline, "EXPECTED_STATIONS", ("Test Station",))
    monkeypatch.setattr(pipeline, "EXPECTED_POLLUTANT_ROWS", len(synthetic_pollutant_frame))
    monkeypatch.setattr(pipeline, "EXPECTED_ROWS_PER_STATION", len(synthetic_pollutant_frame))
    monkeypatch.setattr(pipeline, "HORIZONS", {"1h": 4, "6h": 24})
    monkeypatch.setattr(pipeline, "MIN_TRAIN_ROWS", 500)
    monkeypatch.setattr(pipeline, "MIN_VALIDATION_ROWS", 100)
    monkeypatch.setattr(pipeline, "MIN_TEST_ROWS", 100)
    params = dict(pipeline.MODEL_PARAMS)
    params.update({"max_iter": 25, "min_samples_leaf": 15, "max_leaf_nodes": 9})
    monkeypatch.setattr(pipeline, "MODEL_PARAMS", params)

    report_root = tmp_path / "phase5_reports"
    summary = pipeline.run_phase5_from_frames(
        synthetic_pollutant_frame,
        {"phase3_run_id": "synthetic-fixture", "source_files_verified": 8},
        report_root=report_root,
    )
    assert summary["candidate_models_trained"] == 2
    assert summary["historical_aqi_used_for_pm25_training"] is False
    assert "prediction_interval_undercoverage_combinations" in summary
    assert "stations_with_material_interval_undercoverage" in summary
    verified = pipeline.verify_phase5_outputs(report_root)
    assert verified["models"] == 2
    assert verified["verified_outputs"] >= 10
    manifest = json.loads((report_root / "phase5_manifest.json").read_text(encoding="utf-8"))
    run_dir = report_root / "runs" / manifest["run_id"]
    assert (run_dir / "models" / "test_station__1h.joblib").is_file()
    assert (run_dir / "forecast_test_predictions.csv").is_file()
    predictions = pd.read_csv(run_dir / "forecast_test_predictions.csv")
    assert predictions["hgb_prediction"].min() >= 0
    assert predictions["prediction_lower_90"].min() >= 0
    assert (predictions["prediction_lower_90"] <= predictions["prediction_upper_90"]).all()
    report = (run_dir / "PHASE5_FORECAST_REPORT.md").read_text(encoding="utf-8")
    assert "chronological 70% train / 15% validation / 15% test" in report
    assert "Prediction-interval test coverage" in report
    assert "Coverage review" in report
    assert "Minimum empirical coverage" in report
    skill = pd.read_csv(run_dir / "forecast_skill_vs_baselines.csv")
    assert {
        "paired_test_n_vs_persistence",
        "paired_test_n_vs_rolling_1h",
        "paired_test_n_vs_seasonal_naive",
        "paired_model_mae_vs_persistence",
        "paired_model_mae_vs_rolling_1h",
        "paired_model_mae_vs_seasonal_naive",
        "test_model_mae_all_valid_targets",
    }.issubset(skill.columns)
    assert (skill[["paired_test_n_vs_persistence", "paired_test_n_vs_rolling_1h", "paired_test_n_vs_seasonal_naive"]] > 0).all().all()


def test_real_zoo_park_source_builds_forecast_features():
    from app.data_pipeline.config import RAW_DIR, load_registry
    from app.data_pipeline.pollutants import parse_pollutant_file
    from app.forecasting.features import build_supervised_data

    station_cfg = next(item for item in load_registry() if item["station"] == "Zoo Park")
    source_path = RAW_DIR / station_cfg["new_file"]
    frame, summary, quarantine = parse_pollutant_file(source_path, station_cfg, station_cfg["new_resource_id"])
    assert summary["valid_timestamp_rows"] == 70_176
    assert quarantine.empty
    supervised = build_supervised_data(frame, "Zoo Park", "24h", 96)
    assert len(supervised.samples) > 55_000
    assert supervised.samples["target_timestamp_utc"].gt(supervised.samples["origin_timestamp_utc"]).all()
    assert all("origin_" in name or "pm25_" in name or name.startswith("target_") for name in supervised.feature_columns)
