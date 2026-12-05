from __future__ import annotations

import hashlib
import sys
from pathlib import Path

import pandas as pd

from app.data_pipeline.config import PROJECT_ROOT, RAW_DIR, load_registry
from app.data_pipeline.pollutants import parse_pollutant_file
from app.intelligence.pipeline import run_phase6_from_frames, verify_phase6_outputs


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def test_phase6_pipeline_processes_all_real_sources_and_writes_verified_outputs(
    synthetic_forecast_predictions, tmp_path
):
    registry = load_registry()
    frames = []
    raw_before = {}
    for station in registry:
        path = RAW_DIR / station["new_file"]
        raw_before[path.name] = _sha256(path)
        frame, summary, quarantine = parse_pollutant_file(path, station, station["new_resource_id"])
        assert quarantine.empty
        assert summary["valid_timestamp_rows"] == 70_176
        frames.append(frame)
    pollutant = pd.concat(frames, ignore_index=True)
    provenance = {"phase3_run_id": "phase3-test-fixture", "source_files_verified": 8}
    output_root = tmp_path / "phase6_reports"
    summary = run_phase6_from_frames(
        pollutant,
        synthetic_forecast_predictions,
        provenance,
        report_root=output_root,
    )
    verified = verify_phase6_outputs(output_root)
    assert summary["pollutant_observations"] == 280_704
    assert summary["station_count"] == 4
    assert summary["forecast_combinations_evaluated"] == 20
    assert verified["charts"] >= 4
    assert (output_root / "PHASE6_INTELLIGENCE_REPORT.md").is_file()
    assert (output_root / "runs" / summary["run_id"] / "station_locations.geojson").is_file()
    for name, expected in raw_before.items():
        assert _sha256(RAW_DIR / name) == expected
