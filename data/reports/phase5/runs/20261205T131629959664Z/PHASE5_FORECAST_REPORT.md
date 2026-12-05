# AtmosIQ — Phase 5 Forecast Modelling Report

**Run ID:** `20261205T131629959664Z`  
**Status:** `completed_with_review_flags`  
**Generated (UTC):** 2026-12-05T13:16:29.959698+00:00

## Executive summary

- Stations modelled: **4**.
- Forecast horizons: **1h, 3h, 6h, 12h, 24h** ahead.
- Direct station/horizon candidate models trained: **20**.
- Candidate models that beat persistence on paired test rows: **14/20**.
- Nominal 90% intervals below nominal coverage on the test period: **11/20**.
- Stations with at least one interval below 80% empirical test coverage: **IITH Kandi, New Malakpet**.
- Pollutant source observations: **280,704**.
- Valid PM2.5 source observations: **229,790**.
- Negative PM2.5 values excluded from supervised labels/lag features: **0**.
- Historical AQI is not used as a PM2.5 target.

## Experiment design

- Target: PM2.5 concentration, with the Phase 3 source unit preserved.
- Direct forecasting: one model per station and forecast horizon.
- Forecast horizons: 1h, 3h, 6h, 12h and 24h on the 15-minute source grid.
- Split: chronological 70% train / 15% validation / 15% test by target timestamp; no random row split.
- Validation data calibrates a 90% split-conformal absolute-residual interval. Test data is not used for model fitting or calibration.
- Candidate: HistGradientBoostingRegressor. Baselines: persistence, the mean of available PM2.5 values in the trailing four 15-minute slots (rolling one-hour window), and previous-day same-slot seasonal naive.
- Input features use PM2.5 lags/rolling summaries and other pollutant/weather readings available at forecast origin. Target-time calendar features are known in advance.
- Weather values after forecast origin are never used. No future weather observations or weather forecast API is included.
- Negative PM2.5 values remain in the source dataset but are masked from training labels and PM2.5 lag features. Other source flags are retained for review.

## Test performance by station and horizon

Candidate MAE is calculated over all valid test targets. Skill percentages are calculated separately on pairwise-complete rows against each baseline; the paired sample count is shown next to each skill value.

| Station | Horizon | Candidate MAE (all valid test targets) | Skill vs persistence (N) | Skill vs rolling 1h (N) | Skill vs seasonal naive (N) | Beats persistence? |
|---|---:|---:|---:|---:|---:|---|
| ECIL Kapra | 1h | 2.021 | -12.53% (n=8975) | -0.87% (n=9072) | 57.12% (n=8309) | No |
| ECIL Kapra | 3h | 3.010 | 1.19% (n=8754) | 4.15% (n=8884) | 35.97% (n=8309) | Yes |
| ECIL Kapra | 6h | 3.686 | 4.58% (n=8557) | 4.73% (n=8701) | 21.51% (n=8309) | Yes |
| ECIL Kapra | 12h | 4.087 | 8.86% (n=8391) | 8.69% (n=8551) | 13.57% (n=8309) | Yes |
| ECIL Kapra | 24h | 4.953 | -4.01% (n=8309) | -4.83% (n=8488) | -4.01% (n=8309) | No |
| IITH Kandi | 1h | 5.540 | -8.65% (n=6698) | -1.60% (n=6817) | 37.74% (n=5942) | No |
| IITH Kandi | 3h | 7.726 | -6.72% (n=6572) | -8.68% (n=6707) | 12.77% (n=5942) | No |
| IITH Kandi | 6h | 8.784 | 5.20% (n=6441) | 4.92% (n=6582) | 2.16% (n=5942) | Yes |
| IITH Kandi | 12h | 9.264 | 17.62% (n=6224) | 16.02% (n=6373) | -2.04% (n=5942) | Yes |
| IITH Kandi | 24h | 9.294 | -3.79% (n=5942) | -6.43% (n=6090) | -3.79% (n=5942) | No |
| New Malakpet | 1h | 5.247 | 1.25% (n=9132) | 13.48% (n=9253) | 44.30% (n=8394) | Yes |
| New Malakpet | 3h | 7.661 | 8.94% (n=8953) | 7.52% (n=9111) | 18.25% (n=8394) | Yes |
| New Malakpet | 6h | 7.889 | 20.37% (n=8791) | 21.53% (n=8957) | 15.77% (n=8394) | Yes |
| New Malakpet | 12h | 8.174 | 29.64% (n=8532) | 28.95% (n=8715) | 13.36% (n=8394) | Yes |
| New Malakpet | 24h | 8.488 | 9.62% (n=8394) | 10.70% (n=8577) | 9.62% (n=8394) | Yes |
| Zoo Park | 1h | 6.843 | 4.09% (n=9775) | 9.94% (n=9933) | 44.46% (n=9562) | Yes |
| Zoo Park | 3h | 10.029 | 12.26% (n=9696) | 12.62% (n=9877) | 18.56% (n=9562) | Yes |
| Zoo Park | 6h | 12.155 | 16.27% (n=9693) | 14.98% (n=9870) | 1.06% (n=9562) | Yes |
| Zoo Park | 12h | 13.048 | 10.20% (n=9631) | 7.76% (n=9808) | -5.91% (n=9562) | Yes |
| Zoo Park | 24h | 15.640 | -26.67% (n=9562) | -29.66% (n=9743) | -26.67% (n=9562) | No |

The previous-day seasonal-naive baseline is anchored to the target timestamp (the same 15-minute slot on the previous day). Since the test target timestamps are aligned across horizons, its MAE is expected to be the same for each horizon at a given station.

## Prediction-interval test coverage

| Station | Horizon | Nominal coverage | Empirical test coverage | Mean interval width (µg/m³) |
|---|---:|---:|---:|---:|
| ECIL Kapra | 1h | 90.0% | 95.7% | 13.13 |
| ECIL Kapra | 3h | 90.0% | 96.2% | 20.06 |
| ECIL Kapra | 6h | 90.0% | 95.3% | 21.21 |
| ECIL Kapra | 12h | 90.0% | 96.0% | 23.27 |
| ECIL Kapra | 24h | 90.0% | 95.3% | 25.96 |
| IITH Kandi | 1h | 90.0% | 67.0% | 10.96 |
| IITH Kandi | 3h | 90.0% | 67.8% | 17.98 |
| IITH Kandi | 6h | 90.0% | 63.8% | 18.39 |
| IITH Kandi | 12h | 90.0% | 66.4% | 21.15 |
| IITH Kandi | 24h | 90.0% | 67.4% | 22.03 |
| New Malakpet | 1h | 90.0% | 74.3% | 11.84 |
| New Malakpet | 3h | 90.0% | 71.9% | 17.29 |
| New Malakpet | 6h | 90.0% | 76.0% | 20.01 |
| New Malakpet | 12h | 90.0% | 76.7% | 21.00 |
| New Malakpet | 24h | 90.0% | 71.7% | 19.29 |
| Zoo Park | 1h | 90.0% | 89.4% | 27.46 |
| Zoo Park | 3h | 90.0% | 90.8% | 43.74 |
| Zoo Park | 6h | 90.0% | 94.5% | 58.90 |
| Zoo Park | 12h | 90.0% | 93.0% | 61.53 |
| Zoo Park | 24h | 90.0% | 96.6% | 79.33 |

**Coverage review:** 11/20 station/horizon intervals fell below nominal 90% test coverage. 10/20 were below 80%.

| Station | Minimum empirical coverage | Maximum empirical coverage | Horizons below nominal 90% |
|---|---:|---:|---:|
| ECIL Kapra | 95.3% | 96.2% | 0/5 |
| IITH Kandi | 63.8% | 67.8% | 5/5 |
| New Malakpet | 71.7% | 76.7% | 5/5 |
| Zoo Park | 89.4% | 96.6% | 1/5 |

Coverage materially below 90% indicates under-coverage on this chronological test period. The interval is then not sufficiently reliable for operational use; nominal coverage is not a guarantee under time-series drift or non-exchangeability.

## Chronological evaluation ranges

See `forecast_split_summary.csv` for exact per-station/horizon train, validation and test boundaries and row counts.

## Feature importance

Permutation importance is computed on a bounded validation sample. It is a model-sensitivity diagnostic, not a causal explanation. See `permutation_feature_importance.csv`.

## Critical limitations and safeguards

1. This is retrospective time-series evaluation, not a live operational forecast service.
2. No future weather observations are used. Weather/pollutant covariates are limited to values observed at forecast origin; no weather forecast feed is integrated.
3. Missing source values are not filled in the curated dataset. HistGradientBoosting handles missing feature values natively; target observations must be valid.
4. Long sensor outages remain important. Results are station- and horizon-specific; a model should not be considered deployable solely because the script completed.
5. Evaluation is a chronological holdout. Phase 6/8 validation should add rolling-origin backtesting and drift monitoring before operational use.
6. Historical AQI (2017–2023) remains separate because it is an index and its source timezone is unresolved.
7. No causation, public-health alert, or exact neighbourhood-level pollution claim is made.
8. Candidate models are research artifacts. A model is not promoted if it fails to beat simple baselines on paired test rows.

## Model promotion guidance

`forecast_skill_vs_baselines.csv` reports paired comparisons on identical test rows. Treat a station/horizon candidate as eligible for additional validation only if it improves on persistence and remains stable in subsequent rolling-origin backtests. Phase 5 does not automatically designate a production model.

## Outputs

- `forecast_metrics_by_station_horizon.csv` — test metrics for each baseline and candidate.
- `forecast_skill_vs_baselines.csv` — paired test comparison on common target rows.
- `forecast_test_predictions.csv` — test actuals, baseline predictions, model predictions and intervals.
- `forecast_split_summary.csv` — chronological split dates and sample counts.
- `prediction_interval_summary.csv` — validation-calibrated interval coverage/width on test.
- `permutation_feature_importance.csv` — validation permutation importance.
- `models/` — versioned station/horizon model artifacts and metadata.
- `charts/` — diagnostic PNG figures.
- `phase5_summary.json` and `phase5_manifest.json` — machine-readable run and integrity metadata.

**Phase 5 status:** `completed_with_review_flags`. Model quality is assessed independently per station and horizon; review flags remain documented and production promotion is a separate decision.
