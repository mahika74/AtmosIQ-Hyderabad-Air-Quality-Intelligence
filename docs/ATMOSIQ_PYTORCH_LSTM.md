# AtmosIQ — PyTorch LSTM Forecasting Extension

## Purpose

This optional Phase 5 research experiment adds a genuine PyTorch deep-learning model to AtmosIQ without replacing or modifying the existing HistGradientBoosting forecasting pipeline.

It predicts PM2.5 concentration at 1h, 3h, 6h, 12h and 24h horizons for ECIL Kapra, IITH Kandi, New Malakpet and Zoo Park.

## Architecture

- Four station-specific LSTM models are trained, one per monitoring station.
- Each model has a shared LSTM encoder and five output units, one for each forecast horizon.
- Each input window contains the preceding 96 observations on the 15-minute grid (24 hours).
- Input measurements: PM2.5, PM10, NO2, air temperature, relative humidity and wind speed.
- Missingness flags are retained, and hour-of-day and day-of-week are represented with cyclical features.
- Missing-value medians and standardization statistics are fitted only on the chronological training period.
- The model is trained with masked loss, so a missing target at one horizon does not discard valid labels at other horizons.
- Early stopping selects the checkpoint from validation masked MSE.
- Training windows are deterministically subsampled to a configurable maximum; validation windows may also be capped. All available test windows are evaluated.

## Leakage and evaluation controls

The train/validation/test target-time cutoffs are inherited from the existing Phase 5 chronological split. For each horizon, a label contributes to only one of the three split masks. Sequence inputs stop at the forecast origin; no future pollutant or weather observation is used as an input.

Results are reported by station and horizon with MAE, RMSE, R² and paired skill against persistence, trailing one-hour mean and previous-day seasonal-naive baselines. The LSTM is a research candidate and is not promoted to the dashboard or production inference.

## Installation — Windows

Use the existing AtmosIQ virtual environment and run from the repository root:

\`\`\`powershell
.\RUN_PYTORCH_LSTM.bat
\`\`\`

The runner installs the optional CPU PyTorch wheel, runs focused tests, checks Phase 3 source integrity, trains the four station models, and verifies generated artifacts. CPU execution is the portable default. For CUDA, choose the matching Windows/Python/CUDA command from the official PyTorch installer selector: https://pytorch.org/get-started/locally/

To run individual steps:

\`\`\`powershell
python -m pip install -r backend/requirements-lstm.txt --index-url https://download.pytorch.org/whl/cpu
python backend/scripts/run_lstm_forecasting.py --preflight
python -m pytest backend/tests_phase5/test_lstm_forecasting.py -q
python backend/scripts/run_lstm_forecasting.py --device auto
python backend/scripts/run_lstm_forecasting.py --verify-outputs
\`\`\`

Optional runtime controls:

\`\`\`powershell
python backend/scripts/run_lstm_forecasting.py --device cpu --epochs 8 --max-train-windows 5000
\`\`\`

## Outputs

Versioned runs are written beneath:

\`data/reports/phase5/lstm_runs/runs/<run_id>/\`

The run contains:
- \`models/<station>.pt\` — PyTorch state-dict checkpoint.
- \`models/<station>.json\` — architecture, feature, scaling and split metadata.
- \`lstm_metrics_by_station_horizon.csv\` — 20 station/horizon evaluation rows.
- \`lstm_test_predictions.csv\` — test predictions and baseline values.
- \`lstm_training_history.csv\` — train and validation loss by epoch.
- \`LSTM_FORECAST_REPORT.md\` — run-specific methodology and results.
- \`lstm_summary.json\` and \`lstm_manifest.json\` — summary and SHA-256 integrity manifest.

Latest report and summary pointers are written in \`data/reports/phase5/lstm_runs/\`. Existing Phase 5 HistGradientBoosting reports, models, manifests and dashboard outputs are left untouched.

## Recorded experiment results — 2026-12-07

Run ID: `20261207T072358367327Z`.

- Four station-specific LSTM models were trained and 20 station/horizon test evaluations were completed.
- Positive paired skill versus the existing HGB model occurred in 5/20 evaluations:
  - ECIL Kapra: 6h, 12h and 24h.
  - New Malakpet: 3h and 24h.
  - IITH Kandi: none.
  - Zoo Park: none; LSTM MAE was substantially higher than HGB at every horizon.
- Positive skill versus persistence occurred in 9/20 evaluations.
- Across the 20 rows, the test-sample-count-weighted mean MAE was 10.835 µg/m³ for LSTM and 7.729 µg/m³ for HGB. This descriptive aggregate is 40.2% higher for LSTM; it is not a pooled estimate over unique independent observations.
- HGB therefore remains the primary forecasting candidate. The LSTM is retained as a documented research experiment and is not promoted to production.

The strongest LSTM improvements over HGB were at ECIL Kapra 24h (+15.167% paired skill), ECIL Kapra 6h (+6.184%), New Malakpet 24h (+6.704%) and New Malakpet 3h (+6.152%). The small ECIL Kapra 12h improvement was +0.310%.

The complete station/horizon metrics are recorded in the run-specific `LSTM_FORECAST_REPORT.md` and `lstm_metrics_by_station_horizon.csv` artifacts for this run.

## Interpretation

Do not claim the LSTM is better because it is a neural network. Compare its held-out metrics with the existing HistGradientBoosting models and simple baselines. Report the actual measured results, including any horizons or stations where it performs worse.

This extension remains retrospective research. It does not create live forecasts, alerts, health advice or a production model.
