# Phase 5 — PM2.5 Forecast Modelling

## Goal

Build reproducible, station-specific direct forecasting candidates for future PM2.5 at 1h, 3h, 6h, 12h and 24h horizons. The unit remains the unit recorded in Phase 3 (`µg/m³`). Historical AQI is excluded from PM2.5 model training.

## Input contract

- Load Phase 3 `pollutant_observations.parquet` only after Phase 3 source and Parquet hashes have been verified through the Phase 4 provenance loader.
- Expected four stations, 70,176 rows per station, total 280,704 records.
- Source timeline must remain a continuous 15-minute grid per station with no duplicate timestamps.
- `timestamp_utc` remains UTC-aware.
- No merge with 2017–2023 historical AQI.

## Forecast design

For each station and horizon, create a direct supervised target `PM2.5(t+h)` using forecast-origin features available at `t`:

- PM2.5 current observation and lags (0, 1, 4, 8, 12, 24, 48 and 96 source intervals).
- Rolling PM2.5 means, standard deviations and available counts over 1h, 3h, 6h and 24h windows, ending at `t`.
- Pollutant and meteorological readings at `t` only.
- Wind direction sine/cosine encoding.
- Calendar encodings for the known target timestamp in `Asia/Kolkata`.

The target time is strictly after the forecast origin. No future pollutant/weather observations are predictors. Target-time calendar fields are known in advance and are permitted.

## Negative values and missingness

Raw and Phase 3 datasets are immutable. Negative PM2.5 observations are counted and masked only in the model's PM2.5 labels/lag feature series. This prevents an invalid negative concentration from being a supervised target, without deleting it from source evidence. Other flags (including upper tails and PM2.5 greater than PM10) remain review-only. Predictor missingness is passed to HistGradientBoosting, which natively handles NaN feature values. There is no source-wide imputation.

## Models and baselines

- Candidate: `HistGradientBoostingRegressor`, one model per station/horizon.
- Persistence baseline: PM2.5 at forecast origin.
- Rolling baseline: mean of valid PM2.5 readings over the previous/current hour window at origin.
- Seasonal-naive baseline: PM2.5 at the same quarter-hour slot on the previous day relative to the target time. For horizons up to 24h, that value is available no later than forecast origin.

## Chronological evaluation

Split target timestamps in chronological order: 70% training, next 15% validation and final 15% test. A row belongs to a partition according to its **target time**, not its origin row index. Therefore, a training target cannot cross into the validation period and validation targets cannot cross into test. Features at validation/test origins can use the earlier measurement history available at that time.

Metrics on test: MAE, RMSE, R² where mathematically defined, and median absolute error. Baseline skill is computed on paired rows where both candidate and baseline predictions exist.

## Uncertainty and explainability

A nominal 90% split-conformal interval is calibrated from the finite-sample quantile of absolute validation residuals, then evaluated on the untouched test period. It is a retrospective empirical interval, not a guarantee under drift. Permutation importance is computed on a bounded sample of validation rows and is interpreted as model sensitivity, not physical causation.

## Exit deliverables

- 20 serialized model candidates and their feature schemas.
- Station/horizon metrics and paired baseline skill comparisons.
- Chronological split boundaries and row counts.
- Test predictions and calibrated prediction intervals.
- Validation permutation importance.
- Diagnostic charts, machine-readable summary and SHA-256 manifest.

## Non-goals

No production model promotion, live API prediction, public-health advice, citywide average, spatial interpolation, historical AQI/PM2.5 merge, future weather feed, rolling-origin backtest or drift monitoring is claimed by this phase. Phase 6/8 work must address rolling-origin stability and monitoring before deployment.
