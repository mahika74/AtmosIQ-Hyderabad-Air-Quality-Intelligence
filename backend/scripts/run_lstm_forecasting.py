from __future__ import annotations

import argparse
import sys
from dataclasses import replace
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = PROJECT_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.eda.analysis import load_phase3_frames
from app.forecasting.lstm import (
    LSTMConfig,
    run_lstm_experiment,
    verify_lstm_outputs,
)


def _preflight() -> dict[str, object]:
    import torch

    pollutant, _historical, provenance = load_phase3_frames()
    if len(pollutant) != 280_704:
        raise RuntimeError(
            f"Expected 280,704 Phase 3 pollutant observations; found {len(pollutant):,}."
        )
    if provenance.get("source_files_verified") != 8:
        raise RuntimeError("Phase 3 provenance did not verify all eight original CSV files.")
    return {
        "pytorch": torch.__version__,
        "cuda_available": torch.cuda.is_available(),
        "cuda_device": torch.cuda.get_device_name(0) if torch.cuda.is_available() else "CPU",
        "source_files_verified": provenance["source_files_verified"],
        "pollutant_observations": len(pollutant),
        "stations": sorted(pollutant["station_name"].astype(str).unique().tolist()),
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Train and evaluate AtmosIQ's optional PyTorch LSTM PM2.5 experiment."
    )
    parser.add_argument("--preflight", action="store_true")
    parser.add_argument("--verify-outputs", action="store_true")
    parser.add_argument("--device", choices=("auto", "cpu", "cuda"), default="auto")
    parser.add_argument("--epochs", type=int, default=12)
    parser.add_argument("--max-train-windows", type=int, default=8000)
    args = parser.parse_args()

    if args.verify_outputs:
        try:
            result = verify_lstm_outputs()
        except Exception as exc:
            print(f"LSTM output verification failed: {type(exc).__name__}: {exc}")
            return 2
        print("AtmosIQ PyTorch LSTM output verification: OK")
        print(f"Run ID: {result['run_id']}")
        print(f"Verified artifacts: {result['verified_outputs']}")
        print(f"Station models: {result['models']}")
        print(f"Station/horizon evaluations: {result['station_horizon_evaluations']}")
        return 0

    if args.preflight:
        try:
            result = _preflight()
        except Exception as exc:
            print(f"LSTM preflight failed: {type(exc).__name__}: {exc}")
            print("No LSTM models or reports were created.")
            return 2
        print("AtmosIQ PyTorch LSTM preflight: OK")
        for key, value in result.items():
            print(f"{key}: {value}")
        return 0

    if args.epochs < 1 or args.max_train_windows < 500:
        parser.error("--epochs must be positive and --max-train-windows must be at least 500.")

    try:
        pollutant, _historical, provenance = load_phase3_frames()
        config = replace(
            LSTMConfig(),
            device=args.device,
            epochs=args.epochs,
            max_train_windows=args.max_train_windows,
        )
        summary = run_lstm_experiment(pollutant, provenance, config=config)
        verification = verify_lstm_outputs()
    except Exception as exc:
        print(f"ATMOSIQ PYTORCH LSTM DID NOT COMPLETE: {type(exc).__name__}: {exc}")
        print("Existing Phase 5 HistGradientBoosting artifacts were not modified.")
        return 2

    print("\n==============================================")
    print("ATMOSIQ — PYTORCH LSTM EXPERIMENT COMPLETED")
    print("==============================================")
    print(f"Station models trained : {summary['model_count']}")
    print(f"Station/horizon results: {summary['station_horizon_evaluations']}")
    print(f"Positive skill vs persistence: {summary['positive_skill_vs_persistence']}/{summary['station_horizon_comparisons']}")
    print(f"Verified output artifacts: {verification['verified_outputs']}")
    print("\nReport: data\\reports\\phase5\\lstm_runs\\LSTM_FORECAST_REPORT.md")
    print("Metrics: data\\reports\\phase5\\lstm_runs\\lstm_metrics_by_station_horizon.csv")
    print("Predictions: data\\reports\\phase5\\lstm_runs\\runs\\<run_id>\\lstm_test_predictions.csv")
    print("The LSTM is a research candidate; no model is promoted to production.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
