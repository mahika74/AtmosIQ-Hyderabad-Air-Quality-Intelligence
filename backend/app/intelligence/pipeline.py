from __future__ import annotations

import hashlib
import json
import os
import platform
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from app.data_pipeline.config import PROJECT_ROOT
from app.eda.analysis import load_phase3_frames
from app.forecasting.pipeline import verify_phase5_outputs

from .anomalies import detect_anomaly_observations, group_pollution_event_candidates
from .config import (
    ANOMALY_MIN_DELTA,
    ANOMALY_MIN_HISTORY_SLOTS,
    ANOMALY_ROBUST_SCORE_THRESHOLD,
    ANOMALY_WINDOW_SLOTS,
    EXPECTED_ROWS,
    EXPECTED_ROWS_PER_STATION,
    EXPECTED_STATIONS,
    LOCAL_TIMEZONE,
    REPORT_DIR,
    load_geo_registry,
)
from .forecast_evaluation import evaluate_forecast_predictions
from .spatial import build_spatial_products


class Phase6Error(RuntimeError):
    """Raised when a Phase 6 input or output integrity check fails."""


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


def _finite(value: Any) -> float | None:
    if value is None or pd.isna(value):
        return None
    number = float(value)
    return number if np.isfinite(number) else None


def _validate_production_inputs(pollutant: pd.DataFrame, forecast_predictions: pd.DataFrame) -> dict[str, Any]:
    if pollutant.empty:
        raise Phase6Error("Phase 3 pollutant observations are empty.")
    if len(pollutant) != EXPECTED_ROWS:
        raise Phase6Error(f"Expected {EXPECTED_ROWS:,} pollutant observations; found {len(pollutant):,}.")
    station_names = tuple(sorted(pollutant["station_name"].astype(str).unique()))
    if station_names != tuple(sorted(EXPECTED_STATIONS)):
        raise Phase6Error(f"Expected four pilot stations {EXPECTED_STATIONS}; found {station_names}.")
    rows_by_station = pollutant.groupby("station_name").size().to_dict()
    for station in EXPECTED_STATIONS:
        if int(rows_by_station.get(station, 0)) != EXPECTED_ROWS_PER_STATION:
            raise Phase6Error(f"{station}: expected {EXPECTED_ROWS_PER_STATION:,} rows, found {rows_by_station.get(station, 0)}.")
    if forecast_predictions.empty:
        raise Phase6Error("Phase 5 forecast_test_predictions.csv is empty.")
    geo = load_geo_registry()
    return {
        "pollutant_observations": len(pollutant),
        "station_count": len(station_names),
        "rows_by_station": {key: int(value) for key, value in rows_by_station.items()},
        "forecast_test_predictions": len(forecast_predictions),
        "coordinate_statuses": sorted({row["coordinate_status"] for row in geo["stations"]}),
    }


def _plot_outputs(
    anomalies: pd.DataFrame,
    events: pd.DataFrame,
    spatial: dict[str, Any],
    forecast: dict[str, pd.DataFrame],
    output_dir: Path,
) -> list[str]:
    output_dir.mkdir(parents=True, exist_ok=True)
    created: list[str] = []

    # Station anomaly counts; this is a count of algorithm flags, not event severity or risk.
    if anomalies.empty:
        counts = pd.DataFrame({"station_name": list(EXPECTED_STATIONS), "count": [0] * len(EXPECTED_STATIONS)})
    else:
        counts = anomalies.groupby("station_name").size().reindex(EXPECTED_STATIONS, fill_value=0).rename("count").reset_index()
    fig, ax = plt.subplots(figsize=(8, 4.5))
    ax.bar(counts["station_name"], counts["count"])
    ax.set_title("PM2.5 / PM10 statistical anomaly observations by station")
    ax.set_ylabel("Flagged observations")
    ax.tick_params(axis="x", rotation=20)
    ax.grid(axis="y", alpha=0.25)
    fig.tight_layout()
    fig.savefig(output_dir / "anomaly_observation_counts.png", dpi=150)
    plt.close(fig)
    created.append("anomaly_observation_counts.png")

    # Reference coordinate map only; no basemap or interpolation is drawn.
    registry = spatial["registry"]["stations"]
    fig, ax = plt.subplots(figsize=(7, 6))
    for row in registry:
        ax.scatter(float(row["longitude"]), float(row["latitude"]), s=55)
        ax.annotate(row["station"], (float(row["longitude"]), float(row["latitude"])), xytext=(5, 4), textcoords="offset points", fontsize=8)
    ax.set_title("Hyderabad monitoring station reference candidates\n(no spatial interpolation; coordinates require TSPCB confirmation)")
    ax.set_xlabel("Longitude")
    ax.set_ylabel("Latitude")
    ax.grid(alpha=0.25)
    fig.tight_layout()
    fig.savefig(output_dir / "station_reference_locations.png", dpi=150)
    plt.close(fig)
    created.append("station_reference_locations.png")

    monthly = forecast["by_month"]
    if not monthly.empty:
        fig, ax = plt.subplots(figsize=(10, 5))
        chosen = monthly.loc[monthly["horizon"].eq("6h")]
        for station, group in chosen.groupby("station", sort=True):
            ax.plot(group["target_month_ist"], group["mae_ug_m3"], marker="o", label=station)
        ax.set_title("Retrospective PM2.5 forecast MAE by month — 6-hour horizon")
        ax.set_ylabel("MAE (µg/m³)")
        ax.set_xlabel("Target month (IST)")
        ax.tick_params(axis="x", rotation=25)
        ax.grid(alpha=0.25)
        ax.legend(fontsize=8)
        fig.tight_layout()
        fig.savefig(output_dir / "forecast_monthly_error_review.png", dpi=150)
        plt.close(fig)
        created.append("forecast_monthly_error_review.png")

    intervals = forecast["interval_review"]
    if not intervals.empty:
        fig, ax = plt.subplots(figsize=(10, 5))
        pivot = intervals.pivot(index="station", columns="horizon", values="test_interval_coverage_pct")
        pivot = pivot.reindex(index=EXPECTED_STATIONS, columns=["1h", "3h", "6h", "12h", "24h"])
        pivot.plot(kind="bar", ax=ax)
        ax.axhline(90.0, linestyle="--", linewidth=1.2, label="Nominal 90%")
        ax.set_title("Empirical forecast interval coverage on chronological test data")
        ax.set_ylabel("Test coverage (%)")
        ax.set_xlabel("")
        ax.tick_params(axis="x", rotation=15)
        ax.legend(fontsize=8, ncol=3)
        ax.grid(axis="y", alpha=0.25)
        fig.tight_layout()
        fig.savefig(output_dir / "forecast_interval_coverage_review.png", dpi=150)
        plt.close(fig)
        created.append("forecast_interval_coverage_review.png")

    if not events.empty:
        top = events.groupby(["station_name", "pollutant"]).size().rename("event_candidates").reset_index()
        pivot = top.pivot(index="station_name", columns="pollutant", values="event_candidates").fillna(0).reindex(EXPECTED_STATIONS, fill_value=0)
    else:
        pivot = pd.DataFrame(0, index=EXPECTED_STATIONS, columns=["PM2.5", "PM10"])
    fig, ax = plt.subplots(figsize=(8, 4.5))
    pivot.plot(kind="bar", ax=ax)
    ax.set_title("Grouped statistical event candidates by station")
    ax.set_ylabel("Candidate groups")
    ax.set_xlabel("")
    ax.tick_params(axis="x", rotation=20)
    ax.legend(fontsize=8)
    ax.grid(axis="y", alpha=0.25)
    fig.tight_layout()
    fig.savefig(output_dir / "event_candidate_counts.png", dpi=150)
    plt.close(fig)
    created.append("event_candidate_counts.png")
    return created


def _build_report(
    summary: dict[str, Any],
    station_summary: pd.DataFrame,
    anomaly_summary: pd.DataFrame,
    forecast_summary: pd.DataFrame,
    interval_review: pd.DataFrame,
) -> str:
    station_lines = [
        f"| {row.station} | {row.pollutant} | {row.coverage_pct:.2f}% | {row.median_ug_m3:.2f} | {row.p95_ug_m3:.2f} | {row.coordinate_status} |"
        for row in station_summary.itertuples(index=False)
    ]
    anomaly_lines = [
        f"| {row.station_name} | {row.pollutant} | {int(row.anomaly_observations)} | {int(row.event_candidates)} |"
        for row in anomaly_summary.itertuples(index=False)
    ]
    forecast_lines = [
        f"| {row.station} | {row.horizon} | {int(row.n)} | {row.mae_ug_m3:.3f} | {row.skill_vs_persistence_pct if pd.notna(row.skill_vs_persistence_pct) else float('nan'):.2f}% | {row.interval_status} |"
        for row in forecast_summary.itertuples(index=False)
    ]
    undercovered = int(interval_review["test_interval_coverage_pct"].lt(90.0).sum()) if not interval_review.empty else 0
    return "\n".join(
        [
            "# AtmosIQ — Phase 6 Original Intelligence Report",
            "",
            f"**Run ID:** `{summary['run_id']}`  ",
            f"**Status:** `{summary['status']}`  ",
            f"**Generated (UTC):** {summary['generated_utc']}",
            "",
            "## Executive summary",
            "",
            f"- Pollutant observations analysed: **{summary['pollutant_observations']:,}**.",
            f"- Statistical anomaly observations: **{summary['anomaly_observation_count']:,}**.",
            f"- Grouped event candidates: **{summary['event_candidate_count']:,}**.",
            f"- Monitoring stations compared: **{summary['station_count']}**.",
            f"- Retrospective forecast rows evaluated: **{summary['forecast_prediction_rows_evaluated']:,}**.",
            f"- Station/horizon forecast combinations evaluated: **{summary['forecast_combinations_evaluated']}**.",
            f"- Nominal 90% intervals below nominal test coverage: **{undercovered}/{len(interval_review)}**.",
            "- No spatial interpolation, causal attribution, health alert or model promotion was performed.",
            "",
            "## 1. Pollution Event Intelligence",
            "",
            "Detection compares each observation with a trailing seven-day station-specific baseline. The current row is excluded from its own baseline. A rolling median and interquartile scale provide a robust score. A minimum absolute increase is also required. Grouped candidates require at least two flagged observations within 30 minutes, or one extreme-score observation.",
            "",
            "Thresholds are analytical review settings, not statutory thresholds or health-risk categories. Flags indicate unusual station measurements only. They do not prove a real-world pollution incident, source, cause or exposure.",
            "",
            "| Station | Pollutant | Flagged observations | Grouped candidates |",
            "|---|---|---:|---:|",
            *anomaly_lines,
            "",
            "## 2. Hyperlocal / Station Intelligence",
            "",
            "Station comparisons use concurrent 15-minute timestamps. The monthly comparison table reports each station's difference from the median of stations that had a measurement at that same timestamp. The station map and GeoJSON use external coordinate reference candidates; every coordinate remains explicitly unverified against the TSPCB station register.",
            "",
            "No values are interpolated between stations. Four monitoring points are not sufficient to estimate continuous neighbourhood pollution surfaces or describe every nearby locality. Straight-line station distances are approximate Haversine distances, not travel distances.",
            "",
            "| Station | Pollutant | Coverage | Median (µg/m³) | P95 (µg/m³) | Coordinate status |",
            "|---|---|---:|---:|---:|---|",
            *station_lines,
            "",
            "## 3. Self-Evaluating Forecast Intelligence",
            "",
            "Phase 5 out-of-sample forecasts are reconciled against their recorded test-period observations. Metrics are grouped by station and horizon, by target month (IST), and by within-station/horizon concentration quartile. The monthly error screen is retrospective and is not a validated real-time drift detector.",
            "",
            "| Station | Horizon | Paired rows | MAE (µg/m³) | Skill vs persistence | Interval review |",
            "|---|---:|---:|---:|---:|---|",
            *forecast_lines,
            "",
            "Prediction-interval coverage is re-evaluated on the same stored test predictions. An interval below its nominal 90% coverage remains unsuitable for operational confidence at that station/horizon. The Phase 5 findings for IITH Kandi and New Malakpet remain important review items.",
            "",
            "## Engineering safeguards and limitations",
            "",
            "1. Original CSV files remain immutable; Phase 3 source manifests are retained.",
            "2. Anomaly baselines use prior observations only; no future sample contributes to a past baseline.",
            "3. Missing pollutant values are not imputed or forward-filled.",
            "4. Duplicate station/timestamp observations block Phase 6 analysis.",
            "5. Coordinates are external reference candidates and require TSPCB confirmation before public operational use.",
            "6. No spatial interpolation, neighbourhood-level estimate or citywide pollution surface is generated.",
            "7. Anomaly candidates are not confirmed pollution events and do not identify a cause.",
            "8. Forecast evaluation is retrospective on the Phase 5 chronological test set; it is not live forecast monitoring.",
            "9. Historical AQI remains separate from PM2.5 concentration forecasts.",
            "10. No model is promoted to production by Phase 6.",
            "",
            "## Output files",
            "",
            "- `anomaly_observations.csv` — individual station/pollutant anomalies.",
            "- `pollution_event_candidates.csv` — grouped investigation candidates.",
            "- `station_hyperlocal_summary.csv` — station-level PM summaries and coordinate caveats.",
            "- `same_timestamp_monthly_station_comparison.csv` — concurrent station-relative monthly comparisons.",
            "- `station_pairwise_associations.csv` — same-time station co-movement.",
            "- `station_pairwise_distances.csv` — approximate straight-line distances.",
            "- `station_locations.geojson` — map-ready external coordinate candidates.",
            "- `forecast_performance_by_station_horizon.csv` — forecast evaluation by station/horizon.",
            "- `forecast_performance_by_month.csv` — temporal forecast error review.",
            "- `forecast_performance_by_concentration_band.csv` — within-sample quartile diagnostics.",
            "- `forecast_error_drift_review.csv` — retrospective review flags.",
            "- `forecast_interval_calibration_review.csv` — test coverage and interval width.",
            "- `forecast_feedback_template.csv` — schema for future actual-observation reconciliation.",
            "- `charts/` — Phase 6 diagnostic charts.",
            "",
            f"**Phase 6 status:** `{summary['status']}`.",
            "",
        ]
    )


def run_phase6_from_frames(
    pollutant: pd.DataFrame,
    forecast_predictions: pd.DataFrame,
    provenance: dict[str, Any],
    report_root: Path | None = None,
) -> dict[str, Any]:
    report_root = Path(report_root or REPORT_DIR)
    try:
        input_check = _validate_production_inputs(pollutant, forecast_predictions)
        if int(provenance.get("source_files_verified", 0)) != 8:
            raise Phase6Error("Phase 3 provenance must verify all eight original CSV files.")
        if provenance.get("phase3_run_id") is None:
            raise Phase6Error("Phase 3 provenance is missing its run ID.")
    except Exception as exc:
        if isinstance(exc, Phase6Error):
            raise
        raise Phase6Error(f"Phase 6 input validation failed: {type(exc).__name__}: {exc}") from exc

    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    generated = datetime.now(timezone.utc).isoformat()
    runs_dir = report_root / "runs"
    runs_dir.mkdir(parents=True, exist_ok=True)
    staging = report_root / f".staging_{run_id}"
    if staging.exists():
        import shutil
        shutil.rmtree(staging)
    staging.mkdir(parents=True)

    try:
        registry = load_geo_registry()
        anomaly_observations = detect_anomaly_observations(pollutant)
        events = group_pollution_event_candidates(anomaly_observations)
        spatial = build_spatial_products(pollutant, registry)
        forecast = evaluate_forecast_predictions(forecast_predictions)

        anomaly_counts = anomaly_observations.groupby(["station_name", "pollutant"]).size().rename("anomaly_observations").reset_index() if not anomaly_observations.empty else pd.DataFrame(columns=["station_name", "pollutant", "anomaly_observations"])
        event_counts = events.groupby(["station_name", "pollutant"]).size().rename("event_candidates").reset_index() if not events.empty else pd.DataFrame(columns=["station_name", "pollutant", "event_candidates"])
        anomaly_summary = anomaly_counts.merge(event_counts, on=["station_name", "pollutant"], how="outer").fillna(0)
        station_summary = spatial["station_summary"]
        forecast_summary = forecast["by_station_horizon"]
        interval_review = forecast["interval_review"]

        output_tables = {
            "anomaly_observations.csv": anomaly_observations,
            "pollution_event_candidates.csv": events,
            "anomaly_summary_by_station_pollutant.csv": anomaly_summary,
            "station_hyperlocal_summary.csv": station_summary,
            "same_timestamp_monthly_station_comparison.csv": spatial["same_timestamp_monthly_comparison"],
            "station_pairwise_associations.csv": spatial["station_pairwise_associations"],
            "station_pairwise_distances.csv": spatial["station_pairwise_distances"],
            "forecast_performance_by_station_horizon.csv": forecast["by_station_horizon"],
            "forecast_performance_by_month.csv": forecast["by_month"],
            "forecast_performance_by_concentration_band.csv": forecast["by_concentration_band"],
            "forecast_error_drift_review.csv": forecast["drift_review"],
            "forecast_interval_calibration_review.csv": forecast["interval_review"],
            "forecast_feedback_template.csv": forecast["feedback_template"],
        }
        for name, frame in output_tables.items():
            _write_csv(frame, staging / name)

        geojson_path = staging / "station_locations.geojson"
        geojson_path.write_text(json.dumps(spatial["geojson"], indent=2, ensure_ascii=False), encoding="utf-8")
        geo_metadata_path = staging / "station_coordinate_provenance.json"
        _write_json(geo_metadata_path, spatial["registry"])
        chart_names = _plot_outputs(anomaly_observations, events, spatial, forecast, staging / "charts")

        undercovered_count = int(interval_review["test_interval_coverage_pct"].lt(90.0).sum()) if not interval_review.empty else 0
        undercovered_below_80 = int(interval_review["test_interval_coverage_pct"].lt(80.0).sum()) if not interval_review.empty else 0
        summary = {
            "phase": "phase6_original_intelligence",
            "status": "completed_with_review_flags",
            "run_id": run_id,
            "generated_utc": generated,
            "phase3_run_id": provenance.get("phase3_run_id"),
            "phase5_run_id": provenance.get("phase5_run_id"),
            "source_files_verified": int(provenance.get("source_files_verified", 0)),
            "pollutant_observations": int(len(pollutant)),
            "station_count": int(input_check["station_count"]),
            "anomaly_observation_count": int(len(anomaly_observations)),
            "event_candidate_count": int(len(events)),
            "forecast_prediction_rows_evaluated": int(len(forecast_predictions)),
            "forecast_combinations_evaluated": int(len(forecast_summary)),
            "forecast_intervals_below_nominal_90_pct": undercovered_count,
            "forecast_intervals_below_80_pct": undercovered_below_80,
            "coordinate_status": "external_reference_candidates_unverified",
            "spatial_interpolation_performed": False,
            "causal_attribution_performed": False,
            "missing_values_imputed": False,
            "historical_aqi_used_as_pm25": False,
            "models_trained_in_phase6": False,
            "model_promotions": 0,
            "anomaly_parameters": {
                "baseline_window_days": 7,
                "minimum_history_hours": 24,
                "robust_score_threshold": ANOMALY_ROBUST_SCORE_THRESHOLD,
                "minimum_increase_ug_m3": ANOMALY_MIN_DELTA,
                "interpretation": "Review signal only; not a regulatory/health threshold.",
            },
            "coordinate_sources": [
                {"station": row["station"], "url": row["coordinate_source_url"], "status": row["coordinate_status"]}
                for row in registry["stations"]
            ],
            "input_preflight": input_check,
            "charts": chart_names,
            "tables": list(output_tables),
            "software": {"python": platform.python_version(), "pandas": pd.__version__, "numpy": np.__version__},
        }
        _write_json(staging / "phase6_summary.json", summary)
        (staging / "PHASE6_INTELLIGENCE_REPORT.md").write_text(
            _build_report(summary, station_summary, anomaly_summary, forecast_summary, interval_review),
            encoding="utf-8",
        )

        output_records = []
        for path in sorted(staging.rglob("*")):
            if path.is_file() and path.name != "phase6_manifest.json":
                output_records.append({"path": path.relative_to(staging).as_posix(), "bytes": path.stat().st_size, "sha256": _sha256(path)})
        manifest = {
            "run_id": run_id,
            "status": "verified",
            "output_count": len(output_records),
            "phase3_run_id": provenance.get("phase3_run_id"),
            "phase5_run_id": provenance.get("phase5_run_id"),
            "outputs": output_records,
        }
        _write_json(staging / "phase6_manifest.json", manifest)
        for record in output_records:
            path = staging / record["path"]
            if path.stat().st_size != record["bytes"] or _sha256(path) != record["sha256"]:
                raise Phase6Error(f"Artifact integrity check failed before publish: {record['path']}")

        destination = runs_dir / run_id
        if destination.exists():
            raise Phase6Error(f"Phase 6 run destination already exists: {destination}")
        os.replace(staging, destination)
        report_root.mkdir(parents=True, exist_ok=True)
        for name in ("PHASE6_INTELLIGENCE_REPORT.md", "phase6_summary.json", "phase6_manifest.json"):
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


def run_phase6() -> dict[str, Any]:
    """Load verified Phase 3 and Phase 5 artifacts, then run all Phase 6 intelligence."""
    try:
        pollutant, _historical, phase3_provenance = load_phase3_frames()
        phase5_verification = verify_phase5_outputs()
        phase5_run_dir = REPORT_DIR.parent / "phase5" / "runs" / str(phase5_verification["run_id"])
        prediction_path = phase5_run_dir / "forecast_test_predictions.csv"
        if not prediction_path.is_file():
            raise Phase6Error(f"Phase 5 test predictions are missing: {prediction_path}")
        predictions = pd.read_csv(prediction_path)
        provenance = {
            **phase3_provenance,
            "phase5_run_id": phase5_verification["run_id"],
            "phase5_verified_artifacts": phase5_verification["verified_outputs"],
        }
    except Exception as exc:
        if isinstance(exc, Phase6Error):
            raise
        raise Phase6Error(
            f"Could not load verified Phase 3/5 inputs: {type(exc).__name__}: {exc}. "
            "Run RUN_PHASE6.bat from the project root; it rebuilds Phase 3/4/5 prerequisites first."
        ) from exc
    return run_phase6_from_frames(pollutant, predictions, provenance)


def verify_phase6_outputs(report_root: Path | None = None) -> dict[str, Any]:
    report_root = Path(report_root or REPORT_DIR)
    manifest_path = report_root / "phase6_manifest.json"
    if not manifest_path.is_file():
        raise Phase6Error(f"Phase 6 manifest is missing: {manifest_path}")
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        summary = json.loads((report_root / "phase6_summary.json").read_text(encoding="utf-8"))
    except Exception as exc:
        raise Phase6Error(f"Could not read Phase 6 manifest/summary: {exc}") from exc
    run_dir = report_root / "runs" / str(manifest.get("run_id"))
    if not run_dir.is_dir():
        raise Phase6Error(f"Versioned Phase 6 run directory is missing: {run_dir}")
    verified = 0
    for record in manifest.get("outputs", []):
        path = run_dir / record["path"]
        if not path.is_file():
            raise Phase6Error(f"Published Phase 6 output is missing: {record['path']}")
        if path.stat().st_size != record["bytes"] or _sha256(path) != record["sha256"]:
            raise Phase6Error(f"Published Phase 6 output hash mismatch: {record['path']}")
        verified += 1
    if summary.get("run_id") != manifest.get("run_id"):
        raise Phase6Error("Phase 6 summary and manifest run IDs do not match.")
    expected_pngs = len(summary.get("charts", []))
    actual_pngs = len(list((run_dir / "charts").glob("*.png")))
    if expected_pngs != actual_pngs or actual_pngs < 4:
        raise Phase6Error(f"Expected at least four verified Phase 6 charts; found {actual_pngs}.")
    for name in ("PHASE6_INTELLIGENCE_REPORT.md", "phase6_summary.json", "phase6_manifest.json"):
        latest = report_root / name
        versioned = run_dir / name
        if not latest.is_file() or latest.read_bytes() != versioned.read_bytes():
            raise Phase6Error(f"Latest Phase 6 pointer does not match versioned run: {name}")
    return {
        "run_id": manifest["run_id"],
        "verified_outputs": verified,
        "charts": actual_pngs,
        "anomaly_observations": summary["anomaly_observation_count"],
        "event_candidates": summary["event_candidate_count"],
        "forecast_rows_evaluated": summary["forecast_prediction_rows_evaluated"],
    }
