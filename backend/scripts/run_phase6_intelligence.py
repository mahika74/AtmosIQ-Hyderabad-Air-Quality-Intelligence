from __future__ import annotations

import argparse
import json
import sys
import traceback
from datetime import datetime, timezone
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = PROJECT_ROOT / "backend"
if not BACKEND_DIR.is_dir():
    raise SystemExit(f"AtmosIQ backend directory was not found: {BACKEND_DIR}")
backend_path = str(BACKEND_DIR)
if backend_path not in sys.path:
    sys.path.insert(0, backend_path)

from app.data_pipeline.config import PROJECT_ROOT as DATA_PROJECT_ROOT  # noqa: E402
from app.eda.analysis import load_phase3_frames  # noqa: E402
from app.forecasting.pipeline import verify_phase5_outputs  # noqa: E402
from app.intelligence.pipeline import Phase6Error, run_phase6, verify_phase6_outputs  # noqa: E402
from app.intelligence.config import REPORT_DIR  # noqa: E402


def _preflight() -> dict:
    import joblib
    import matplotlib
    import numpy
    import pandas
    import pyarrow
    import scipy
    import sklearn

    pollutant, _historical, phase3 = load_phase3_frames()
    phase5 = verify_phase5_outputs()
    prediction_file = REPORT_DIR.parent / "phase5" / "runs" / phase5["run_id"] / "forecast_test_predictions.csv"
    if not prediction_file.is_file():
        raise Phase6Error(f"Phase 5 out-of-sample prediction ledger is missing: {prediction_file}")
    rows = sum(1 for _ in prediction_file.open("r", encoding="utf-8")) - 1
    if rows <= 0:
        raise Phase6Error("Phase 5 prediction ledger has no rows.")
    return {
        "python": sys.version.split()[0],
        "pandas": pandas.__version__,
        "numpy": numpy.__version__,
        "pyarrow": pyarrow.__version__,
        "scipy": scipy.__version__,
        "scikit_learn": sklearn.__version__,
        "joblib": joblib.__version__,
        "matplotlib": matplotlib.__version__,
        "phase3_run_id": phase3.get("phase3_run_id"),
        "phase3_source_files_verified": phase3.get("source_files_verified"),
        "pollutant_observations": len(pollutant),
        "phase5_run_id": phase5["run_id"],
        "phase5_prediction_rows": rows,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Run AtmosIQ Phase 6 original intelligence features.")
    parser.add_argument("--check-import", action="store_true")
    parser.add_argument("--preflight", action="store_true")
    parser.add_argument("--verify-outputs", action="store_true")
    args = parser.parse_args()

    if args.check_import:
        print("AtmosIQ Phase 6 import check: OK")
        print(f"Project root: {PROJECT_ROOT}")
        print(f"Backend path: {BACKEND_DIR}")
        return 0

    if args.preflight:
        try:
            result = _preflight()
        except Exception as exc:
            print(f"Phase 6 preflight failed: {type(exc).__name__}: {exc}")
            print("No Phase 6 outputs were changed.")
            return 2
        print("AtmosIQ Phase 6 preflight: OK")
        for key, value in result.items():
            print(f"{key}: {value}")
        return 0

    if args.verify_outputs:
        try:
            result = verify_phase6_outputs()
        except Exception as exc:
            print(f"Phase 6 output verification failed: {type(exc).__name__}: {exc}")
            return 2
        print("AtmosIQ Phase 6 output verification: OK")
        print(f"Run ID: {result['run_id']}")
        print(f"Verified artifacts: {result['verified_outputs']}")
        print(f"Charts: {result['charts']}")
        return 0

    try:
        summary = run_phase6()
        verification = verify_phase6_outputs()
    except Exception as exc:
        REPORT_DIR.mkdir(parents=True, exist_ok=True)
        log_path = REPORT_DIR / "phase6_error.log"
        log_path.write_text(
            f"Failure time (UTC): {datetime.now(timezone.utc).isoformat()}\n"
            f"Error type: {type(exc).__name__}\nError: {exc}\n\n{traceback.format_exc()}",
            encoding="utf-8",
        )
        print(f"PHASE 6 DID NOT COMPLETE: {type(exc).__name__}: {exc}")
        print(f"Diagnostic: {log_path.relative_to(PROJECT_ROOT)}")
        print("Original CSVs, Phase 3 Parquet data and Phase 5 model artifacts were not modified by Phase 6.")
        return 2

    print("\n=============================================")
    print("ATMOSIQ — PHASE 6 ORIGINAL INTELLIGENCE COMPLETE")
    print("=============================================")
    print(f"Anomaly observations : {summary['anomaly_observation_count']:,}")
    print(f"Event candidates     : {summary['event_candidate_count']:,}")
    print(f"Forecast rows checked: {summary['forecast_prediction_rows_evaluated']:,}")
    print(f"Verified artifacts   : {verification['verified_outputs']}")
    print("\nReport: data\\reports\\phase6\\PHASE6_INTELLIGENCE_REPORT.md")
    print("Summary: data\\reports\\phase6\\phase6_summary.json")
    print("Station coordinates remain external reference candidates; no interpolation was performed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
