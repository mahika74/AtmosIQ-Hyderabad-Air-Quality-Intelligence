# AtmosIQ — Phase 6 Original Intelligence Report

**Run ID:** `20261205T131757641067Z`  
**Status:** `completed_with_review_flags`  
**Generated (UTC):** 2026-12-05T13:17:57.641100+00:00

## Executive summary

- Pollutant observations analysed: **280,704**.
- Statistical anomaly observations: **15,260**.
- Grouped event candidates: **1,642**.
- Monitoring stations compared: **4**.
- Retrospective forecast rows evaluated: **177,610**.
- Station/horizon forecast combinations evaluated: **20**.
- Nominal 90% intervals below nominal test coverage: **11/20**.
- No spatial interpolation, causal attribution, health alert or model promotion was performed.

## 1. Pollution Event Intelligence

Detection compares each observation with a trailing seven-day station-specific baseline. The current row is excluded from its own baseline. A rolling median and interquartile scale provide a robust score. A minimum absolute increase is also required. Grouped candidates require at least two flagged observations within 30 minutes, or one extreme-score observation.

Thresholds are analytical review settings, not statutory thresholds or health-risk categories. Flags indicate unusual station measurements only. They do not prove a real-world pollution incident, source, cause or exposure.

| Station | Pollutant | Flagged observations | Grouped candidates |
|---|---|---:|---:|
| ECIL Kapra | PM10 | 1708 | 200 |
| ECIL Kapra | PM2.5 | 2413 | 227 |
| IITH Kandi | PM10 | 964 | 142 |
| IITH Kandi | PM2.5 | 1593 | 198 |
| New Malakpet | PM10 | 2916 | 256 |
| New Malakpet | PM2.5 | 3081 | 332 |
| Zoo Park | PM10 | 1330 | 144 |
| Zoo Park | PM2.5 | 1255 | 143 |

## 2. Hyperlocal / Station Intelligence

Station comparisons use concurrent 15-minute timestamps. The monthly comparison table reports each station's difference from the median of stations that had a measurement at that same timestamp. The station map and GeoJSON use external coordinate reference candidates; every coordinate remains explicitly unverified against the TSPCB station register.

No values are interpolated between stations. Four monitoring points are not sufficient to estimate continuous neighbourhood pollution surfaces or describe every nearby locality. Straight-line station distances are approximate Haversine distances, not travel distances.

| Station | Pollutant | Coverage | Median (µg/m³) | P95 (µg/m³) | Coordinate status |
|---|---|---:|---:|---:|---|
| ECIL Kapra | PM2.5 | 83.30% | 29.58 | 43.84 | external_reference_candidate_unverified |
| ECIL Kapra | PM10 | 82.99% | 74.79 | 98.42 | external_reference_candidate_unverified |
| IITH Kandi | PM2.5 | 69.14% | 31.59 | 51.47 | external_reference_candidate_unverified |
| IITH Kandi | PM10 | 68.92% | 70.67 | 99.67 | external_reference_candidate_unverified |
| New Malakpet | PM2.5 | 84.94% | 26.89 | 52.06 | external_reference_candidate_unverified |
| New Malakpet | PM10 | 84.74% | 67.46 | 95.70 | external_reference_candidate_unverified |
| Zoo Park | PM2.5 | 90.08% | 43.00 | 83.00 | external_reference_candidate_unverified |
| Zoo Park | PM10 | 89.55% | 94.00 | 184.00 | external_reference_candidate_unverified |

## 3. Self-Evaluating Forecast Intelligence

Phase 5 out-of-sample forecasts are reconciled against their recorded test-period observations. Metrics are grouped by station and horizon, by target month (IST), and by within-station/horizon concentration quartile. The monthly error screen is retrospective and is not a validated real-time drift detector.

| Station | Horizon | Paired rows | MAE (µg/m³) | Skill vs persistence | Interval review |
|---|---:|---:|---:|---:|---|
| ECIL Kapra | 12h | 9233 | 4.087 | 8.86% | at_or_above_nominal_90 |
| ECIL Kapra | 1h | 9233 | 2.021 | -12.53% | at_or_above_nominal_90 |
| ECIL Kapra | 24h | 9233 | 4.953 | -4.01% | at_or_above_nominal_90 |
| ECIL Kapra | 3h | 9233 | 3.010 | 1.19% | at_or_above_nominal_90 |
| ECIL Kapra | 6h | 9233 | 3.686 | 4.58% | at_or_above_nominal_90 |
| IITH Kandi | 12h | 6912 | 9.264 | 17.62% | under_80_percent_review |
| IITH Kandi | 1h | 6912 | 5.540 | -8.65% | under_80_percent_review |
| IITH Kandi | 24h | 6912 | 9.294 | -3.79% | under_80_percent_review |
| IITH Kandi | 3h | 6912 | 7.726 | -6.72% | under_80_percent_review |
| IITH Kandi | 6h | 6912 | 8.784 | 5.20% | under_80_percent_review |
| New Malakpet | 12h | 9388 | 8.174 | 29.64% | under_80_percent_review |
| New Malakpet | 1h | 9388 | 5.247 | 1.25% | under_80_percent_review |
| New Malakpet | 24h | 9388 | 8.488 | 9.62% | under_80_percent_review |
| New Malakpet | 3h | 9388 | 7.661 | 8.94% | under_80_percent_review |
| New Malakpet | 6h | 9388 | 7.889 | 20.37% | under_80_percent_review |
| Zoo Park | 12h | 9989 | 13.048 | 10.20% | at_or_above_nominal_90 |
| Zoo Park | 1h | 9989 | 6.843 | 4.09% | below_nominal_90_review |
| Zoo Park | 24h | 9989 | 15.640 | -26.67% | at_or_above_nominal_90 |
| Zoo Park | 3h | 9989 | 10.029 | 12.26% | at_or_above_nominal_90 |
| Zoo Park | 6h | 9989 | 12.155 | 16.27% | at_or_above_nominal_90 |

Prediction-interval coverage is re-evaluated on the same stored test predictions. An interval below its nominal 90% coverage remains unsuitable for operational confidence at that station/horizon. The Phase 5 findings for IITH Kandi and New Malakpet remain important review items.

## Engineering safeguards and limitations

1. Original CSV files remain immutable; Phase 3 source manifests are retained.
2. Anomaly baselines use prior observations only; no future sample contributes to a past baseline.
3. Missing pollutant values are not imputed or forward-filled.
4. Duplicate station/timestamp observations block Phase 6 analysis.
5. Coordinates are external reference candidates and require TSPCB confirmation before public operational use.
6. No spatial interpolation, neighbourhood-level estimate or citywide pollution surface is generated.
7. Anomaly candidates are not confirmed pollution events and do not identify a cause.
8. Forecast evaluation is retrospective on the Phase 5 chronological test set; it is not live forecast monitoring.
9. Historical AQI remains separate from PM2.5 concentration forecasts.
10. No model is promoted to production by Phase 6.

## Output files

- `anomaly_observations.csv` — individual station/pollutant anomalies.
- `pollution_event_candidates.csv` — grouped investigation candidates.
- `station_hyperlocal_summary.csv` — station-level PM summaries and coordinate caveats.
- `same_timestamp_monthly_station_comparison.csv` — concurrent station-relative monthly comparisons.
- `station_pairwise_associations.csv` — same-time station co-movement.
- `station_pairwise_distances.csv` — approximate straight-line distances.
- `station_locations.geojson` — map-ready external coordinate candidates.
- `forecast_performance_by_station_horizon.csv` — forecast evaluation by station/horizon.
- `forecast_performance_by_month.csv` — temporal forecast error review.
- `forecast_performance_by_concentration_band.csv` — within-sample quartile diagnostics.
- `forecast_error_drift_review.csv` — retrospective review flags.
- `forecast_interval_calibration_review.csv` — test coverage and interval width.
- `forecast_feedback_template.csv` — schema for future actual-observation reconciliation.
- `charts/` — Phase 6 diagnostic charts.

**Phase 6 status:** `completed_with_review_flags`.
