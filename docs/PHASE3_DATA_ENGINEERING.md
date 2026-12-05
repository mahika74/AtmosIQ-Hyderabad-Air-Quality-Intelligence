# AtmosIQ — Phase 3 Data Engineering Specification

## Goal

Turn the eight Phase 2-verified original source CSVs into two reproducible, typed Parquet data products. The original CSVs remain immutable.

## Data products

### Historical hourly AQI (2017–2023)

- Parse the source matrix's `Year,YYYY` markers, `Month-YYYY` headers, day rows and 24 hourly cells.
- Reconstruct timestamp from source year/month/day/hour.
- Keep timestamps timezone-naive with `unresolved_source_timezone` metadata. No silent IST/UTC assumption.
- Keep the index value as `aqi` in `index_points`; never rename it PM2.5.
- Do not combine this AQI dataset with modern pollutant concentrations.

Output: `data/processed/historical_aqi/hourly_aqi.parquet`.

### 15-minute pollutant observations (2024–2025)

- Validate required columns and the source Station ID for each file.
- Parse `Timestamp` as UTC-aware because the source encodes `+0000`.
- Exclude only the explicit `Station ID=2025` footer row where all other columns are blank.
- Retain all valid timestamp rows, even when pollutants are missing.
- Keep pollutant fields in the source-reported units. In particular, NOx is ppb and CO is mg/m³; do not convert them without a documented method.
- Preserve nulls. No fill, interpolation, aggregation, or resampling.

Output: `data/processed/pollutant_observations/pollutant_observations.parquet`.

## Integrity and safety

- Every raw file is checked against its Phase 2 expected byte length, SHA-256 and catalogue MD5 before processing.
- Any checksum mismatch or missing raw file blocks the pipeline before curated output is written.
- Non-footer rows with invalid timestamps are quarantined with source row numbers.
- Duplicate station/time keys block processing rather than being silently dropped.
- 99.9th-percentile tail markers, negative PM values, and PM2.5>PM10 are review-only signals; they never remove or cap observations.
- Raw source CSVs are never modified.

## Outputs

- `file_level_summary.csv`
- `station_coverage.csv`
- `feature_coverage_by_station.csv`
- `quality_review_summary.csv`
- `source_integrity.csv`
- `data_dictionary.csv`
- `pipeline_summary.json`
- `pipeline_run_manifest.json`
- `PHASE3_DATA_ENGINEERING_REPORT.md`
- `invalid_timestamp_quarantine.csv` and `historical_parse_issues.csv` only when issues exist

## Run

From the project root, double-click `RUN_PHASE3.bat`. It creates/uses `.venv`, installs dependencies (including PyArrow), executes tests, then builds the outputs.

## Not in Phase 3

No model training, train/test splitting, feature imputation, AQI calculation, weather joins, historical/modern merge, station interpolation or coordinate inference. These are later-phase activities requiring separate validation.
