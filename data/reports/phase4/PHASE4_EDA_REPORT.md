# AtmosIQ — Phase 4 Exploratory Data Analysis Report

**Status:** `completed_with_review_flags`  
**Run ID:** `20261205T131612595627Z`  
**Generated (UTC):** 2026-12-05T13:16:12.595665+00:00  
**Phase 3 source run:** `20261205T131541609169Z`

## Executive summary

- Pollutant observations analysed: **280,704**.
- Historical AQI observations analysed separately: **79,545**.
- Monitoring stations: **4**.
- Valid PM2.5 values: **229,790**.
- Valid PM10 values: **228,911**.
- Source frequency: **15 minutes**; local temporal summaries use **Asia/Kolkata**.
- Daily local dates represented: **732**; monthly series counts by station: `{'ECIL Kapra': 25, 'IITH Kandi': 25, 'New Malakpet': 25, 'Zoo Park': 25}`.
- No imputation, forecasting, model training, cross-family merge or causal inference was performed.

## PM2.5 and PM10 descriptive statistics

The values below summarise each station independently. Concentration units are inherited unchanged from the Phase 3 source dictionary.

| station | feature | valid_count | coverage_pct | mean | median | p95 | p99 | max |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| ECIL Kapra | pm25_ug_m3 | 58454 | 83.296 | 30.968 | 29.580 | 43.840 | 57.510 | 545.860 |
| ECIL Kapra | pm10_ug_m3 | 58237 | 82.987 | 76.931 | 74.790 | 98.420 | 129.043 | 983.240 |
| IITH Kandi | pm25_ug_m3 | 48516 | 69.135 | 31.829 | 31.590 | 51.472 | 66.322 | 147.550 |
| IITH Kandi | pm10_ug_m3 | 48365 | 68.920 | 71.824 | 70.670 | 99.666 | 120.418 | 893.540 |
| New Malakpet | pm25_ug_m3 | 59606 | 84.938 | 29.023 | 26.890 | 52.060 | 76.830 | 389.670 |
| New Malakpet | pm10_ug_m3 | 59466 | 84.738 | 71.791 | 67.460 | 95.705 | 124.780 | 943.840 |
| Zoo Park | pm25_ug_m3 | 63214 | 90.079 | 44.275 | 43.000 | 83.000 | 87.000 | 87.000 |
| Zoo Park | pm10_ug_m3 | 62843 | 89.551 | 102.180 | 94.000 | 184.000 | 187.000 | 188.000 |

## Temporal analysis

- Daily mean and median summaries include valid observation counts and coverage against the expected 15-minute grid. Partial local boundary days use the number of source slots actually falling within that local day as the denominator.
- Hour-of-day, day-of-week, month and weekday/weekend summaries are calculated using **India Standard Time** converted from source UTC timestamps.
- Local calendar months that are only partially covered at the beginning/end of the source window are flagged in the monthly table. Month-of-year profiles use complete local calendar months only.
- Daily summaries are descriptive aggregations only; no missing source values are filled and no synthetic observations are created.

## Weather and pollutant relationships

Pairwise Pearson and Spearman statistics are calculated from contemporaneous, non-missing 15-minute pairs for each station. Wind direction is represented with sine and cosine transforms because degrees are circular. These associations do **not** establish physical causation, and no lagged weather inference is made.

Top absolute PM2.5/Spearman associations shown for exploration only:

| station | weather_feature | paired_valid_count | spearman_rho |
| --- | --- | --- | --- |
| ECIL Kapra | relative_humidity_pct | 58362 | -0.196 |
| ECIL Kapra | air_temperature_c | 58391 | 0.164 |
| ECIL Kapra | wind_speed_m_s | 58404 | 0.078 |
| IITH Kandi | wind_speed_m_s | 48361 | -0.347 |
| IITH Kandi | wind_direction_cos | 48338 | 0.139 |
| IITH Kandi | air_temperature_c | 46636 | -0.137 |
| New Malakpet | relative_humidity_pct | 59599 | -0.148 |
| New Malakpet | wind_direction_sin | 59529 | -0.071 |
| New Malakpet | wind_direction_cos | 59529 | 0.034 |
| Zoo Park | wind_direction_sin | 60726 | 0.382 |
| Zoo Park | vertical_wind_speed_m_s | 44925 | -0.259 |
| Zoo Park | relative_humidity_pct | 60835 | -0.207 |

## Station comparisons

Station summaries use each station's full source period, which shares the same timestamp grid across stations. Cross-station pair calculations use only timestamps where both stations have valid measurements. Such correlations describe spatial co-movement only; they are not sensor agreement or proof that one station represents another location.

## Missing data and quality review

PM coverage by station:

| station | feature | valid_count | missing_count | missing_pct |
| --- | --- | --- | --- | --- |
| ECIL Kapra | pm10_ug_m3 | 58237 | 11939 | 17.013 |
| ECIL Kapra | pm25_ug_m3 | 58454 | 11722 | 16.704 |
| IITH Kandi | pm10_ug_m3 | 48365 | 21811 | 31.080 |
| IITH Kandi | pm25_ug_m3 | 48516 | 21660 | 30.865 |
| New Malakpet | pm10_ug_m3 | 59466 | 10710 | 15.262 |
| New Malakpet | pm25_ug_m3 | 59606 | 10570 | 15.062 |
| Zoo Park | pm10_ug_m3 | 62843 | 7333 | 10.449 |
| Zoo Park | pm25_ug_m3 | 63214 | 6962 | 9.921 |

Non-missing review flags counted across source observations (flags can overlap): **332**. These include statistical tails and physical-consistency markers and are not automatic deletion rules. Long missing periods remain unfilled. See `sensor_resolution_review.csv` for integer-value and adjacent-repeat diagnostics; high repeat rates are not automatically classified as sensor faults.

## Historical AQI — separate analysis

Historical AQI is an index, not a PM2.5 concentration. It is summarised separately, and its timezone remains unresolved because the source matrix contains no timezone metadata.

| station | timezone_status | valid_count | mean | std | min | p01 | p05 | p25 | median | p75 | p95 | p99 | max | skewness |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| ECIL Kapra | unresolved_source_timezone | 11204 | 76.235 | 43.227 | 3.000 | 22.000 | 34.000 | 53.000 | 68.000 | 84.000 | 228.000 | 231.000 | 458.000 | 2.507 |
| IITH Kandi | unresolved_source_timezone | 11095 | 65.350 | 28.391 | 3.000 | 30.000 | 35.000 | 46.000 | 61.000 | 76.000 | 110.000 | 164.000 | 482.000 | 3.268 |
| New Malakpet | unresolved_source_timezone | 11533 | 72.634 | 32.506 | 10.000 | 30.000 | 40.000 | 57.000 | 67.000 | 82.000 | 109.400 | 200.680 | 500.000 | 4.973 |
| Zoo Park | unresolved_source_timezone | 45713 | 100.961 | 49.977 | 1.000 | 20.000 | 29.000 | 54.000 | 100.000 | 150.000 | 177.000 | 185.000 | 500.000 | 0.064 |

## Generated visualisations

- `charts/pollutant_distributions_by_station.png`
- `charts/daily_pollutant_trends_ist.png`
- `charts/diurnal_profiles_ist.png`
- `charts/monthly_measurement_coverage_heatmap.png`
- `charts/weather_pollutant_spearman_heatmap.png`
- `charts/station_pm_coverage.png`
- `charts/historical_aqi_monthly_trends.png`
- `charts/historical_aqi_distributions.png`

## Scientific and engineering limitations

1. Correlation is not causation. No causal claims are made.
2. Missing values remain missing. No forward fill, interpolation or statistical imputation is performed.
3. Historical AQI and modern pollutant concentrations are not merged or treated as equivalent targets.
4. Historical AQI timestamps remain timezone-naive and unresolved; they are not converted to IST.
5. No station coordinates were inferred and no spatial interpolation or hyperlocal map was generated.
6. Outlier and consistency flags are review signals. No observations are clipped or deleted by Phase 4.
7. Monthly and seasonal patterns cover only the source period 2024–2025 and should not be treated as a climatological normal.
8. Weather fields are source observations at the same timestamps. No future weather, external weather forecast or lagged causality is used.
9. This is exploratory analysis, not a public-health alert or validated operational forecasting system.

## Phase 4 exit status

**Exploratory analysis completed with review flags.** Outputs are reproducible from the Phase 3 Parquet files and their source manifest. Forecast model development belongs to Phase 5 and must use chronological evaluation and simple baselines.
