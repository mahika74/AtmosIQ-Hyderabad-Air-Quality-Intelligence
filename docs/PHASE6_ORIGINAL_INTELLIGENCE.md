# AtmosIQ Phase 6 — Original Intelligence Features

## Scope

Phase 6 implements three intelligence capabilities from the project roadmap:

1. Pollution Event Intelligence — station-specific statistical anomaly screening and grouping of unusual readings into investigation candidates.
2. Hyperlocal / Station Intelligence — same-timestamp comparison across four monitoring stations, station-to-station associations, reference coordinates and a map-ready GeoJSON.
3. Self-Evaluating Forecast Intelligence — retrospective evaluation of Phase 5 out-of-sample predictions against their recorded test-period actual observations, including month/concentration slices, baseline skill and interval-coverage review.

Phase 6 does not introduce a new forecasting model, live data ingestion, alert service, public-health warning, causal attribution, or operational promotion of any Phase 5 model.

## Pollution event algorithm

- Input grid: the Phase 3 15-minute pollutant observations.
- Each station/pollutant is evaluated independently.
- Baseline: trailing 7 calendar days (672 slots), excluding the current row.
- Minimum history: 96 prior slots (24 hours).
- Center: trailing median.
- Scale: trailing interquartile range divided by 1.349, with a 1 µg/m³ numerical floor.
- Flag criteria: positive robust score >= 3.5 and absolute increase >= 5 µg/m³ for PM2.5 or >= 10 µg/m³ for PM10.
- Candidate grouping: flagged observations for the same station/pollutant separated by no more than 30 minutes are clustered. A cluster must contain >=2 observations or one observation with a robust score >=7.

These are documented analysis parameters, not regulatory standards, health thresholds or validated source-attribution rules. A flag is an unusual reading relative to a station's recent history. It is not proof of a real-world pollution incident or its cause. Sensor-quality flags remain attached as context; no source measurements are changed.

## Hyperlocal/station intelligence

The four station coordinates are stored in `data/config/station_geo_registry.json`, with a source URL and an explicit `external_reference_candidate_unverified` status for every station. ECIL Kapra, IITH Kandi and New Malakpet reference coordinates are sourced from station metadata pages in the OAQ Data Broker which identify CPCB station IDs. Zoo Park coordinates are sourced from the TG006 station entry in a 2025 Atmospheric Chemistry and Physics supplementary station table.

These are external reference candidates, not a substitute for a verified TSPCB station registry. Confirm the station pin and coordinates with TSPCB before publishing an operational map. The GeoJSON and charts visibly preserve this caveat.

Spatial comparison is strictly station-level:

- Same-timestamp comparisons use only station readings present at the same 15-minute timestamp.
- Network median is the median of available monitored stations at that timestamp, not a citywide average.
- Straight-line distances use the Haversine formula; they are not road distances.
- No interpolation, kriging, raster surface, neighbourhood-level pollution estimate or nearest-resident claim is produced.

## Self-evaluating forecast intelligence

Phase 6 verifies the Phase 5 manifest, reads the versioned `forecast_test_predictions.csv`, and re-evaluates its stored out-of-sample model predictions against their matching test-period actuals. Reports include:

- MAE, RMSE, bias and 95th-percentile absolute error by station/horizon.
- Paired skill against persistence using the same target rows.
- Prediction interval test coverage and width.
- Monthly performance slices in Asia/Kolkata local time.
- Within-station/horizon test-set concentration quartiles (descriptive only).
- A retrospective month-to-month error variation screen.

The historical test predictions already contain their corresponding test actuals. To support future forecast/observation reconciliation, Phase 6 writes `forecast_feedback_template.csv`. Each new forecast should be logged with its immutable forecast ID, model version, station, horizon, origin, target and prediction bounds. When the target observation becomes available, add the observed PM2.5 value and observation timestamp; never replace the prediction fields.

The retrospective monthly error screen is not a validated real-time drift detector. Before operational use, add rolling-origin backtesting, prospective forecast logging, delayed-observation handling, drift thresholds and alert governance.

## Execution

From the project root, run `RUN_PHASE6.bat`. The launcher installs the locked dependencies, runs Phase 2–6 regression suites, rebuilds Phase 3 Parquet outputs, reruns Phase 4 EDA, retrains and verifies Phase 5 forecasting models, then runs and verifies Phase 6. It exits on the first failed stage and does not publish a Phase 6 result unless all upstream phases pass.

## Exit condition

Phase 6 completes when:

- all original source files pass the Phase 3 source manifest check;
- Phase 3 Parquet outputs are rebuilt and read successfully;
- Phase 4 and Phase 5 reports/artifacts pass their manifests;
- the Phase 5 test-prediction ledger is present and valid;
- the three Phase 6 capabilities complete;
- every Phase 6 report/table/GeoJSON/chart is hash-verified and the latest report pointers match the versioned run.
