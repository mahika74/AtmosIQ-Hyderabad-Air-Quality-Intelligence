from __future__ import annotations

import json
import shutil
from pathlib import Path

import pandas as pd
import pytest

from app.data_pipeline.config import RAW_DIR, load_registry
from app.data_pipeline.historical_aqi import parse_historical_aqi
from app.data_pipeline.io_utils import file_hashes
from app.eda import analysis
from app.data_pipeline.pollutants import parse_pollutant_file
from app.eda.analysis import run_phase4, verify_phase4_outputs


@pytest.fixture(scope="module")
def real_source_frames():
    registry = load_registry()
    historical_frames = []
    pollutant_frames = []
    before = {}
    for station in registry:
        hist_path = RAW_DIR / station["historical_file"]
        pollutant_path = RAW_DIR / station["new_file"]
        before[hist_path.name] = file_hashes(hist_path)
        before[pollutant_path.name] = file_hashes(pollutant_path)
        hist, hist_summary, hist_issues = parse_historical_aqi(
            hist_path, station["station"], station["historical_resource_id"]
        )
        modern, modern_summary, quarantine = parse_pollutant_file(
            pollutant_path, station, station["new_resource_id"]
        )
        assert hist_summary["parse_issue_count"] == 0
        assert not hist_issues
        assert modern_summary["valid_timestamp_rows"] == 70_176
        assert quarantine.empty
        historical_frames.append(hist)
        pollutant_frames.append(modern)
    historical = pd.concat(historical_frames, ignore_index=True)
    pollutant = pd.concat(pollutant_frames, ignore_index=True)
    return historical, pollutant, before


def test_phase4_runs_against_all_eight_real_csvs_and_writes_every_report_and_chart(real_source_frames, tmp_path, monkeypatch):
    historical, pollutant, before = real_source_frames
    output_dir = tmp_path / "reports" / "phase4"
    output_dir.mkdir(parents=True)
    (output_dir / "stale_previous_report.txt").write_text("This should be replaced only after a successful run.", encoding="utf-8")
    registry = load_registry()
    source_records = []
    for station in registry:
        for key in ("historical_file", "new_file"):
            path = RAW_DIR / station[key]
            source_records.append({"source_file": path.name, **file_hashes(path)})
    provenance = {
        "phase3_run_id": "verified-phase3-fixture",
        "source_files_verified": 8,
        "source_files": source_records,
    }
    monkeypatch.setattr(analysis, "REPORT_DIR", output_dir)
    monkeypatch.setattr(analysis, "load_phase3_frames", lambda: (pollutant, historical, provenance))

    summary = run_phase4()

    assert summary["status"] == "completed_with_review_flags"
    assert summary["pollutant_observations_analysed"] == 280_704
    assert summary["historical_aqi_observations_analysed"] == 79_545
    assert summary["pm25_valid_observations"] == 229_790
    assert summary["pm10_valid_observations"] == 228_911
    assert summary["station_count"] == 4
    assert summary["missing_values_imputed"] is False
    assert summary["historical_aqi_merged_with_pollutants"] is False
    assert summary["models_trained"] is False

    required_files = [
        "PHASE4_EDA_REPORT.md",
        "phase4_summary.json",
        "phase4_manifest.json",
        "pollutant_descriptive_statistics.csv",
        "station_comparison_pm25_pm10.csv",
        "sensor_resolution_review.csv",
        "daily_pollutant_summary_ist.csv",
        "hour_of_day_profile_ist.csv",
        "day_of_week_profile_ist.csv",
        "monthly_pollutant_summary_ist.csv",
        "month_of_year_profile_ist.csv",
        "weekday_weekend_comparison_ist.csv",
        "pollutant_correlations_by_station.csv",
        "weather_relationships_by_station.csv",
        "cross_station_same_timestamp_associations.csv",
        "feature_missingness_by_station.csv",
        "quality_flag_summary.csv",
        "historical_aqi_overall_summary.csv",
        "historical_aqi_yearly_summary.csv",
        "historical_aqi_monthly_summary.csv",
        "historical_aqi_hour_of_day_profile.csv",
    ]
    for name in required_files:
        path = output_dir / name
        assert path.is_file(), name
        assert path.stat().st_size > 0, name

    charts = sorted((output_dir / "charts").glob("*.png"))
    assert len(charts) == 8
    assert all(path.stat().st_size > 5_000 for path in charts)
    assert not (output_dir / "stale_previous_report.txt").exists()
    verification = verify_phase4_outputs()
    assert verification["verified_charts"] == 8

    report = (output_dir / "PHASE4_EDA_REPORT.md").read_text(encoding="utf-8")
    assert "India Standard Time" in report
    assert "do **not** establish physical causation" in report
    assert "Historical AQI" in report

    manifest = json.loads((output_dir / "phase4_manifest.json").read_text(encoding="utf-8"))
    assert len(manifest["output_hashes"]) == len(required_files) + len(charts) - 1  # manifest hashes all but itself
    assert manifest["phase3_provenance"]["source_files_verified"] == 8

    after = {name: file_hashes(RAW_DIR / name) for name in before}
    assert before == after


def test_monthly_temporal_coverage_contains_boundary_days_without_full_day_denominator(real_source_frames):
    historical, pollutant, _ = real_source_frames
    from app.eda.analysis import temporal_summaries
    result = temporal_summaries(pollutant)
    daily = result["daily"]
    first_day = daily.loc[daily["local_date"] == daily["local_date"].min()]
    last_day = daily.loc[daily["local_date"] == daily["local_date"].max()]
    assert len(first_day) == 4 and len(last_day) == 4
    assert first_day["expected_slots"].nunique() == 1
    assert last_day["expected_slots"].nunique() == 1
    assert int(first_day["expected_slots"].iloc[0]) < 96
    assert int(last_day["expected_slots"].iloc[0]) < 96
    monthly = result["monthly"]
    assert monthly["is_partial_calendar_month"].any()
    month_of_year = result["month_of_year"]
    january = month_of_year.loc[month_of_year["local_month_number"] == 1]
    assert not january.empty
    assert january["complete_months_included"].eq(1).all()
