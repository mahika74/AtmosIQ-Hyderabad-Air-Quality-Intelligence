from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd


class ForecastEvaluationError(ValueError):
    """Raised when forecast records cannot be reconciled with observed outcomes."""


REQUIRED_FORECAST_COLUMNS = {
    "station",
    "horizon",
    "origin_timestamp_utc",
    "target_timestamp_utc",
    "actual_pm25_ug_m3",
    "persistence_prediction",
    "rolling_1h_prediction",
    "seasonal_naive_prediction",
    "hgb_prediction",
    "prediction_lower_90",
    "prediction_upper_90",
}

FEEDBACK_TEMPLATE_COLUMNS = [
    "forecast_id",
    "model_version",
    "station",
    "horizon",
    "origin_timestamp_utc",
    "target_timestamp_utc",
    "prediction_pm25_ug_m3",
    "prediction_lower_90_ug_m3",
    "prediction_upper_90_ug_m3",
    "actual_observed_pm25_ug_m3",
    "actual_observed_at_utc",
    "observation_source",
]


def _metrics(group: pd.DataFrame) -> dict[str, Any]:
    actual = pd.to_numeric(group["actual_pm25_ug_m3"], errors="coerce")
    predicted = pd.to_numeric(group["hgb_prediction"], errors="coerce")
    valid = actual.notna() & predicted.notna() & np.isfinite(actual) & np.isfinite(predicted)
    pair = group.loc[valid].copy()
    if pair.empty:
        return {"n": 0, "mae_ug_m3": None, "rmse_ug_m3": None, "bias_ug_m3": None, "p95_absolute_error_ug_m3": None}
    y = pd.to_numeric(pair["actual_pm25_ug_m3"], errors="coerce").to_numpy(dtype="float64")
    p = pd.to_numeric(pair["hgb_prediction"], errors="coerce").to_numpy(dtype="float64")
    error = p - y
    return {
        "n": int(len(pair)),
        "mae_ug_m3": float(np.mean(np.abs(error))),
        "rmse_ug_m3": float(np.sqrt(np.mean(error**2))),
        "bias_ug_m3": float(np.mean(error)),
        "p95_absolute_error_ug_m3": float(np.quantile(np.abs(error), 0.95)),
    }


def evaluate_forecast_predictions(predictions: pd.DataFrame) -> dict[str, pd.DataFrame]:
    missing = REQUIRED_FORECAST_COLUMNS.difference(predictions.columns)
    if missing:
        raise ForecastEvaluationError(f"Phase 5 prediction file is missing columns: {sorted(missing)}")
    if predictions.empty:
        raise ForecastEvaluationError("Phase 5 forecast prediction table is empty.")

    work = predictions.copy()
    for column in ("origin_timestamp_utc", "target_timestamp_utc"):
        work[column] = pd.to_datetime(work[column], utc=True, errors="coerce")
    if work[["origin_timestamp_utc", "target_timestamp_utc"]].isna().any().any():
        raise ForecastEvaluationError("Forecast prediction table contains invalid origin/target timestamps.")
    if work.duplicated(["station", "horizon", "target_timestamp_utc"]).any():
        raise ForecastEvaluationError("Duplicate station/horizon/target timestamp forecasts found.")
    work["actual_pm25_ug_m3"] = pd.to_numeric(work["actual_pm25_ug_m3"], errors="coerce")
    work["hgb_prediction"] = pd.to_numeric(work["hgb_prediction"], errors="coerce")
    work["prediction_lower_90"] = pd.to_numeric(work["prediction_lower_90"], errors="coerce")
    work["prediction_upper_90"] = pd.to_numeric(work["prediction_upper_90"], errors="coerce")
    work = work.dropna(subset=["actual_pm25_ug_m3", "hgb_prediction"]).copy()
    if work.empty:
        raise ForecastEvaluationError("No paired forecast/actual rows remain after validating numeric values.")
    work["absolute_error_ug_m3"] = (work["hgb_prediction"] - work["actual_pm25_ug_m3"]).abs()
    work["signed_error_ug_m3"] = work["hgb_prediction"] - work["actual_pm25_ug_m3"]
    work["interval_width_ug_m3"] = work["prediction_upper_90"] - work["prediction_lower_90"]
    work["inside_interval_90"] = work["actual_pm25_ug_m3"].between(work["prediction_lower_90"], work["prediction_upper_90"])
    work["target_month_ist"] = work["target_timestamp_utc"].dt.tz_convert("Asia/Kolkata").dt.strftime("%Y-%m")

    summary_rows = []
    for (station, horizon), group in work.groupby(["station", "horizon"], sort=True):
        metric = _metrics(group)
        baseline = pd.to_numeric(group["persistence_prediction"], errors="coerce")
        actual = pd.to_numeric(group["actual_pm25_ug_m3"], errors="coerce")
        candidate = pd.to_numeric(group["hgb_prediction"], errors="coerce")
        paired = actual.notna() & baseline.notna() & candidate.notna()
        if paired.any():
            baseline_mae = float(np.mean(np.abs(actual[paired] - baseline[paired])))
            candidate_paired_mae = float(np.mean(np.abs(actual[paired] - candidate[paired])))
            skill = None if baseline_mae == 0 else (baseline_mae - candidate_paired_mae) / baseline_mae * 100.0
        else:
            baseline_mae = candidate_paired_mae = skill = None
        interval_valid = group[["prediction_lower_90", "prediction_upper_90", "actual_pm25_ug_m3"]].notna().all(axis=1)
        interval_coverage = float(group.loc[interval_valid, "inside_interval_90"].mean() * 100.0) if interval_valid.any() else None
        interval_width = float(group.loc[interval_valid, "interval_width_ug_m3"].mean()) if interval_valid.any() else None
        summary_rows.append(
            {
                "station": station,
                "horizon": horizon,
                **metric,
                "paired_persistence_n": int(paired.sum()),
                "persistence_mae_ug_m3": baseline_mae,
                "candidate_mae_on_paired_rows_ug_m3": candidate_paired_mae,
                "skill_vs_persistence_pct": skill,
                "beats_persistence_on_paired_rows": bool(skill is not None and skill > 0),
                "test_interval_coverage_pct": interval_coverage,
                "mean_interval_width_ug_m3": interval_width,
                "interval_status": (
                    "under_80_percent_review" if interval_coverage is not None and interval_coverage < 80.0
                    else "below_nominal_90_review" if interval_coverage is not None and interval_coverage < 90.0
                    else "at_or_above_nominal_90" if interval_coverage is not None
                    else "not_available"
                ),
            }
        )
    by_station_horizon = pd.DataFrame(summary_rows)

    monthly_rows = []
    for (station, horizon, month), group in work.groupby(["station", "horizon", "target_month_ist"], sort=True):
        metrics = _metrics(group)
        coverage = float(group["inside_interval_90"].mean() * 100.0) if group["inside_interval_90"].notna().any() else None
        monthly_rows.append({"station": station, "horizon": horizon, "target_month_ist": month, **metrics, "interval_coverage_pct": coverage})
    by_month = pd.DataFrame(monthly_rows)
    drift_rows = []
    if not by_month.empty:
        for (station, horizon), group in by_month.groupby(["station", "horizon"], sort=True):
            eligible = group.loc[group["n"].ge(100)].copy()
            median_monthly_mae = float(eligible["mae_ug_m3"].median()) if not eligible.empty else None
            for row in eligible.to_dict("records"):
                ratio = float(row["mae_ug_m3"] / median_monthly_mae) if median_monthly_mae and median_monthly_mae > 0 else None
                drift_rows.append(
                    {
                        "station": station,
                        "horizon": horizon,
                        "target_month_ist": row["target_month_ist"],
                        "n": row["n"],
                        "monthly_mae_ug_m3": row["mae_ug_m3"],
                        "median_monthly_mae_ug_m3": median_monthly_mae,
                        "mae_ratio_vs_station_horizon_monthly_median": ratio,
                        "review_flag": bool(ratio is not None and ratio >= 1.5),
                        "interpretation": "Retrospective error-variation screen only; not a validated live drift detector.",
                    }
                )
    drift = pd.DataFrame(drift_rows)

    band_rows = []
    for (station, horizon), group in work.groupby(["station", "horizon"], sort=True):
        group = group.copy()
        # Relative station/horizon quartiles are descriptive data slices, not health/AQI bands.
        ranks = group["actual_pm25_ug_m3"].rank(method="first", pct=True)
        group["actual_quantile_band"] = pd.cut(
            ranks,
            bins=[0.0, 0.25, 0.50, 0.75, 1.0],
            labels=["Q1_lowest", "Q2", "Q3", "Q4_highest"],
            include_lowest=True,
        ).astype("string")
        for band, band_group in group.groupby("actual_quantile_band", sort=True, observed=True):
            metric = _metrics(band_group)
            band_rows.append(
                {
                    "station": station,
                    "horizon": horizon,
                    "actual_quantile_band": str(band),
                    **metric,
                    "interpretation": "Within-station/horizon test-set concentration quantile; not a regulatory category.",
                }
            )
    by_concentration_band = pd.DataFrame(band_rows)

    interval_review = by_station_horizon[
        ["station", "horizon", "n", "test_interval_coverage_pct", "mean_interval_width_ug_m3", "interval_status"]
    ].copy()
    feedback_template = pd.DataFrame(columns=FEEDBACK_TEMPLATE_COLUMNS)

    return {
        "predictions_evaluated": work,
        "by_station_horizon": by_station_horizon,
        "by_month": by_month,
        "by_concentration_band": by_concentration_band,
        "drift_review": drift,
        "interval_review": interval_review,
        "feedback_template": feedback_template,
    }
