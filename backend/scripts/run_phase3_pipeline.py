from __future__ import annotations

import argparse
import sys
import tempfile
import traceback
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd


# Resolve paths from this file rather than the shell's current working directory.
PROJECT_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = PROJECT_ROOT / "backend"
if not BACKEND_DIR.is_dir():
    raise SystemExit(f"AtmosIQ backend directory was not found: {BACKEND_DIR}")

# When Python executes a script by filename, sys.path[0] is backend/scripts.
# The `app` package lives one directory above that, in backend/app.
backend_path = str(BACKEND_DIR)
if backend_path not in sys.path:
    sys.path.insert(0, backend_path)

# Import after the path has been resolved. This import is also exercised by
# the --check-import option and the Windows launcher before any data is written.
from app.data_pipeline.pipeline import _verify_sources, run_pipeline  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the AtmosIQ Phase 3 data engineering pipeline.")
    parser.add_argument(
        "--check-import",
        action="store_true",
        help="verify that the backend package can be imported from any working directory",
    )
    parser.add_argument(
        "--preflight",
        action="store_true",
        help="verify dependencies, a real Parquet round-trip, and all original source checksums",
    )
    args = parser.parse_args()

    if args.check_import:
        print("AtmosIQ backend import check: OK")
        print(f"Project root: {PROJECT_ROOT}")
        print(f"Backend path: {BACKEND_DIR}")
        return 0

    if args.preflight:
        try:
            import pyarrow
            with tempfile.TemporaryDirectory(prefix="atmosiq_parquet_preflight_") as temp_dir:
                probe_path = Path(temp_dir) / "parquet_preflight.parquet"
                probe = pd.DataFrame({"value": [1, None, 3], "label": ["a", "b", "c"]})
                probe.to_parquet(probe_path, index=False, engine="pyarrow", compression="zstd")
                restored = pd.read_parquet(probe_path, engine="pyarrow")
                pd.testing.assert_frame_equal(probe, restored)
            source_records = _verify_sources()
        except Exception as exc:
            print(f"Phase 3 preflight failed: {type(exc).__name__}: {exc}")
            print("No curated outputs were written. Original CSV files remain unchanged.")
            return 2
        print("AtmosIQ preflight: OK")
        print(f"Python: {sys.version.split()[0]}")
        print(f"Pandas: {pd.__version__}")
        print(f"PyArrow: {pyarrow.__version__}")
        print(f"Original source files verified: {len(source_records)} / 8")
        print("Parquet write/read verification: passed")
        return 0

    try:
        summary = run_pipeline()
    except Exception as exc:  # Write an actionable diagnostic without dumping a traceback in the console.
        report_dir = PROJECT_ROOT / "data" / "reports" / "phase3"
        report_dir.mkdir(parents=True, exist_ok=True)
        log_path = report_dir / "phase3_error.log"
        log_path.write_text(
            f"Failure time (UTC): {datetime.now(timezone.utc).isoformat()}\n"
            f"Error type: {type(exc).__name__}\n"
            f"Error: {exc}\n\n"
            + traceback.format_exc(),
            encoding="utf-8",
        )
        print(f"PHASE 3 DID NOT COMPLETE: {type(exc).__name__}: {exc}")
        print(f"Diagnostic log: {log_path.relative_to(PROJECT_ROOT)}")
        print("Original source CSVs were not modified.")
        return 2

    print("\n=============================================")
    print("ATMOSIQ — PHASE 3 DATA ENGINEERING COMPLETED")
    print("=============================================")
    print(f"Verified source files      : {summary['source_files_verified']}")
    print(f"Historical AQI observations: {summary['historical_aqi_observations']:,}")
    print(f"15-minute pollutant rows   : {summary['pollutant_observations']:,}")
    print(f"Valid PM2.5 readings       : {summary['pm25_valid_observations']:,}")
    print(f"Valid PM10 readings        : {summary['pm10_valid_observations']:,}")
    print("\nGenerated files:")
    print("  data\\processed\\historical_aqi\\hourly_aqi.parquet")
    print("  data\\processed\\pollutant_observations\\pollutant_observations.parquet")
    print("  data\\reports\\phase3\\PHASE3_DATA_ENGINEERING_REPORT.md")
    print("Original CSVs were not modified. No imputation or model training was performed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
