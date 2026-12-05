from __future__ import annotations

from pathlib import Path
import pandas as pd
import pytest

from app.data_pipeline.config import RAW_DIR, load_registry
from app.data_pipeline.historical_aqi import parse_historical_aqi
from app.data_pipeline.pollutants import parse_pollutant_file
from app.data_pipeline.io_utils import file_hashes


@pytest.fixture(scope="module")
def parsed_sources():
    registry = load_registry()
    before = {}
    historical = {}
    pollutants = {}
    summaries = {}
    for item in registry:
        for key in ("historical_file", "new_file"):
            path = RAW_DIR / item[key]
            before[path.name] = file_hashes(path)
        hist, hist_summary, hist_issues = parse_historical_aqi(
            RAW_DIR / item["historical_file"], item["station"], item["historical_resource_id"]
        )
        modern, modern_summary, quarantine = parse_pollutant_file(
            RAW_DIR / item["new_file"], item, item["new_resource_id"]
        )
        historical[item["station"]] = hist
        pollutants[item["station"]] = modern
        summaries[item["station"]] = {
            "historical": hist_summary, "modern": modern_summary,
            "historical_issues": hist_issues, "quarantine": quarantine,
        }
    after = {name: file_hashes(RAW_DIR / name) for name in before}
    return {"historical": historical, "pollutants": pollutants, "summaries": summaries, "before": before, "after": after}


def test_historical_parser_reconstructs_known_hourly_aqi_counts(parsed_sources):
    expected = {"ECIL Kapra": 11204, "IITH Kandi": 11095, "New Malakpet": 11533, "Zoo Park": 45713}
    assert {k: len(v) for k, v in parsed_sources["historical"].items()} == expected
    assert sum(expected.values()) == 79545
    for frame in parsed_sources["historical"].values():
        assert frame["timestamp"].notna().all()
        assert frame["timestamp"].duplicated().sum() == 0
        assert set(frame["timezone_status"]) == {"unresolved_source_timezone"}
        assert frame["aqi"].notna().all()


def test_historical_aqi_is_not_relabelled_as_pm25(parsed_sources):
    frame = parsed_sources["historical"]["Zoo Park"]
    assert "aqi" in frame.columns
    assert "pm25_ug_m3" not in frame.columns


def test_modern_parsers_exclude_only_known_footer_and_preserve_utc(parsed_sources):
    for station, frame in parsed_sources["pollutants"].items():
        summary = parsed_sources["summaries"][station]["modern"]
        assert len(frame) == 70176
        assert summary["footer_rows_excluded"] == 1
        assert summary["invalid_timestamp_rows_quarantined"] == 0
        assert str(frame["timestamp_utc"].dt.tz) == "UTC"
        assert frame["timestamp_utc"].is_monotonic_increasing
        assert frame["timestamp_utc"].diff().dropna().eq(pd.Timedelta(minutes=15)).all()
        assert parsed_sources["summaries"][station]["quarantine"].empty


def test_modern_station_ids_match_source_registry(parsed_sources):
    expected = {"ECIL Kapra": "site_5596", "IITH Kandi": "site_5597", "New Malakpet": "site_5595", "Zoo Park": "site_298"}
    for station, frame in parsed_sources["pollutants"].items():
        assert set(frame["station_id"]) == {expected[station]}


def test_modern_pm_coverage_reproduces_phase2_values(parsed_sources):
    expected = {"ECIL Kapra": (83.30, 82.99), "IITH Kandi": (69.13, 68.92), "New Malakpet": (84.94, 84.74), "Zoo Park": (90.08, 89.55)}
    for station, values in expected.items():
        summary = parsed_sources["summaries"][station]["modern"]
        assert summary["pm25_coverage_pct"] == values[0]
        assert summary["pm10_coverage_pct"] == values[1]


def test_missing_measurements_are_not_imputed(parsed_sources):
    expected = {"ECIL Kapra": (11722, 11939), "IITH Kandi": (21660, 21811), "New Malakpet": (10570, 10710), "Zoo Park": (6962, 7333)}
    for station, (pm25_missing, pm10_missing) in expected.items():
        frame = parsed_sources["pollutants"][station]
        assert frame["pm25_ug_m3"].isna().sum() == pm25_missing
        assert frame["pm10_ug_m3"].isna().sum() == pm10_missing


def test_zoo_park_integer_resolution_is_preserved(parsed_sources):
    summary = parsed_sources["summaries"]["Zoo Park"]["modern"]
    values = parsed_sources["pollutants"]["Zoo Park"]["pm25_ug_m3"].dropna()
    assert (values % 1 == 0).all()
    assert summary["pm25_integer_value_pct"] == 100.0
    assert summary["pm25_adjacent_repeat_pct"] is not None


def test_raw_files_remain_byte_identical_after_parsing(parsed_sources):
    assert parsed_sources["before"] == parsed_sources["after"]


def test_parquet_round_trip_when_pyarrow_is_available(tmp_path):
    pytest.importorskip("pyarrow")
    from app.data_pipeline.io_utils import write_parquet_atomic
    frame = pd.DataFrame({"value": [1.0, None, 3.0], "label": ["a", "b", "c"]})
    path = tmp_path / "roundtrip.parquet"
    write_parquet_atomic(frame, path)
    loaded = pd.read_parquet(path)
    pd.testing.assert_frame_equal(frame, loaded)


def test_missing_run_metric_counts_contiguous_15_minute_slots():
    from app.data_pipeline.pollutants import _longest_missing_run
    timestamps = pd.Series(pd.date_range("2024-01-01", periods=8, freq="15min", tz="UTC"))
    values = pd.Series([1.0, None, None, None, 2.0, None, None, 3.0])
    result = _longest_missing_run(values, timestamps)
    assert result["slots"] == 3
    assert result["hours"] == 0.75
    assert result["start_utc"] == "2024-01-01T00:15:00+00:00"
    assert result["end_utc"] == "2024-01-01T00:45:00+00:00"


def test_feature_coverage_uses_canonical_field_names():
    from app.data_pipeline.pipeline import _feature_coverage
    sample = pd.DataFrame({
        "station_name": ["A", "A"],
        "pm25_ug_m3": [10.0, None],
        "pm10_ug_m3": [20.0, 30.0],
        "no_ug_m3": [1.0, 2.0],
    })
    result = _feature_coverage(sample)
    pm25 = result.loc[result["feature"] == "pm25_ug_m3"].iloc[0]
    assert pm25["valid_count"] == 1
    assert pm25["missing_count"] == 1
    assert pm25["coverage_pct"] == 50.0


def test_require_pyarrow_reports_missing_dependency_without_faking_module(monkeypatch):
    import builtins
    from app.data_pipeline import pipeline
    from app.data_pipeline.io_utils import PipelineError

    original_import = builtins.__import__

    def import_without_pyarrow(name, *args, **kwargs):
        if name == "pyarrow":
            raise ImportError("simulated missing dependency")
        return original_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", import_without_pyarrow)
    with pytest.raises(PipelineError, match="PyArrow is required for Parquet outputs"):
        pipeline._require_pyarrow()


def test_full_real_parquet_pipeline_round_trip_when_pyarrow_is_available(monkeypatch, tmp_path):
    """Run both real data pipelines and verify actual Parquet files with PyArrow."""
    pytest.importorskip("pyarrow")
    from app.data_pipeline import pipeline
    from app.data_pipeline.config import PROJECT_ROOT, RAW_DIR
    from app.data_pipeline.io_utils import file_hashes

    output_root = tmp_path / "phase3_real_parquet"
    raw_before = {path.name: file_hashes(path) for path in sorted(RAW_DIR.glob("*.csv"))}
    assert len(raw_before) == 8

    monkeypatch.setattr(pipeline, "PROCESSED_DIR", output_root / "processed")
    monkeypatch.setattr(pipeline, "REPORT_DIR", output_root / "reports")

    summary = pipeline.run_pipeline()
    historical_path = output_root / "processed" / "historical_aqi" / "hourly_aqi.parquet"
    pollutant_path = output_root / "processed" / "pollutant_observations" / "pollutant_observations.parquet"
    historical = pd.read_parquet(historical_path, engine="pyarrow")
    pollutant = pd.read_parquet(pollutant_path, engine="pyarrow")

    assert len(historical) == 79_545
    assert len(pollutant) == 280_704
    assert summary["source_files_verified"] == 8
    assert summary["pm25_valid_observations"] == 229_790
    assert summary["pm10_valid_observations"] == 228_911
    assert historical["aqi"].notna().all()
    assert "pm25_ug_m3" not in historical.columns
    assert pollutant["timestamp_utc"].notna().all()
    assert (output_root / "reports" / "PHASE3_DATA_ENGINEERING_REPORT.md").is_file()
    assert (output_root / "reports" / "pipeline_run_manifest.json").is_file()

    raw_after = {path.name: file_hashes(path) for path in sorted(RAW_DIR.glob("*.csv"))}
    assert raw_before == raw_after
