# AtmosIQ Phase 3 — Final Test-Harness Correction

## Cause of the reported failure

The full-pipeline integration test placed a fake `ModuleType("pyarrow")` into `sys.modules` to bypass the Parquet dependency preflight while replacing the Parquet writer. On Pandas 3.x, source CSV parsing creates Arrow-backed string arrays. During comparison, Pandas imports `pyarrow.types`; the fake module had no `types` API and caused the integration test to fail.

This was a test-isolation defect. It was not caused by the user's CSV data, the installed PyArrow wheel, or the production Parquet writer.

## Correction

- Added `pipeline._require_pyarrow()` as the single dependency-preflight boundary.
- The isolated integration test now patches that function and the writer; it does not inject or replace `pyarrow` in `sys.modules`.
- Added a regression test for the actionable missing-PyArrow error.
- Added a real full-pipeline Parquet round-trip test that executes when PyArrow is installed. It reads both actual Parquet outputs back and checks row counts, PM coverage counts, key columns, report output, and unchanged raw-file hashes.
- The Windows release launcher installs the pinned `pyarrow==24.0.0` requirement before tests and execution.

## Expected behavior on Windows

With dependencies installed by `RUN_PHASE3.bat`, Pandas uses the actual PyArrow package. The test suite does not substitute a fake PyArrow module. The launcher runs the real Parquet preflight before the tests and runs the data pipeline only after all checks pass.
