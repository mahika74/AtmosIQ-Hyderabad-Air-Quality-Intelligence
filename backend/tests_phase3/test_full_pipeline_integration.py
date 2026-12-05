from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

from app.data_pipeline import pipeline
from app.data_pipeline.config import PROJECT_ROOT, RAW_DIR
from app.data_pipeline.io_utils import file_hashes


def test_full_pipeline_processes_real_sources_and_writes_all_reports(monkeypatch):
    """Exercise the whole real-data pipeline while isolating only the Parquet writer.

    The separate Parquet round-trip test verifies the real PyArrow engine when installed.
    This test validates source parsing, checksum checks, transformations, report generation,
    manifests and output path handling without requiring PyArrow in offline build environments.
    """
    test_root = PROJECT_ROOT / "data" / ".phase3_test_validation"
    if test_root.exists():
        shutil.rmtree(test_root)

    raw_before = {path.name: file_hashes(path) for path in sorted(RAW_DIR.glob("*.csv"))}
    assert len(raw_before) == 8

    monkeypatch.setattr(pipeline, "PROCESSED_DIR", test_root / "processed")
    monkeypatch.setattr(pipeline, "REPORT_DIR", test_root / "reports")
    # Skip only the dependency preflight; the isolated writer below owns this test.
    # Never fake sys.modules["pyarrow"] because Pandas 3.x expects the real Arrow API.
    monkeypatch.setattr(pipeline, "_require_pyarrow", lambda: None)

    def isolated_parquet_writer(frame, output_path: Path):
        output_path.parent.mkdir(parents=True, exist_ok=True)
        temporary = output_path.with_name(output_path.stem + ".test.tmp.parquet")
        temporary.write_bytes(
            f"ISOLATED WRITER TEST\nrows={len(frame)}\ncolumns={len(frame.columns)}".encode("utf-8")
        )
        os.replace(temporary, output_path)
        return {
            "rows": len(frame),
            "columns": len(frame.columns),
            "bytes": output_path.stat().st_size,
        }

    monkeypatch.setattr(pipeline, "write_parquet_atomic", isolated_parquet_writer)

    try:
        summary = pipeline.run_pipeline()

        assert summary["source_files_verified"] == 8
        assert summary["historical_aqi_observations"] == 79_545
        assert summary["pollutant_observations"] == 280_704
        assert summary["pm25_valid_observations"] == 229_790
        assert summary["pm10_valid_observations"] == 228_911
        assert summary["invalid_timestamp_rows_quarantined"] == 0
        assert summary["historical_parse_issues"] == 0
        assert summary["timestamp_grids_identical_across_stations"] is True

        expected_outputs = [
            test_root / "processed" / "historical_aqi" / "hourly_aqi.parquet",
            test_root / "processed" / "pollutant_observations" / "pollutant_observations.parquet",
            test_root / "reports" / "PHASE3_DATA_ENGINEERING_REPORT.md",
            test_root / "reports" / "file_level_summary.csv",
            test_root / "reports" / "station_coverage.csv",
            test_root / "reports" / "feature_coverage_by_station.csv",
            test_root / "reports" / "quality_review_summary.csv",
            test_root / "reports" / "source_integrity.csv",
            test_root / "reports" / "data_dictionary.csv",
            test_root / "reports" / "pipeline_summary.json",
            test_root / "reports" / "pipeline_run_manifest.json",
        ]
        assert all(path.is_file() and path.stat().st_size > 0 for path in expected_outputs)
        assert not (test_root / "reports" / "phase3_error.log").exists()
    finally:
        shutil.rmtree(test_root, ignore_errors=True)

    raw_after = {path.name: file_hashes(path) for path in sorted(RAW_DIR.glob("*.csv"))}
    assert raw_before == raw_after
