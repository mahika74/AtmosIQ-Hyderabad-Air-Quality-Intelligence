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

from app.eda.analysis import EDAError, load_phase3_frames, run_phase4, verify_phase4_outputs  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Run AtmosIQ Phase 4 exploratory data analysis.")
    parser.add_argument("--check-import", action="store_true", help="check the backend EDA import path")
    parser.add_argument("--preflight", action="store_true", help="verify Phase 3 Parquet and source manifests")
    parser.add_argument("--verify-outputs", action="store_true", help="verify all published Phase 4 tables and charts")
    args = parser.parse_args()

    if args.check_import:
        print("AtmosIQ Phase 4 import check: OK")
        print(f"Project root: {PROJECT_ROOT}")
        print(f"Backend path: {BACKEND_DIR}")
        return 0

    if args.verify_outputs:
        try:
            result = verify_phase4_outputs()
        except Exception as exc:
            print(f"Phase 4 output verification failed: {type(exc).__name__}: {exc}")
            return 2
        print("AtmosIQ Phase 4 output verification: OK")
        print(f"Verified report/table/manifest/chart files: {result['verified_output_files']}")
        print(f"Verified PNG charts: {result['verified_charts']} / 8")
        return 0

    if args.preflight:
        try:
            pollutant, historical, provenance = load_phase3_frames()
        except Exception as exc:
            print(f"Phase 4 preflight failed: {type(exc).__name__}: {exc}")
            print("No Phase 4 reports or charts were changed.")
            return 2
        print("AtmosIQ Phase 4 input preflight: OK")
        print(f"Phase 3 run: {provenance['phase3_run_id']}")
        print(f"Original source files verified: {provenance['source_files_verified']} / 8")
        print(f"Pollutant observations: {len(pollutant):,}")
        print(f"Historical AQI observations: {len(historical):,}")
        return 0

    try:
        summary = run_phase4()
    except Exception as exc:
        report_parent = PROJECT_ROOT / "data" / "reports"
        report_parent.mkdir(parents=True, exist_ok=True)
        log_path = report_parent / "phase4_error.log"
        log_path.write_text(
            f"Failure time (UTC): {datetime.now(timezone.utc).isoformat()}\n"
            f"Error type: {type(exc).__name__}\nError: {exc}\n\n{traceback.format_exc()}",
            encoding="utf-8",
        )
        print(f"PHASE 4 DID NOT COMPLETE: {type(exc).__name__}: {exc}")
        print(f"Diagnostic: {log_path.relative_to(PROJECT_ROOT)}")
        print("Phase 3 curated data and original source CSVs were not modified.")
        return 2

    print("\n=============================================")
    print("ATMOSIQ — PHASE 4 EDA COMPLETED")
    print("=============================================")
    print(f"Pollutant observations analysed : {summary['pollutant_observations_analysed']:,}")
    print(f"Historical AQI observations     : {summary['historical_aqi_observations_analysed']:,}")
    print(f"Monitoring stations             : {summary['station_count']}")
    print(f"Valid PM2.5 observations        : {summary['pm25_valid_observations']:,}")
    print(f"Valid PM10 observations         : {summary['pm10_valid_observations']:,}")
    print(f"Generated tables and charts     : {len(summary['outputs'])}")
    print("\nReport: data\\reports\\phase4\\PHASE4_EDA_REPORT.md")
    print("Original source CSVs and Phase 3 Parquet products were not modified.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
