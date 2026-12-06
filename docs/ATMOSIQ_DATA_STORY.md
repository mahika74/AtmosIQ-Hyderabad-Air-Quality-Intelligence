# AtmosIQ — Hyderabad Air-Quality Data Story

**Audience:** environmental-data analysts, monitoring-programme reviewers and applied-ML reviewers  
**Scope:** retrospective analysis of four Hyderabad monitoring stations  
**Evidence window:** 15-minute pollutant observations from the source collection and a separate historical hourly-AQI dataset  
**Project status:** research and decision-support dashboard; not a live alert or operational forecasting service

## Executive takeaway

AtmosIQ turns fragmented station-level records into a traceable analytical workflow: it validates and curates source files, compares pollutant patterns and measurement coverage, surfaces unusual observations for review, and evaluates PM2.5 forecasting candidates against simple baselines.

The central finding is not that one station or model is universally "best". It is that **measurement completeness, observed distributions and model reliability differ by station and forecast horizon**. The dashboard makes those differences visible so an analyst can decide where further data-quality checks or model validation are warranted.

## 1. What data was analysed?

| Data product | Scale | How it is used |
|---|---:|---|
| 15-minute pollutant observations (2024–2025 source family) | **280,704 records** across four stations | PM2.5/PM10 and associated pollutant/weather analysis |
| Historical hourly AQI (2017–2023 source family) | **79,545 observations** | Separate historical AQI index analysis; not merged with PM2.5 concentrations |
| Verified original source files | **8 of 8** | Immutable source inputs with integrity manifests |

Each modern station source contains 70,176 expected 15-minute slots. Missing measurements were preserved rather than filled. The historical AQI timestamps retain an unresolved source timezone; modern pollutant timestamps are timezone-aware and temporal summaries use Asia/Kolkata.

**Why this matters:** keeping an AQI index separate from pollutant concentrations avoids treating two different measures as if they were interchangeable. Preserving missing values also makes monitoring coverage visible instead of masking sensor outages through imputation.

## 2. Finding: monitoring completeness differs by station

| Monitoring station | PM2.5 valid observations | PM2.5 coverage | PM2.5 median (µg/m³) |
|---|---:|---:|---:|
| ECIL Kapra | 58,454 | 83.30% | 29.58 |
| IITH Kandi | 48,516 | 69.13% | 31.59 |
| New Malakpet | 59,606 | 84.94% | 26.89 |
| Zoo Park | 63,214 | 90.08% | 43.00 |

IITH Kandi has the lowest PM2.5 data coverage (69.13%), while Zoo Park has the highest (90.08%). This is a material comparison caveat: station statistics are based on different numbers of valid observations, and missingness can affect how representative a station summary is.

The station medians also differ. Zoo Park's PM2.5 median is 43.00 µg/m³, compared with 26.89 µg/m³ at New Malakpet. These are descriptive summaries for the monitored sites and source period—not a citywide exposure estimate, a neighbourhood ranking or proof of a pollution source.

**Analyst implication:** review measurement completeness alongside concentration summaries. A high or low station statistic should not be interpreted without its valid-observation coverage.

![PM2.5 and PM10 coverage by station](../data/reports/phase4/charts/station_pm_coverage.png)

## 3. Finding: unusual observations can be prioritised for review

Phase 6 applies a trailing seven-day, station-specific baseline using a rolling median and interquartile scale. The current observation is excluded from its own baseline. Flagged observations are grouped into event candidates using the documented time-window and extreme-score rules.

| Station | Anomaly observations | Grouped event candidates |
|---|---:|---:|
| ECIL Kapra | 4,121 | 427 |
| IITH Kandi | 2,557 | 340 |
| New Malakpet | 5,997 | 588 |
| Zoo Park | 2,585 | 287 |
| **Total** | **15,260** | **1,642** |

These are **statistical review signals**, not confirmed pollution incidents, regulatory exceedances, source attribution or health alerts. The counts help an analyst identify which station/pollutant/time windows merit inspection; they do not establish why an observation was unusual.

![Anomaly observations by station](../data/reports/phase6/runs/20261205T131757641067Z/charts/anomaly_observation_counts.png)

## 4. Finding: forecasting skill is station- and horizon-dependent

AtmosIQ trained 20 direct PM2.5 forecasting candidates: four stations multiplied by five horizons (1h, 3h, 6h, 12h and 24h). Each candidate was evaluated with chronological 70/15/15 train/validation/test splits and compared against persistence, rolling-one-hour and previous-day seasonal-naive baselines.

- **14 of 20** candidates beat persistence on paired test rows.
- At New Malakpet, the 12-hour candidate achieved **29.64% lower paired MAE than persistence** across 8,532 paired test rows.
- The result does not generalise to every station/horizon: for example, the Zoo Park 24-hour candidate was **26.67% worse than persistence** on paired rows.
- Of the nominal 90% prediction intervals, **11 of 20** fell below nominal test coverage; **10 of 20** were below 80% empirical coverage. All five IITH Kandi and all five New Malakpet intervals were below 80%.

The New Malakpet 12-hour case illustrates why both point-error skill and interval calibration must be reported: it beat persistence on paired MAE, but its nominal 90% interval achieved only 76.75% test coverage. It is therefore not suitable for operational confidence without further validation.

**Analyst implication:** use station/horizon-specific evidence, not one aggregate accuracy number. Further rolling-origin backtesting, calibration review and drift monitoring are needed before any model-promotion decision.

![Forecast interval coverage review](../data/reports/phase6/runs/20261205T131757641067Z/charts/forecast_interval_coverage_review.png)

## 5. How the dashboard communicates the findings

The React dashboard is organised into eight modules, each answering a distinct analysis question:

| Dashboard module | Question it helps an analyst investigate |
|---|---|
| Overview | What data and phase outputs are available? |
| Station Explorer | How do station coverage and pollutant summaries differ? |
| Pollution Analytics | How do observed pollutant summaries vary over time? |
| Hyperlocal Intelligence | What can be compared at concurrent station timestamps? |
| Event Intelligence | Which unusual observations were grouped for review? |
| Forecast Centre | How did retrospective forecasts compare with recorded test observations? |
| Model Intelligence | Which station/horizon candidates beat baselines, and where are intervals under-calibrated? |
| Data & Methodology | Where did the data come from, and what safeguards/limitations apply? |

The dashboard is backed by FastAPI endpoints serving verified, read-only Phase 3–6 outputs. Manifest and hash checks are used before report products are served. The same-origin production configuration packages the React build with FastAPI.

## 6. Decision-support value and boundaries

The project can support the following **analyst workflows**:

1. **Monitoring-quality review:** use coverage and missingness summaries to prioritise station-data checks.
2. **Investigation triage:** inspect anomaly observations and grouped candidates before any incident is confirmed by an appropriate authority.
3. **Model-governance review:** compare candidates with simple baselines and inspect interval coverage before considering further validation.
4. **Transparent reporting:** use consistent station-level charts, source provenance and methodology notes to communicate what the data supports—and what it does not.

These are intended decision-support uses. The project has not measured real-world reductions in exposure, response time, operating cost or public-health outcomes, and it has no verified external-user adoption metrics.

## 7. Known limitations

- Forecasts are retrospective out-of-sample evaluations, not live predictions or live model inference.
- No live sensor ingestion, real-time notifications, authentication or public-health alerts are implemented.
- Anomaly observations and grouped candidates are not confirmed incidents and do not establish cause.
- Prediction intervals under-cover at several station/horizon combinations; models have not been promoted to production.
- Historical AQI is a separate index dataset with unresolved source timezone.
- Station coordinate candidates remain unverified against the TSPCB station register; no neighbourhood pollution surface is interpolated.
- The analysis is descriptive; correlation is not causation.

## Supporting artefacts

- [Phase 3 data engineering report](../data/reports/phase3/PHASE3_DATA_ENGINEERING_REPORT.md)
- [Phase 4 exploratory analysis report](../data/reports/phase4/PHASE4_EDA_REPORT.md)
- [Phase 5 forecasting report](../data/reports/phase5/PHASE5_FORECAST_REPORT.md)
- [Phase 6 original intelligence report](../data/reports/phase6/PHASE6_INTELLIGENCE_REPORT.md)
- [Data attribution and provenance](../DATA_ATTRIBUTION.md)
- [Deployment architecture and constraints](../DEPLOYMENT.md)
- [AtmosIQ video walkthrough](https://youtu.be/CbHFWCw5nHM)

**Bottom line:** AtmosIQ demonstrates how a data pipeline, station-level analysis, anomaly review, forecasting evaluation and a dashboard can be combined into an explainable environmental-intelligence workflow—while explicitly communicating data-quality and model-reliability limits.
