# AtmosIQ — Phase 4: Exploratory Data Analysis

## Objective

Produce reproducible exploratory summaries and visual diagnostics from the validated Phase 3 datasets. Phase 4 is descriptive analysis only; it does not train or evaluate forecasting models.

## Input datasets

1. `data/processed/pollutant_observations/pollutant_observations.parquet` — 280,704 15-minute observations from four stations for 2024–2025.
2. `data/processed/historical_aqi/hourly_aqi.parquet` — 79,545 historical AQI index observations from 2017–2023.

Phase 4 checks the Phase 3 run manifest, all eight source CSV checksums, both Parquet checksums, row counts, station IDs, timestamp uniqueness, station grid alignment and the 15-minute frequency before analysis.

## Analyses

- Distribution and percentile statistics for pollutants and available meteorological fields.
- Daily, local-hour, day-of-week, month, month-of-year and weekday/weekend summaries.
- PM2.5 and PM10 station comparison, including measurement coverage.
- Pairwise Pearson and Spearman associations between co-timed pollutant fields.
- Pairwise weather–PM relationships. Wind direction is handled as a circular variable via sine/cosine transforms.
- Same-timestamp cross-station co-movement. These are not sensor agreement measurements.
- Feature missingness, existing Phase 3 review flags and measurement-resolution diagnostics.
- A separate historical AQI distribution and trend analysis. Historical AQI is never relabelled as PM2.5.

## Time handling

Modern source observations are stored as UTC-aware timestamps. Phase 4 preserves the UTC source field and derives India Standard Time (`Asia/Kolkata`) only for local temporal grouping and charts. The historical AQI source matrix has no timezone metadata; its reconstructed timestamps remain timezone-naive and are explicitly marked unresolved.

Expected slots for daily and hourly summaries are calculated from the actual source timestamp grid. This accounts for partial first/last local days and avoids treating those edge days as full 96-slot days.

## Scientific safeguards

- No imputation, forward filling, interpolation or row deletion.
- No resampling or synthetic observations.
- No aggregation of station measurements into a citywide average.
- No merging of historical AQI with modern pollutant concentrations.
- No unit conversion; Phase 3 source units are retained.
- No automatic deletion/capping of statistical tails, negatives or PM2.5 greater than PM10.
- Correlation does not establish causation; no lagged/future weather information is used.
- Monthly/seasonal patterns cover 2024–2025 only and are not a climatological normal.
- No location coordinates are fabricated and no spatial interpolation is attempted.
- No AQI recalculation, public-health alert or forecasting capability is claimed.

## Outputs

Written to `data/reports/phase4/`:

- `PHASE4_EDA_REPORT.md`
- `phase4_summary.json`
- `phase4_manifest.json` with SHA-256, MD5 and file-size hashes for all generated tables, report and charts
- CSV tables for distributions, temporal profiles, correlations, station co-movement, feature missingness, quality flags and separate historical AQI summaries
- Eight PNG charts in `charts/`

`VERIFY_PHASE4.bat` can be run at any later time to check that generated outputs still match the published manifest.

## Execution

Run `RUN_PHASE4.bat` from the project root on Windows 10/11 with Python 3.11–3.13. It installs the pinned dependencies, verifies a real PyArrow Parquet round-trip, checks the source files, runs Phase 2/3 tests and Phase 4 tests in separate Python processes, rebuilds Phase 3 outputs, runs Phase 4 and verifies all published outputs.

The separate test processes are intentional: the Phase 2/3 integration tests and full Phase 4 visual analysis both parse/hold the complete source dataset. Running their test groups in separate processes releases memory between suites.

## Phase 4 exit criteria

- Both Phase 3 datasets and original raw source files pass manifest/checksum verification.
- Expected row counts and station timestamp grids are valid.
- All Phase 4 summary tables and eight charts are created.
- The output manifest hashes validate.
- Source raw-file checksums match before and after analysis.

Phase 5 forecasting must still establish persistence and seasonal-naive baselines, chronological validation splits and carefully designed forecast horizons. EDA findings alone are not model validation.
