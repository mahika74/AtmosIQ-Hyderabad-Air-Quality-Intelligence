# AtmosIQ — Phase 3 Data Engineering Report

**Run ID:** `20261205T131541609169Z`  
**Status:** `completed_with_review_flags`  
**Generated (UTC):** 2026-12-05T13:15:41.814869+00:00

## Executive summary

- Verified immutable source files: **8/8**
- Curated historical AQI observations: **79,545**
- Curated 15-minute pollutant observations: **280,704**
- Numeric PM2.5 values: **229,790**
- Numeric PM10 values: **228,911**
- Invalid timestamp rows quarantined: **0**
- Historical parse issues: **0**
- Identical 15-minute grids across all stations: **True**

## Station-level missingness and quality review

The full diagnostics are in `quality_review_summary.csv`. Longest missing runs are calculated from the source 15-minute grid. Statistical tail markers and other flags are review-only; they do not remove or alter measurements.

- **ECIL Kapra:** PM2.5 coverage 83.30%; longest PM2.5 missing run 812.50 h; PM10 coverage 82.99%; longest PM10 missing run 812.50 h.
- **IITH Kandi:** PM2.5 coverage 69.13%; longest PM2.5 missing run 407.75 h; PM10 coverage 68.92%; longest PM10 missing run 407.75 h.
- **New Malakpet:** PM2.5 coverage 84.94%; longest PM2.5 missing run 622.25 h; PM10 coverage 84.74%; longest PM10 missing run 622.25 h.
- **Zoo Park:** PM2.5 coverage 90.08%; longest PM2.5 missing run 103.75 h; PM10 coverage 89.55%; longest PM10 missing run 103.75 h.

## Separate data products

### A. Historical hourly AQI (2017–2023)

These are AQI index points, **not PM2.5 concentrations**. Timestamps are reconstructed from the year/month/day/hour matrix and remain timezone-naive because the source does not encode a timezone.

| Station | Observations | First timestamp | Last timestamp | Timezone |
|---|---:|---|---|---|
| ECIL Kapra | 11,204 | 2022-05-14 18:00:00 | 2023-12-31 23:00:00 | unresolved |
| IITH Kandi | 11,095 | 2022-05-10 18:00:00 | 2023-12-31 23:00:00 | unresolved |
| New Malakpet | 11,533 | 2022-06-04 19:00:00 | 2023-12-31 23:00:00 | unresolved |
| Zoo Park | 45,713 | 2017-09-26 19:00:00 | 2023-12-31 23:00:00 | unresolved |

Output: `data/processed/historical_aqi/hourly_aqi.parquet`

### B. 15-minute pollutant observations (2024–2025)

Source timestamps include an explicit UTC offset and remain UTC-aware. Original pollutant units are retained exactly; no conversions were applied.

| Station | Records | PM2.5 coverage | PM10 coverage | Interval (min) |
|---|---:|---:|---:|---:|
| ECIL Kapra | 70,176 | 83.30% | 82.99% | 15 |
| IITH Kandi | 70,176 | 69.13% | 68.92% | 15 |
| New Malakpet | 70,176 | 84.94% | 84.74% | 15 |
| Zoo Park | 70,176 | 90.08% | 89.55% | 15 |

Output: `data/processed/pollutant_observations/pollutant_observations.parquet`

## Quality and handling rules

1. Raw files were read-only; their SHA-256, MD5 and byte lengths were checked against the Phase 2 source manifest.
2. The single trailing `Station ID=2025` footer row in each modern source file was excluded from curated measurements. Raw rows remain unchanged.
3. Any non-footer row with an invalid timestamp is written to `invalid_timestamp_quarantine.csv`, not silently discarded.
4. Missing pollutant values remain null. No imputation or forward filling was performed.
5. No resampling, aggregation, cross-station average, cross-period merge, AQI recalculation or model training was performed.
6. Extreme-tail markers use the station-specific 99.9th percentile and are review signals only. Values are never capped or removed.
7. PM2.5 greater than PM10 and negative PM values are flagged for review, not automatically deleted.
8. Historical AQI timestamps retain `unresolved_source_timezone`; modern observations retain UTC.
9. Coordinates remain unprovided and are not fabricated.

## Output files

- `file_level_summary.csv` — source-file parsing and curation metrics.
- `station_coverage.csv` — PM2.5/PM10 coverage per station.
- `feature_coverage_by_station.csv` — coverage for all pollutant and meteorological features.
- `quality_review_summary.csv` — high-tail, negative, repeated-value and station-level diagnostics.
- `source_integrity.csv` — expected and actual raw checksums.
- `data_dictionary.csv` — curated field definitions and units.
- `pipeline_summary.json` — machine-readable run summary.
- `pipeline_run_manifest.json` — source/output hashes and runtime versions.
- `invalid_timestamp_quarantine.csv` — malformed non-footer rows, when present.

## Phase 3 exit assessment

**Data engineering pipeline executed successfully.** Both data families are curated separately and stored as Parquet. Review flags remain attached to the data and in the reports.

**Not approved yet:** merging AQI with pollutant concentrations; timezone assignment for historical timestamps; geospatial inference; imputation; model training. Those require separate evidence and later phase decisions.

## Next recommended step

Phase 4 exploratory analysis should begin with the 2024–2025 pollutant dataset, treating long missing periods explicitly. Historical AQI can be analysed as its own separate product. Before PM2.5 forecasting, design chronological holdout periods and persistence baselines; do not use random row-wise splits.
