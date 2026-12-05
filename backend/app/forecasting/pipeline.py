from __future__ import annotations

import hashlib
import json
import math
import os
import platform
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import joblib
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import sklearn
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.inspection import permutation_importance
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score

from .config import (
    CONFORMAL_COVERAGE,
    EXPECTED_POLLUTANT_ROWS,
    EXPECTED_ROWS_PER_STATION,
    EXPECTED_STATIONS,
    HORIZONS,
    MIN_TEST_ROWS,
    MIN_TRAIN_ROWS,
    MIN_VALIDATION_ROWS,
    MODEL_PARAMS,
    REPORT_DIR,
    TARGET_COLUMN,
    TARGET_UNIT,
)
from .features import (
    ForecastingDataError,
    build_supervised_data,
    chronological_split,
)


class Phase5Error(RuntimeError):
    """Raised when a Phase 5 run fails a data, modelling or artifact-integrity check."""


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _write_csv(frame: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    frame.to_csv(temporary, index=False, encoding="utf-8")
    os.replace(temporary, path)


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(json.dumps(payload, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    os.replace(temporary, path)


def _finite_or_none(value: Any) -> float | None:
    if value is None or pd.isna(value):
        return None
    number = float(value)
    return number if math.isfinite(number) else None


def _score(y_true: pd.Series | np.ndarray, y_pred: pd.Series | np.ndarray) -> dict[str, Any]:
    actual = np.asarray(y_true, dtype="float64")
    predicted = np.asarray(y_pred, dtype="float64")
    mask = np.isfinite(actual) & np.isfinite(predicted)
    actual = actual[mask]
    predicted = predicted[mask]
    count = int(len(actual))
    if count == 0:
        return {"n": 0, "mae": None, "rmse": None, "r2": None, "median_absolute_error": None}
    mae = float(mean_absolute_error(actual, predicted))
    rmse = float(np.sqrt(mean_squared_error(actual, predicted)))
    r2 = float(r2_score(actual, predicted)) if count >= 2 and np.nanstd(actual) > 0 else None
    median_absolute_error = float(np.median(np.abs(actual - predicted)))
    return {
        "n": count,
        "mae": mae,
        "rmse": rmse,
        "r2": r2,
        "median_absolute_error": median_absolute_error,
    }


def _conformal_radius(validation_actual: np.ndarray, validation_predicted: np.ndarray) -> tuple[float, float, int]:
    residuals = np.abs(validation_actual - validation_predicted)
    residuals = residuals[np.isfinite(residuals)]
    count = int(len(residuals))
    if count < MIN_VALIDATION_ROWS:
        raise Phase5Error(
            f"Only {count} valid validation residuals are available; at least {MIN_VALIDATION_ROWS} are required."
        )
    # Finite-sample split-conformal order statistic for absolute residuals.
    # The k-th smallest calibration residual is selected directly (1-based k), avoiding
    # an off-by-one shift from interpolated quantile-index conventions.
    rank = min(count, math.ceil((count + 1) * CONFORMAL_COVERAGE))
    radius = float(np.partition(residuals, rank - 1)[rank - 1])
    quantile_level = rank / count
    return radius, quantile_level, count


def _plot_metrics(
    metrics: pd.DataFrame,
    importance: pd.DataFrame,
    predictions: pd.DataFrame,
    output_dir: Path,
) -> list[str]:
    output_dir.mkdir(parents=True, exist_ok=True)
    created: list[str] = []

    candidate = metrics.loc[metrics["model"].eq("hist_gradient_boosting")].copy()
    baselines = metrics.loc[
        metrics["model"].isin(["persistence", "rolling_1h_mean", "seasonal_naive_24h"])
    ].copy()
    for station, group in candidate.groupby("station", sort=True):
        fig, ax = plt.subplots(figsize=(9, 5))
        horizon_order = list(HORIZONS)
        candidate_plot = group.set_index("horizon").reindex(horizon_order)
        ax.plot(horizon_order, candidate_plot["mae"], marker="o", linewidth=2, label="HistGradientBoosting")
        for model_name, model_group in baselines.loc[baselines["station"].eq(station)].groupby("model"):
            baseline_plot = model_group.set_index("horizon").reindex(horizon_order)
            ax.plot(horizon_order, baseline_plot["mae"], marker=".", linewidth=1.2, alpha=0.85, label=model_name)
        ax.set_title(f"PM2.5 test MAE by forecast horizon — {station}")
        ax.set_xlabel("Forecast horizon")
        ax.set_ylabel(f"MAE ({TARGET_UNIT})")
        ax.grid(True, alpha=0.25)
        ax.legend(fontsize=8)
        fig.tight_layout()
        station_slug = re.sub(r"[^a-z0-9]+", "_", station.lower()).strip("_")
        name = f"test_mae_{station_slug}.png"
        fig.savefig(output_dir / name, dpi=150)
        plt.close(fig)
        created.append(name)

    if not predictions.empty:
        # Fixed diagnostic example; it is not selected for having the best model score.
        preferred_station = "Zoo Park" if "Zoo Park" in set(predictions["station"]) else sorted(predictions["station"].unique())[0]
        preferred_horizon = "6h" if "6h" in set(predictions["horizon"]) else sorted(predictions["horizon"].unique())[0]
        example = predictions.loc[
            predictions["station"].eq(preferred_station) & predictions["horizon"].eq(preferred_horizon)
        ].sort_values("target_timestamp_utc").tail(7 * 24 * 4)
        if not example.empty:
            fig, ax = plt.subplots(figsize=(12, 5))
            ax.plot(example["target_timestamp_utc"], example["actual_pm25_ug_m3"], label="Observed", linewidth=1.1)
            ax.plot(example["target_timestamp_utc"], example["hgb_prediction"], label="Model prediction", linewidth=1.1)
            ax.fill_between(
                example["target_timestamp_utc"],
                example["prediction_lower_90"],
                example["prediction_upper_90"],
                alpha=0.18,
                label="90% calibrated interval",
            )
            ax.set_title(f"Chronological test example — {preferred_station}, {preferred_horizon} ahead")
            ax.set_ylabel(f"PM2.5 ({TARGET_UNIT})")
            ax.set_xlabel("Target time (UTC)")
            ax.grid(True, alpha=0.25)
            ax.legend()
            fig.autofmt_xdate()
            fig.tight_layout()
            fig.savefig(output_dir / "example_test_forecast.png", dpi=150)
            plt.close(fig)
            created.append("example_test_forecast.png")

    if not importance.empty:
        aggregated = (
            importance.groupby("feature", as_index=False)["importance_mean"].mean()
            .sort_values("importance_mean", ascending=False).head(20).sort_values("importance_mean")
        )
        fig, ax = plt.subplots(figsize=(10, 7))
        ax.barh(aggregated["feature"], aggregated["importance_mean"])
        ax.set_title("Mean permutation importance across station/horizon models")
        ax.set_xlabel("Increase in validation MAE when feature is permuted")
        ax.grid(True, axis="x", alpha=0.25)
        fig.tight_layout()
        fig.savefig(output_dir / "permutation_feature_importance.png", dpi=150)
        plt.close(fig)
        created.append("permutation_feature_importance.png")

    if not predictions.empty:
        residuals = (predictions["actual_pm25_ug_m3"] - predictions["hgb_prediction"]).replace(
            [np.inf, -np.inf], np.nan
        ).dropna()
        fig, ax = plt.subplots(figsize=(9, 5))
        ax.hist(residuals, bins=60, alpha=0.85)
        ax.set_title("Chronological test residual distribution — all station/horizon runs")
        ax.set_xlabel(f"Observed − predicted PM2.5 ({TARGET_UNIT})")
        ax.set_ylabel("Count")
        ax.grid(True, axis="y", alpha=0.25)
        fig.tight_layout()
        fig.savefig(output_dir / "test_residual_distribution.png", dpi=150)
        plt.close(fig)
        created.append("test_residual_distribution.png")

        interval_rows = []
        for (station, horizon), group in predictions.groupby(["station", "horizon"], sort=True):
            valid = group.dropna(subset=["actual_pm25_ug_m3", "prediction_lower_90", "prediction_upper_90"])
            if valid.empty:
                continue
            covered = valid["actual_pm25_ug_m3"].between(valid["prediction_lower_90"], valid["prediction_upper_90"])
            interval_rows.append({"station": station, "horizon": horizon, "coverage_pct": float(covered.mean() * 100)})
        if interval_rows:
            interval_frame = pd.DataFrame(interval_rows)
            fig, ax = plt.subplots(figsize=(10, 5))
            pivot = interval_frame.pivot(index="station", columns="horizon", values="coverage_pct").reindex(columns=list(HORIZONS))
            pivot.plot(kind="bar", ax=ax)
            ax.axhline(CONFORMAL_COVERAGE * 100, linestyle="--", linewidth=1, label="Nominal 90%")
            ax.set_title("Empirical test coverage of validation-calibrated prediction intervals")
            ax.set_ylabel("Observed test coverage (%)")
            ax.set_xlabel("Monitoring station")
            ax.legend(fontsize=8)
            ax.grid(True, axis="y", alpha=0.25)
            fig.tight_layout()
            fig.savefig(output_dir / "prediction_interval_coverage.png", dpi=150)
            plt.close(fig)
            created.append("prediction_interval_coverage.png")

    return created


def _format_number(value: Any, digits: int = 3) -> str:
    number = _finite_or_none(value)
    return "n/a" if number is None else f"{number:.{digits}f}"


def _build_report(summary: dict[str, Any], skill: pd.DataFrame, intervals: pd.DataFrame) -> str:
    lines = [
        "# AtmosIQ — Phase 5 Forecast Modelling Report",
        "",
        f"**Run ID:** `{summary['run_id']}`  ",
        f"**Status:** `{summary['status']}`  ",
        f"**Generated (UTC):** {summary['generated_utc']}",
        "",
        "## Executive summary",
        "",
        f"- Stations modelled: **{summary['station_count']}**.",
        f"- Forecast horizons: **{', '.join(summary['horizons'])}** ahead.",
        f"- Direct station/horizon candidate models trained: **{summary['candidate_models_trained']}**.",
        f"- Candidate models that beat persistence on paired test rows: **{summary['test_skill_positive_station_horizons']}/{summary['test_station_horizon_combinations']}**.",
        f"- Nominal 90% intervals below nominal coverage on the test period: **{summary['prediction_interval_undercoverage_combinations']}/{summary['test_station_horizon_combinations']}**.",
        f"- Stations with at least one interval below 80% empirical test coverage: **{', '.join(summary['stations_with_material_interval_undercoverage']) or 'None'}**.",
        f"- Pollutant source observations: **{summary['pollutant_observations']:,}**.",
        f"- Valid PM2.5 source observations: **{summary['pm25_valid_observations_in_source']:,}**.",
        f"- Negative PM2.5 values excluded from supervised labels/lag features: **{summary['negative_pm25_values_excluded']}**.",
        "- Historical AQI is not used as a PM2.5 target.",
        "",
        "## Experiment design",
        "",
        "- Target: PM2.5 concentration, with the Phase 3 source unit preserved.",
        "- Direct forecasting: one model per station and forecast horizon.",
        "- Forecast horizons: 1h, 3h, 6h, 12h and 24h on the 15-minute source grid.",
        "- Split: chronological 70% train / 15% validation / 15% test by target timestamp; no random row split.",
        "- Validation data calibrates a 90% split-conformal absolute-residual interval. Test data is not used for model fitting or calibration.",
        "- Candidate: HistGradientBoostingRegressor. Baselines: persistence, the mean of available PM2.5 values in the trailing four 15-minute slots (rolling one-hour window), and previous-day same-slot seasonal naive.",
        "- Input features use PM2.5 lags/rolling summaries and other pollutant/weather readings available at forecast origin. Target-time calendar features are known in advance.",
        "- Weather values after forecast origin are never used. No future weather observations or weather forecast API is included.",
        "- Negative PM2.5 values remain in the source dataset but are masked from training labels and PM2.5 lag features. Other source flags are retained for review.",
        "",
        "## Test performance by station and horizon",
        "",
        "Candidate MAE is calculated over all valid test targets. Skill percentages are calculated separately on pairwise-complete rows against each baseline; the paired sample count is shown next to each skill value.",
        "",
        "| Station | Horizon | Candidate MAE (all valid test targets) | Skill vs persistence (N) | Skill vs rolling 1h (N) | Skill vs seasonal naive (N) | Beats persistence? |",
        "|---|---:|---:|---:|---:|---:|---|",
    ]
    horizon_rank = {label: position for position, label in enumerate(HORIZONS)}
    ordered_skill = skill.assign(_horizon_rank=skill["horizon"].map(horizon_rank)).sort_values(["station", "_horizon_rank"])
    for row in ordered_skill.to_dict("records"):
        yes_no = "Yes" if bool(row.get("beats_persistence")) else "No"
        skill_pct = _format_number(row.get("skill_vs_persistence_pct"), 2)
        rolling_skill = _format_number(row.get("skill_vs_rolling_1h_pct"), 2)
        seasonal_skill = _format_number(row.get("skill_vs_seasonal_naive_pct"), 2)
        lines.append(
            f"| {row['station']} | {row['horizon']} | {_format_number(row.get('test_model_mae_all_valid_targets'))} | "
            f"{skill_pct}% (n={int(row.get('paired_test_n_vs_persistence', 0))}) | "
            f"{rolling_skill}% (n={int(row.get('paired_test_n_vs_rolling_1h', 0))}) | "
            f"{seasonal_skill}% (n={int(row.get('paired_test_n_vs_seasonal_naive', 0))}) | {yes_no} |"
        )
    lines.extend([
        "",
        "The previous-day seasonal-naive baseline is anchored to the target timestamp (the same 15-minute slot on the previous day). Since the test target timestamps are aligned across horizons, its MAE is expected to be the same for each horizon at a given station.",
        "",
        "## Prediction-interval test coverage",
        "",
        "| Station | Horizon | Nominal coverage | Empirical test coverage | Mean interval width (µg/m³) |",
        "|---|---:|---:|---:|---:|",
    ])
    ordered_intervals = intervals.assign(_horizon_rank=intervals["horizon"].map(horizon_rank)).sort_values(["station", "_horizon_rank"])
    for row in ordered_intervals.to_dict("records"):
        lines.append(
            f"| {row['station']} | {row['horizon']} | {row['nominal_coverage_pct']:.1f}% | "
            f"{row['empirical_test_coverage_pct']:.1f}% | {row['mean_interval_width_ug_m3']:.2f} |"
        )
    interval_ranges = intervals.groupby("station")["empirical_test_coverage_pct"].agg(["min", "max"]).reset_index()
    below_nominal = intervals.loc[intervals["empirical_test_coverage_pct"] < (CONFORMAL_COVERAGE * 100.0)]
    materially_below = intervals.loc[intervals["empirical_test_coverage_pct"] < 80.0]
    lines.extend([
        "",
        f"**Coverage review:** {len(below_nominal)}/{len(intervals)} station/horizon intervals fell below nominal 90% test coverage. "
        f"{len(materially_below)}/{len(intervals)} were below 80%.",
        "",
        "| Station | Minimum empirical coverage | Maximum empirical coverage | Horizons below nominal 90% |",
        "|---|---:|---:|---:|",
    ])
    for row in interval_ranges.to_dict("records"):
        station_rows = intervals.loc[intervals["station"].eq(row["station"])]
        below_count = int((station_rows["empirical_test_coverage_pct"] < (CONFORMAL_COVERAGE * 100.0)).sum())
        lines.append(f"| {row['station']} | {row['min']:.1f}% | {row['max']:.1f}% | {below_count}/5 |")
    lines.extend([
        "",
        "Coverage materially below 90% indicates under-coverage on this chronological test period. The interval is then not sufficiently reliable for operational use; nominal coverage is not a guarantee under time-series drift or non-exchangeability.",
        "",
        "## Chronological evaluation ranges",
        "",
        "See `forecast_split_summary.csv` for exact per-station/horizon train, validation and test boundaries and row counts.",
        "",
        "## Feature importance",
        "",
        "Permutation importance is computed on a bounded validation sample. It is a model-sensitivity diagnostic, not a causal explanation. See `permutation_feature_importance.csv`.",
        "",
        "## Critical limitations and safeguards",
        "",
        "1. This is retrospective time-series evaluation, not a live operational forecast service.",
        "2. No future weather observations are used. Weather/pollutant covariates are limited to values observed at forecast origin; no weather forecast feed is integrated.",
        "3. Missing source values are not filled in the curated dataset. HistGradientBoosting handles missing feature values natively; target observations must be valid.",
        "4. Long sensor outages remain important. Results are station- and horizon-specific; a model should not be considered deployable solely because the script completed.",
        "5. Evaluation is a chronological holdout. Phase 6/8 validation should add rolling-origin backtesting and drift monitoring before operational use.",
        "6. Historical AQI (2017–2023) remains separate because it is an index and its source timezone is unresolved.",
        "7. No causation, public-health alert, or exact neighbourhood-level pollution claim is made.",
        "8. Candidate models are research artifacts. A model is not promoted if it fails to beat simple baselines on paired test rows.",
        "",
        "## Model promotion guidance",
        "",
        "`forecast_skill_vs_baselines.csv` reports paired comparisons on identical test rows. Treat a station/horizon candidate as eligible for additional validation only if it improves on persistence and remains stable in subsequent rolling-origin backtests. Phase 5 does not automatically designate a production model.",
        "",
        "## Outputs",
        "",
        "- `forecast_metrics_by_station_horizon.csv` — test metrics for each baseline and candidate.",
        "- `forecast_skill_vs_baselines.csv` — paired test comparison on common target rows.",
        "- `forecast_test_predictions.csv` — test actuals, baseline predictions, model predictions and intervals.",
        "- `forecast_split_summary.csv` — chronological split dates and sample counts.",
        "- `prediction_interval_summary.csv` — validation-calibrated interval coverage/width on test.",
        "- `permutation_feature_importance.csv` — validation permutation importance.",
        "- `models/` — versioned station/horizon model artifacts and metadata.",
        "- `charts/` — diagnostic PNG figures.",
        "- `phase5_summary.json` and `phase5_manifest.json` — machine-readable run and integrity metadata.",
        "",
        "**Phase 5 status:** `completed_with_review_flags`. Model quality is assessed independently per station and horizon; review flags remain documented and production promotion is a separate decision.",
        "",
    ])
    return "\n".join(lines)


def run_phase5_from_frames(
    pollutant: pd.DataFrame,
    provenance: dict[str, Any],
    report_root: Path | None = None,
) -> dict[str, Any]:
    """Run the full Phase 5 experiment; exposed for deterministic integration tests."""
    report_root = Path(report_root or REPORT_DIR)
    if pollutant.empty:
        raise Phase5Error("Phase 3 pollutant dataset is empty.")
    required = {"station_name", "station_id", "timestamp_utc", TARGET_COLUMN}
    missing = required.difference(pollutant.columns)
    if missing:
        raise Phase5Error(f"Phase 3 pollutant dataset is missing required columns: {sorted(missing)}")
    stations = tuple(sorted(pollutant["station_name"].astype(str).unique()))
    if stations != tuple(sorted(EXPECTED_STATIONS)):
        raise Phase5Error(f"Expected the four pilot stations {EXPECTED_STATIONS!r}; found {stations!r}.")
    if len(pollutant) != EXPECTED_POLLUTANT_ROWS:
        raise Phase5Error(f"Expected {EXPECTED_POLLUTANT_ROWS:,} pollutant rows; found {len(pollutant):,}.")
    for station, group in pollutant.groupby("station_name", sort=True):
        if len(group) != EXPECTED_ROWS_PER_STATION:
            raise Phase5Error(f"Station {station} has {len(group):,} rows; expected {EXPECTED_ROWS_PER_STATION:,}.")

    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    generated = datetime.now(timezone.utc).isoformat()
    runs_dir = report_root / "runs"
    runs_dir.mkdir(parents=True, exist_ok=True)
    staging = report_root / f".staging_{run_id}"
    if staging.exists():
        import shutil
        shutil.rmtree(staging)
    staging.mkdir(parents=True)

    metric_rows: list[dict[str, Any]] = []
    skill_rows: list[dict[str, Any]] = []
    split_rows: list[dict[str, Any]] = []
    interval_rows: list[dict[str, Any]] = []
    prediction_frames: list[pd.DataFrame] = []
    importance_rows: list[dict[str, Any]] = []
    models_trained = 0
    negative_values_excluded: dict[str, int] = {}
    feature_count = 0
    model_dir = staging / "models"
    model_dir.mkdir(parents=True, exist_ok=True)

    try:
        for station in EXPECTED_STATIONS:
            station_frame = pollutant.loc[pollutant["station_name"].astype(str).eq(station)].copy()
            raw_timestamps = pd.to_datetime(station_frame["timestamp_utc"], utc=True)
            for horizon_label, horizon_steps in HORIZONS.items():
                supervised = build_supervised_data(pollutant, station, horizon_label, horizon_steps)
                samples = supervised.samples
                negative_values_excluded[station] = supervised.negative_pm25_rows
                feature_columns = list(supervised.feature_columns)
                feature_count = len(feature_columns)
                train, validation, test, split_bounds = chronological_split(samples, raw_timestamps)
                if len(train) < MIN_TRAIN_ROWS:
                    raise Phase5Error(f"{station}/{horizon_label}: only {len(train)} training samples; need {MIN_TRAIN_ROWS}.")
                if len(validation) < MIN_VALIDATION_ROWS:
                    raise Phase5Error(f"{station}/{horizon_label}: only {len(validation)} validation samples; need {MIN_VALIDATION_ROWS}.")
                if len(test) < MIN_TEST_ROWS:
                    raise Phase5Error(f"{station}/{horizon_label}: only {len(test)} test samples; need {MIN_TEST_ROWS}.")

                X_train = train[feature_columns].replace([np.inf, -np.inf], np.nan).astype("float64")
                y_train = train["target_pm25_ug_m3"].astype("float64")
                X_validation = validation[feature_columns].replace([np.inf, -np.inf], np.nan).astype("float64")
                y_validation = validation["target_pm25_ug_m3"].astype("float64").to_numpy()
                X_test = test[feature_columns].replace([np.inf, -np.inf], np.nan).astype("float64")
                y_test = test["target_pm25_ug_m3"].astype("float64").to_numpy()

                model = HistGradientBoostingRegressor(**MODEL_PARAMS)
                model.fit(X_train, y_train)
                validation_predictions = np.maximum(0.0, model.predict(X_validation))
                calibration_radius, quantile_level, calibration_count = _conformal_radius(
                    y_validation, validation_predictions
                )
                test_predictions = np.maximum(0.0, model.predict(X_test))
                prediction_lower = np.maximum(0.0, test_predictions - calibration_radius)
                prediction_upper = test_predictions + calibration_radius
                models_trained += 1

                station_slug = re.sub(r"[^a-z0-9]+", "_", station.lower()).strip("_")
                model_name = f"{station_slug}__{horizon_label}.joblib"
                model_path = model_dir / model_name
                joblib.dump(
                    {
                        "model": model,
                        "feature_columns": feature_columns,
                        "station": station,
                        "target": TARGET_COLUMN,
                        "target_unit": TARGET_UNIT,
                        "horizon": horizon_label,
                        "horizon_steps": horizon_steps,
                        "source_interval_minutes": 15,
                        "calibration_radius_90": calibration_radius,
                        "validation_quantile_level": quantile_level,
                        "model_parameters": MODEL_PARAMS,
                        "training_period_end_utc": split_bounds["train_target_end_utc"],
                    },
                    model_path,
                    compress=3,
                )

                candidate_metrics = _score(y_test, test_predictions)
                metric_rows.append({"station": station, "horizon": horizon_label, "model": "hist_gradient_boosting", **candidate_metrics})
                baseline_columns = {
                    "persistence": "baseline_persistence",
                    "rolling_1h_mean": "baseline_rolling_1h",
                    "seasonal_naive_24h": "baseline_seasonal_naive_24h",
                }
                paired_scores: dict[str, dict[str, Any]] = {}
                for baseline_name, baseline_column in baseline_columns.items():
                    baseline_values = pd.to_numeric(test[baseline_column], errors="coerce").to_numpy(dtype="float64")
                    baseline_scores = _score(y_test, baseline_values)
                    metric_rows.append({"station": station, "horizon": horizon_label, "model": baseline_name, **baseline_scores})
                    paired_mask = np.isfinite(y_test) & np.isfinite(test_predictions) & np.isfinite(baseline_values)
                    paired_model = _score(y_test[paired_mask], test_predictions[paired_mask])
                    paired_baseline = _score(y_test[paired_mask], baseline_values[paired_mask])
                    baseline_mae = paired_baseline["mae"]
                    skill_pct = None if not baseline_mae else (baseline_mae - paired_model["mae"]) / baseline_mae * 100.0
                    paired_scores[baseline_name] = {
                        "paired_n": int(paired_mask.sum()),
                        "model_mae": paired_model["mae"],
                        "baseline_mae": baseline_mae,
                        "skill_pct": skill_pct,
                    }

                persistence_skill = paired_scores["persistence"]["skill_pct"]
                skill_rows.append({
                    "station": station,
                    "horizon": horizon_label,
                    "test_model_mae_all_valid_targets": candidate_metrics["mae"],
                    # Each comparator has its own pairwise-complete sample. Keep the
                    # corresponding model MAE, baseline MAE and N explicit.
                    "paired_model_mae_vs_persistence": paired_scores["persistence"]["model_mae"],
                    "persistence_mae": paired_scores["persistence"]["baseline_mae"],
                    "paired_test_n_vs_persistence": paired_scores["persistence"]["paired_n"],
                    "skill_vs_persistence_pct": persistence_skill,
                    "beats_persistence": bool(persistence_skill is not None and persistence_skill > 0),
                    "paired_model_mae_vs_rolling_1h": paired_scores["rolling_1h_mean"]["model_mae"],
                    "rolling_1h_mae": paired_scores["rolling_1h_mean"]["baseline_mae"],
                    "paired_test_n_vs_rolling_1h": paired_scores["rolling_1h_mean"]["paired_n"],
                    "skill_vs_rolling_1h_pct": paired_scores["rolling_1h_mean"]["skill_pct"],
                    "paired_model_mae_vs_seasonal_naive": paired_scores["seasonal_naive_24h"]["model_mae"],
                    "seasonal_naive_mae": paired_scores["seasonal_naive_24h"]["baseline_mae"],
                    "paired_test_n_vs_seasonal_naive": paired_scores["seasonal_naive_24h"]["paired_n"],
                    "skill_vs_seasonal_naive_pct": paired_scores["seasonal_naive_24h"]["skill_pct"],
                })

                covered = (y_test >= prediction_lower) & (y_test <= prediction_upper)
                interval_rows.append({
                    "station": station,
                    "horizon": horizon_label,
                    "nominal_coverage_pct": CONFORMAL_COVERAGE * 100.0,
                    "empirical_test_coverage_pct": float(covered.mean() * 100.0),
                    "mean_interval_width_ug_m3": float(np.mean(prediction_upper - prediction_lower)),
                    "validation_calibration_count": calibration_count,
                    "validation_absolute_residual_quantile": quantile_level,
                    "calibration_radius_ug_m3": calibration_radius,
                })

                test_output = test[["origin_timestamp_utc", "target_timestamp_utc"]].copy()
                test_output.insert(0, "horizon", horizon_label)
                test_output.insert(0, "station", station)
                test_output["actual_pm25_ug_m3"] = y_test
                test_output["persistence_prediction"] = pd.to_numeric(test["baseline_persistence"], errors="coerce").to_numpy()
                test_output["rolling_1h_prediction"] = pd.to_numeric(test["baseline_rolling_1h"], errors="coerce").to_numpy()
                test_output["seasonal_naive_prediction"] = pd.to_numeric(test["baseline_seasonal_naive_24h"], errors="coerce").to_numpy()
                test_output["hgb_prediction"] = test_predictions
                test_output["prediction_lower_90"] = prediction_lower
                test_output["prediction_upper_90"] = prediction_upper
                prediction_frames.append(test_output)

                # Bounded validation permutation diagnostic; the untouched test data is never used.
                importance_n = min(600, len(X_validation))
                importance_X = X_validation.sample(n=importance_n, random_state=42)
                importance_y = validation.loc[importance_X.index, "target_pm25_ug_m3"].astype("float64")
                permutation = permutation_importance(
                    model,
                    importance_X,
                    importance_y,
                    scoring="neg_mean_absolute_error",
                    n_repeats=2,
                    random_state=42,
                    n_jobs=1,
                )
                for feature, mean_value, std_value in zip(feature_columns, permutation.importances_mean, permutation.importances_std):
                    importance_rows.append({
                        "station": station,
                        "horizon": horizon_label,
                        "feature": feature,
                        "importance_mean": float(mean_value),
                        "importance_std": float(std_value),
                        "validation_sample_n": importance_n,
                    })

                split_rows.append({
                    "station": station,
                    "horizon": horizon_label,
                    **split_bounds,
                    "train_rows": len(train),
                    "validation_rows": len(validation),
                    "test_rows": len(test),
                    "feature_count": len(feature_columns),
                    "negative_pm25_source_values": supervised.negative_pm25_rows,
                })

        metrics = pd.DataFrame(metric_rows)
        skill = pd.DataFrame(skill_rows)
        splits = pd.DataFrame(split_rows)
        intervals = pd.DataFrame(interval_rows)
        predictions = pd.concat(prediction_frames, ignore_index=True)
        importance = pd.DataFrame(importance_rows)

        _write_csv(metrics, staging / "forecast_metrics_by_station_horizon.csv")
        _write_csv(skill, staging / "forecast_skill_vs_baselines.csv")
        _write_csv(splits, staging / "forecast_split_summary.csv")
        _write_csv(intervals, staging / "prediction_interval_summary.csv")
        _write_csv(predictions, staging / "forecast_test_predictions.csv")
        _write_csv(importance, staging / "permutation_feature_importance.csv")
        chart_names = _plot_metrics(metrics, importance, predictions, staging / "charts")

        pm25_count = int(pd.to_numeric(pollutant[TARGET_COLUMN], errors="coerce").notna().sum())
        negative_total = int(sum(negative_values_excluded.values()))
        undercovered = intervals.loc[
            intervals["empirical_test_coverage_pct"] < (CONFORMAL_COVERAGE * 100.0)
        ]
        materially_undercovered = intervals.loc[
            intervals["empirical_test_coverage_pct"] < 80.0
        ]
        summary = {
            "phase": "phase5_pm25_forecasting",
            "status": "completed_with_review_flags",
            "run_id": run_id,
            "generated_utc": generated,
            "phase3_run_id": provenance.get("phase3_run_id"),
            "source_files_verified": provenance.get("source_files_verified"),
            "pollutant_observations": int(len(pollutant)),
            "pm25_valid_observations_in_source": pm25_count,
            "negative_pm25_values_excluded": negative_total,
            "station_count": len(EXPECTED_STATIONS),
            "stations": list(EXPECTED_STATIONS),
            "horizons": list(HORIZONS),
            "candidate_model": "HistGradientBoostingRegressor",
            "candidate_models_trained": models_trained,
            "baseline_models_compared": ["persistence", "rolling_1h_mean", "seasonal_naive_24h"],
            "split": {"train_fraction": 0.70, "validation_fraction": 0.15, "test_fraction": 0.15, "method": "chronological_by_target_timestamp"},
            "prediction_interval_nominal_coverage": CONFORMAL_COVERAGE,
            "feature_count": feature_count,
            "historical_aqi_used_for_pm25_training": False,
            "future_weather_measurements_used": False,
            "missing_values_imputed_in_source_data": False,
            "random_row_split_used": False,
            "models_promoted_to_production": 0,
            "test_skill_positive_station_horizons": int(skill["beats_persistence"].sum()),
            "test_station_horizon_combinations": int(len(skill)),
            "prediction_interval_undercoverage_combinations": int(len(undercovered)),
            "prediction_interval_material_undercoverage_combinations_below_80_pct": int(len(materially_undercovered)),
            "stations_with_material_interval_undercoverage": sorted(materially_undercovered["station"].unique().tolist()),
            "charts": chart_names,
            "phase3_provenance": provenance,
            "software": {
                "python": platform.python_version(),
                "pandas": pd.__version__,
                "numpy": np.__version__,
                "scikit_learn": sklearn.__version__,
                "joblib": joblib.__version__,
            },
        }
        (staging / "PHASE5_FORECAST_REPORT.md").write_text(_build_report(summary, skill, intervals), encoding="utf-8")
        _write_json(staging / "phase5_summary.json", summary)

        output_records = []
        for path in sorted(staging.rglob("*")):
            if path.is_file() and path.name != "phase5_manifest.json":
                output_records.append({
                    "path": path.relative_to(staging).as_posix(),
                    "bytes": path.stat().st_size,
                    "sha256": _sha256(path),
                })
        manifest = {"run_id": run_id, "status": "verified", "output_count": len(output_records), "outputs": output_records}
        _write_json(staging / "phase5_manifest.json", manifest)

        # Verify every staged report, chart, prediction and model artifact before publishing.
        for record in output_records:
            path = staging / record["path"]
            if path.stat().st_size != record["bytes"] or _sha256(path) != record["sha256"]:
                raise Phase5Error(f"Output integrity check failed before publish: {record['path']}")
        destination = runs_dir / run_id
        if destination.exists():
            raise Phase5Error(f"Run destination already exists: {destination}")
        os.replace(staging, destination)

        report_root.mkdir(parents=True, exist_ok=True)
        for name in ("PHASE5_FORECAST_REPORT.md", "phase5_summary.json", "phase5_manifest.json"):
            source = destination / name
            temporary = report_root / (name + ".tmp")
            temporary.write_bytes(source.read_bytes())
            os.replace(temporary, report_root / name)
        return summary
    except Exception:
        if staging.exists():
            import shutil
            shutil.rmtree(staging, ignore_errors=True)
        raise


def run_phase5() -> dict[str, Any]:
    """Load manifest-verified Phase 3 Parquet inputs and run the forecasting experiment."""
    try:
        from app.eda.analysis import load_phase3_frames
        pollutant, _historical, provenance = load_phase3_frames()
    except Exception as exc:
        raise Phase5Error(
            f"Could not load verified Phase 3 data: {type(exc).__name__}: {exc}. "
            "Run RUN_PHASE5.bat from the project root; it rebuilds and verifies the curated data first."
        ) from exc
    return run_phase5_from_frames(pollutant, provenance)


def verify_phase5_outputs(report_root: Path | None = None) -> dict[str, Any]:
    report_root = Path(report_root or REPORT_DIR)
    manifest_path = report_root / "phase5_manifest.json"
    if not manifest_path.is_file():
        raise Phase5Error(f"Phase 5 manifest is missing: {manifest_path}")
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        summary = json.loads((report_root / "phase5_summary.json").read_text(encoding="utf-8"))
    except Exception as exc:
        raise Phase5Error(f"Could not read Phase 5 manifest/summary: {exc}") from exc
    run_dir = report_root / "runs" / str(manifest.get("run_id"))
    if not run_dir.is_dir():
        raise Phase5Error(f"Versioned Phase 5 run directory is missing: {run_dir}")
    verified = 0
    for record in manifest.get("outputs", []):
        path = run_dir / record["path"]
        if not path.is_file():
            raise Phase5Error(f"Published Phase 5 output is missing: {record['path']}")
        if path.stat().st_size != record["bytes"] or _sha256(path) != record["sha256"]:
            raise Phase5Error(f"Published Phase 5 output hash mismatch: {record['path']}")
        verified += 1
    if summary.get("run_id") != manifest.get("run_id"):
        raise Phase5Error("Phase 5 summary and manifest run IDs do not match.")
    expected_model_count = len(EXPECTED_STATIONS) * len(HORIZONS)
    if summary.get("candidate_models_trained") != expected_model_count:
        raise Phase5Error(f"Expected {expected_model_count} models; found {summary.get('candidate_models_trained')}.")
    for name in ("PHASE5_FORECAST_REPORT.md", "phase5_summary.json", "phase5_manifest.json"):
        latest = report_root / name
        versioned = run_dir / name
        if not latest.is_file() or not versioned.is_file():
            raise Phase5Error(f"Latest Phase 5 output is missing: {name}")
        if latest.read_bytes() != versioned.read_bytes():
            raise Phase5Error(f"Latest Phase 5 pointer does not match the versioned run: {name}")
    model_files = list((run_dir / "models").glob("*.joblib"))
    chart_files = list((run_dir / "charts").glob("*.png"))
    if len(model_files) != expected_model_count:
        raise Phase5Error(f"Expected {expected_model_count} serialized models; found {len(model_files)}.")
    expected_chart_count = len(EXPECTED_STATIONS) + 4
    if len(chart_files) != expected_chart_count:
        raise Phase5Error(f"Expected {expected_chart_count} diagnostic charts; found {len(chart_files)}.")
    return {"verified_outputs": verified, "run_id": manifest["run_id"], "models": summary["candidate_models_trained"], "charts": len(chart_files)}
