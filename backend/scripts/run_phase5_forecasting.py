from __future__ import annotations

import argparse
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

from app.forecasting.pipeline import Phase5Error, run_phase5, verify_phase5_outputs  # noqa: E402


def _preflight() -> dict:
    import joblib
    import matplotlib
    import numpy
    import pandas
    import pyarrow
    import scipy
    import sklearn

    from app.eda.analysis import load_phase3_frames

    pollutant, _historical, provenance = load_phase3_frames()
    if len(pollutant) != 280_704:
        raise Phase5Error(f"Expected 280,704 Phase 3 pollutant observations; found {len(pollutant):,}.")
    if provenance.get("source_files_verified") != 8:
        raise Phase5Error("Phase 3 provenance did not verify all eight original CSV source files.")
    return {
        "python": sys.version.split()[0],
        "pandas": pandas.__version__,
        "numpy": numpy.__version__,
        "pyarrow": pyarrow.__version__,
        "scikit_learn": sklearn.__version__,
        "scipy": scipy.__version__,
        "joblib": joblib.__version__,
        "matplotlib": matplotlib.__version__,
        "source_files_verified": provenance["source_files_verified"],
        "pollutant_observations": len(pollutant),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Run AtmosIQ Phase 5 PM2.5 forecasting experiments.")
    parser.add_argument("--check-import", action="store_true")
    parser.add_argument("--preflight", action="store_true")
    parser.add_argument("--verify-outputs", action="store_true")
    args = parser.parse_args()

    if args.check_import:
        print("AtmosIQ Phase 5 import check: OK")
        print(f"Project root: {PROJECT_ROOT}")
        print(f"Backend path: {BACKEND_DIR}")
        return 0

    if args.preflight:
        try:
            result = _preflight()
        except Exception as exc:
            print(f"Phase 5 preflight failed: {type(exc).__name__}: {exc}")
            print("No Phase 5 models or reports were created.")
            return 2
        print("AtmosIQ Phase 5 preflight: OK")
        for key, value in result.items():
            print(f"{key}: {value}")
        return 0

    if args.verify_outputs:
        try:
            result = verify_phase5_outputs()
        except Exception as exc:
            print(f"Phase 5 output verification failed: {type(exc).__name__}: {exc}")
            return 2
        print("AtmosIQ Phase 5 output verification: OK")
        print(f"Run ID: {result['run_id']}")
        print(f"Verified artifacts: {result['verified_outputs']}")
        print(f"Trained models: {result['models']}")
        return 0

    try:
        summary = run_phase5()
        verification = verify_phase5_outputs()
    except Exception as exc:
        report_dir = PROJECT_ROOT / "data" / "reports" / "phase5"
        report_dir.mkdir(parents=True, exist_ok=True)
        log_path = report_dir / "phase5_error.log"
        log_path.write_text(
            f"Failure time (UTC): {datetime.now(timezone.utc).isoformat()}\n"
            f"Error type: {type(exc).__name__}\nError: {exc}\n\n{traceback.format_exc()}",
            encoding="utf-8",
        )
        print(f"PHASE 5 DID NOT COMPLETE: {type(exc).__name__}: {exc}")
        print(f"Diagnostic: {log_path.relative_to(PROJECT_ROOT)}")
        print("Original CSVs and Phase 3 Parquet inputs were not modified by model training.")
        return 2

    print("\n=============================================")
    print("ATMOSIQ — PHASE 5 FORECAST MODELLING COMPLETE")
    print("=============================================")
    print(f"Stations modelled       : {summary['station_count']}")
    print(f"Forecast horizons       : {', '.join(summary['horizons'])}")
    print(f"Candidate models trained: {summary['candidate_models_trained']}")
    print(f"Test combinations better than persistence: {summary['test_skill_positive_station_horizons']}/{summary['test_station_horizon_combinations']}")
    print(f"Verified output artifacts: {verification['verified_outputs']}")
    print("\nReport: data\\reports\\phase5\\PHASE5_FORECAST_REPORT.md")
    print("Summary: data\\reports\\phase5\\phase5_summary.json")
    print("Models and detailed outputs: data\\reports\\phase5\\runs\\<run_id>\\")
    print("Models are research candidates; none is automatically promoted to production.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
