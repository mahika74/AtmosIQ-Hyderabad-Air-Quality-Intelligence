from __future__ import annotations

import hashlib
import json
import math
import random
import re
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import torch
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from torch import nn
from torch.utils.data import DataLoader, Dataset

from .config import EXPECTED_STATIONS, HORIZONS, REPORT_DIR, TARGET_COLUMN, TARGET_UNIT
from .features import build_supervised_data, chronological_split


INPUT_COLUMNS: tuple[str, ...] = (
    "pm25_ug_m3",
    "pm10_ug_m3",
    "no2_ug_m3",
    "air_temperature_c",
    "relative_humidity_pct",
    "wind_speed_m_s",
)
MODEL_NAME = "pytorch_lstm_multi_horizon"


@dataclass(frozen=True)
class LSTMConfig:
    sequence_length: int = 96
    hidden_size: int = 24
    dropout: float = 0.10
    epochs: int = 8
    batch_size: int = 256
    learning_rate: float = 0.001
    weight_decay: float = 0.00001
    patience: int = 3
    max_train_windows: int = 5000
    max_validation_windows: int = 1500
    seed: int = 42
    device: str = "auto"
    torch_threads: int = 2


class ForecastLSTM(nn.Module):
    """Single-station LSTM with one output head for each forecast horizon."""

    def __init__(
        self,
        input_size: int,
        hidden_size: int,
        horizon_count: int,
        dropout: float = 0.10,
    ) -> None:
        super().__init__()
        self.lstm = nn.LSTM(
            input_size=input_size,
            hidden_size=hidden_size,
            num_layers=1,
            batch_first=True,
        )
        self.dropout = nn.Dropout(dropout)
        self.head = nn.Linear(hidden_size, horizon_count)

    def forward(self, sequences: torch.Tensor) -> torch.Tensor:
        _outputs, (hidden, _cell) = self.lstm(sequences)
        return self.head(self.dropout(hidden[-1]))


class WindowDataset(Dataset):
    """Lazily construct fixed-length windows to avoid allocating a huge 3-D tensor."""

    def __init__(
        self,
        feature_matrix: np.ndarray,
        origin_indices: np.ndarray,
        targets_scaled: np.ndarray,
        target_mask: np.ndarray,
        sequence_length: int,
    ) -> None:
        self.feature_matrix = feature_matrix
        self.origin_indices = np.asarray(origin_indices, dtype=np.int64)
        self.targets_scaled = np.asarray(targets_scaled, dtype=np.float32)
        self.target_mask = np.asarray(target_mask, dtype=np.float32)
        self.sequence_length = int(sequence_length)

    def __len__(self) -> int:
        return len(self.origin_indices)

    def __getitem__(self, item: int) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
        origin = int(self.origin_indices[item])
        start = origin - self.sequence_length + 1
        window = np.asarray(self.feature_matrix[start : origin + 1], dtype=np.float32)
        return (
            torch.from_numpy(window.copy()),
            torch.from_numpy(self.targets_scaled[item].copy()),
            torch.from_numpy(self.target_mask[item].copy()),
        )


def _utc_nanoseconds(values: Any) -> np.ndarray:
    """Normalize timezone-aware datetime values to integer nanoseconds (Pandas 3 may retain us)."""
    return pd.DatetimeIndex(pd.to_datetime(values, utc=True)).as_unit("ns").asi8


def _resolve_device(requested: str) -> torch.device:
    if requested == "auto":
        return torch.device("cuda" if torch.cuda.is_available() else "cpu")
    if requested == "cuda" and not torch.cuda.is_available():
        raise RuntimeError("CUDA was requested but PyTorch cannot access a CUDA device.")
    return torch.device(requested)


def _set_seed(seed: int, threads: int) -> None:
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)
    torch.set_num_threads(max(1, int(threads)))


def _evenly_spaced_indices(indices: np.ndarray, maximum: int) -> np.ndarray:
    indices = np.asarray(indices, dtype=np.int64)
    if len(indices) <= maximum:
        return indices
    positions = np.linspace(0, len(indices) - 1, num=maximum, dtype=np.int64)
    return indices[positions]


def _prepare_input_features(
    frame: pd.DataFrame,
    train_end_ns: int,
) -> tuple[np.ndarray, dict[str, Any], list[str]]:
    """Fit imputation and scaling on training-period observations only."""
    timestamps = pd.to_datetime(frame["timestamp_utc"], utc=True, errors="coerce")
    if timestamps.isna().any():
        raise ValueError("LSTM input contains invalid UTC timestamps.")

    raw = pd.DataFrame(index=frame.index)
    for column in INPUT_COLUMNS:
        if column in frame:
            values = pd.to_numeric(frame[column], errors="coerce").astype("float64")
        else:
            values = pd.Series(np.nan, index=frame.index, dtype="float64")
        raw[column] = values.replace([np.inf, -np.inf], np.nan)

    training_rows = _utc_nanoseconds(timestamps) <= train_end_ns
    if int(training_rows.sum()) < 100:
        raise ValueError("Fewer than 100 source rows are available to fit LSTM preprocessing.")

    training_raw = raw.loc[training_rows]
    medians = training_raw.median().fillna(0.0)
    imputed = raw.fillna(medians)
    training_imputed = imputed.loc[training_rows]
    means = training_imputed.mean()
    scales = training_imputed.std(ddof=0).replace(0.0, 1.0).fillna(1.0)
    scaled = ((imputed - means) / scales).clip(-10.0, 10.0)

    # Missingness flags preserve the distinction between a measured zero and an imputed value.
    missing_flags = raw.isna().astype("float64")
    local = timestamps.dt.tz_convert("Asia/Kolkata")
    minute_of_day = local.dt.hour.to_numpy(dtype="float64") * 60.0 + local.dt.minute.to_numpy(dtype="float64")
    hour_angle = 2.0 * np.pi * minute_of_day / 1440.0
    weekday_angle = 2.0 * np.pi * local.dt.day_of_week.to_numpy(dtype="float64") / 7.0
    time_frame = pd.DataFrame(
        {
            "hour_sin": np.sin(hour_angle),
            "hour_cos": np.cos(hour_angle),
            "weekday_sin": np.sin(weekday_angle),
            "weekday_cos": np.cos(weekday_angle),
        },
        index=frame.index,
    )

    feature_frame = pd.concat(
        [
            scaled.add_prefix("scaled_"),
            missing_flags.add_prefix("missing_"),
            time_frame,
        ],
        axis=1,
    )
    feature_names = list(feature_frame.columns)
    matrix = np.ascontiguousarray(feature_frame.to_numpy(dtype=np.float32))
    metadata = {
        "input_columns": list(INPUT_COLUMNS),
        "feature_names": feature_names,
        "training_input_rows": int(training_rows.sum()),
        "training_cutoff_utc": pd.Timestamp(train_end_ns, tz="UTC").isoformat(),
        "imputation_medians": {key: float(value) for key, value in medians.items()},
        "scaler_means": {key: float(value) for key, value in means.items()},
        "scaler_scales": {key: float(value) for key, value in scales.items()},
        "imputation_and_scaling_fit_on_training_period_only": True,
    }
    return matrix, metadata, feature_names


def _masked_mse(
    predictions: torch.Tensor,
    targets: torch.Tensor,
    mask: torch.Tensor,
) -> torch.Tensor:
    squared = torch.square(predictions - targets) * mask
    return squared.sum() / mask.sum().clamp_min(1.0)


def _evaluate_loss(
    model: ForecastLSTM,
    loader: DataLoader,
    device: torch.device,
) -> float:
    model.eval()
    total_squared = 0.0
    total_count = 0.0
    with torch.no_grad():
        for sequences, targets, mask in loader:
            sequences = sequences.to(device)
            targets = targets.to(device)
            mask = mask.to(device)
            predictions = model(sequences)
            total_squared += float((torch.square(predictions - targets) * mask).sum().item())
            total_count += float(mask.sum().item())
    if total_count == 0:
        raise ValueError("Validation split contains no observed targets.")
    return total_squared / total_count


def _predict(
    model: ForecastLSTM,
    dataset: WindowDataset,
    batch_size: int,
    device: torch.device,
) -> np.ndarray:
    loader = DataLoader(dataset, batch_size=batch_size, shuffle=False, num_workers=0)
    model.eval()
    predictions: list[np.ndarray] = []
    with torch.no_grad():
        for sequences, _targets, _mask in loader:
            outputs = model(sequences.to(device)).detach().cpu().numpy()
            predictions.append(outputs)
    if not predictions:
        return np.empty((0, len(HORIZONS)), dtype=np.float32)
    return np.concatenate(predictions, axis=0)


def _metric_row(
    station: str,
    horizon: str,
    actual: np.ndarray,
    predicted: np.ndarray,
    baselines: dict[str, np.ndarray],
    train_count: int,
    validation_count: int,
) -> dict[str, Any]:
    valid = np.isfinite(actual) & np.isfinite(predicted)
    y = actual[valid]
    yhat = predicted[valid]
    if len(y) == 0:
        raise ValueError(f"{station}/{horizon}: no finite LSTM test predictions.")
    mae = float(mean_absolute_error(y, yhat))
    rmse = float(np.sqrt(mean_squared_error(y, yhat)))
    r2 = float(r2_score(y, yhat)) if len(y) > 1 and np.std(y) > 0 else None
    result: dict[str, Any] = {
        "station": station,
        "horizon": horizon,
        "model": MODEL_NAME,
        "test_n": int(len(y)),
        "mae": mae,
        "rmse": rmse,
        "r2": r2,
        "train_target_n": int(train_count),
        "validation_target_n": int(validation_count),
    }
    for baseline_name, baseline_values in baselines.items():
        paired = valid & np.isfinite(baseline_values)
        if not paired.any():
            result[f"skill_vs_{baseline_name}_pct"] = None
            result[f"paired_n_vs_{baseline_name}"] = 0
            continue
        baseline_mae = float(mean_absolute_error(actual[paired], baseline_values[paired]))
        model_mae = float(mean_absolute_error(actual[paired], predicted[paired]))
        skill = None if baseline_mae == 0 else (baseline_mae - model_mae) / baseline_mae * 100.0
        result[f"skill_vs_{baseline_name}_pct"] = skill
        result[f"paired_n_vs_{baseline_name}"] = int(paired.sum())
    return result


def train_station_lstm(
    pollutant: pd.DataFrame,
    station: str,
    config: LSTMConfig | None = None,
) -> dict[str, Any]:
    """Train one station-specific multi-horizon LSTM and evaluate each horizon chronologically.

    The model is fitted once per station and predicts the five PM2.5 horizons jointly.
    It uses the previous 24 hours of observations at 15-minute resolution. Split masks
    are created separately for each target horizon using the same target-time boundaries
    as the existing Phase 5 forecasting pipeline.
    """
    config = config or LSTMConfig()
    if config.sequence_length < 4:
        raise ValueError("sequence_length must be at least 4.")
    if config.epochs < 1 or config.batch_size < 1:
        raise ValueError("epochs and batch_size must be positive.")

    frame = pollutant.loc[pollutant["station_name"].astype(str).eq(station)].copy()
    if frame.empty:
        raise ValueError(f"No pollutant observations found for station {station!r}.")
    frame["timestamp_utc"] = pd.to_datetime(frame["timestamp_utc"], utc=True, errors="coerce")
    frame = frame.sort_values("timestamp_utc", kind="stable").reset_index(drop=True)
    if frame["timestamp_utc"].isna().any() or frame["timestamp_utc"].duplicated().any():
        raise ValueError(f"{station}: timestamps must be valid and unique.")
    deltas = frame["timestamp_utc"].diff().dropna()
    if not deltas.eq(pd.Timedelta(minutes=15)).all():
        raise ValueError(f"{station}: LSTM requires the continuous 15-minute Phase 3 time grid.")

    first_horizon = next(iter(HORIZONS.items()))
    supervised = build_supervised_data(pollutant, station, first_horizon[0], first_horizon[1])
    _train_split, _validation_split, _test_split, split_bounds = chronological_split(
        supervised.samples,
        frame["timestamp_utc"],
    )
    train_end = pd.Timestamp(split_bounds["train_target_end_utc"])
    validation_end = pd.Timestamp(split_bounds["validation_target_end_utc"])
    train_end_ns = int(train_end.value)
    validation_end_ns = int(validation_end.value)

    timestamps_ns = _utc_nanoseconds(frame["timestamp_utc"])
    pm25 = pd.to_numeric(frame[TARGET_COLUMN], errors="coerce").astype("float64").to_numpy(copy=True)
    pm25[~np.isfinite(pm25) | (pm25 < 0)] = np.nan

    horizon_items = list(HORIZONS.items())
    max_horizon_steps = max(steps for _label, steps in horizon_items)
    if len(frame) <= config.sequence_length + max_horizon_steps:
        raise ValueError(f"{station}: not enough observations for the configured LSTM sequence and horizons.")

    origin_indices = np.arange(
        config.sequence_length - 1,
        len(frame) - max_horizon_steps,
        dtype=np.int64,
    )
    target_values = np.column_stack(
        [np.roll(pm25, -steps)[origin_indices] for _label, steps in horizon_items]
    )
    target_times_ns = np.column_stack(
        [np.roll(timestamps_ns, -steps)[origin_indices] for _label, steps in horizon_items]
    )

    finite_targets = np.isfinite(target_values) & (target_values >= 0)
    train_mask = finite_targets & (target_times_ns <= train_end_ns)
    validation_mask = (
        finite_targets
        & (target_times_ns > train_end_ns)
        & (target_times_ns <= validation_end_ns)
    )
    test_mask = finite_targets & (target_times_ns > validation_end_ns)

    train_counts = train_mask.sum(axis=0)
    validation_counts = validation_mask.sum(axis=0)
    test_counts = test_mask.sum(axis=0)
    training_origin_positions = np.flatnonzero(train_mask.any(axis=1))
    if len(training_origin_positions) == 0:
        raise ValueError(f"{station}: no training origins are available for preprocessing.")
    latest_training_origin_ns = int(timestamps_ns[origin_indices[training_origin_positions].max()])
    feature_matrix, preprocessing, feature_names = _prepare_input_features(
        frame,
        latest_training_origin_ns,
    )
    if np.any(train_counts < 500) or np.any(validation_counts < 100) or np.any(test_counts < 100):
        raise ValueError(
            f"{station}: insufficient target observations by horizon; "
            f"train={train_counts.tolist()}, validation={validation_counts.tolist()}, test={test_counts.tolist()}."
        )

    target_means = np.empty(len(horizon_items), dtype=np.float32)
    target_scales = np.empty(len(horizon_items), dtype=np.float32)
    targets_scaled = np.zeros_like(target_values, dtype=np.float32)
    for column in range(len(horizon_items)):
        train_values = target_values[train_mask[:, column], column]
        target_means[column] = float(train_values.mean())
        scale = float(train_values.std())
        target_scales[column] = scale if math.isfinite(scale) and scale > 1e-6 else 1.0
        targets_scaled[:, column] = np.nan_to_num(
            (target_values[:, column] - target_means[column]) / target_scales[column],
            nan=0.0,
            posinf=0.0,
            neginf=0.0,
        )

    train_positions = np.flatnonzero(train_mask.any(axis=1))
    validation_positions = np.flatnonzero(validation_mask.any(axis=1))
    test_positions = np.flatnonzero(test_mask.any(axis=1))
    train_positions = _evenly_spaced_indices(train_positions, config.max_train_windows)
    validation_positions = _evenly_spaced_indices(validation_positions, config.max_validation_windows)

    train_dataset = WindowDataset(
        feature_matrix, origin_indices[train_positions], targets_scaled[train_positions],
        train_mask[train_positions], config.sequence_length,
    )
    validation_dataset = WindowDataset(
        feature_matrix, origin_indices[validation_positions], targets_scaled[validation_positions],
        validation_mask[validation_positions], config.sequence_length,
    )
    test_dataset = WindowDataset(
        feature_matrix, origin_indices[test_positions], targets_scaled[test_positions],
        test_mask[test_positions], config.sequence_length,
    )

    _set_seed(config.seed, config.torch_threads)
    device = _resolve_device(config.device)
    model = ForecastLSTM(
        input_size=feature_matrix.shape[1],
        hidden_size=config.hidden_size,
        horizon_count=len(horizon_items),
        dropout=config.dropout,
    ).to(device)
    optimizer = torch.optim.AdamW(
        model.parameters(),
        lr=config.learning_rate,
        weight_decay=config.weight_decay,
    )

    loader_generator = torch.Generator()
    loader_generator.manual_seed(config.seed)
    train_loader = DataLoader(
        train_dataset,
        batch_size=config.batch_size,
        shuffle=True,
        num_workers=0,
        generator=loader_generator,
        pin_memory=device.type == "cuda",
    )
    validation_loader = DataLoader(
        validation_dataset,
        batch_size=config.batch_size,
        shuffle=False,
        num_workers=0,
        pin_memory=device.type == "cuda",
    )

    best_state: dict[str, torch.Tensor] | None = None
    best_validation_loss = math.inf
    best_epoch = 0
    stale_epochs = 0
    history: list[dict[str, float]] = []

    for epoch in range(1, config.epochs + 1):
        model.train()
        total_loss = 0.0
        total_targets = 0.0
        for sequences, targets, mask in train_loader:
            sequences = sequences.to(device, non_blocking=True)
            targets = targets.to(device, non_blocking=True)
            mask = mask.to(device, non_blocking=True)
            optimizer.zero_grad(set_to_none=True)
            predictions = model(sequences)
            loss = _masked_mse(predictions, targets, mask)
            loss.backward()
            nn.utils.clip_grad_norm_(model.parameters(), max_norm=1.0)
            optimizer.step()
            target_count = float(mask.sum().item())
            total_loss += float(loss.item()) * target_count
            total_targets += target_count

        train_loss = total_loss / max(total_targets, 1.0)
        validation_loss = _evaluate_loss(model, validation_loader, device)
        history.append({
            "epoch": float(epoch),
            "train_masked_mse": float(train_loss),
            "validation_masked_mse": float(validation_loss),
        })
        if validation_loss < best_validation_loss - 1e-6:
            best_validation_loss = validation_loss
            best_epoch = epoch
            best_state = {
                key: value.detach().cpu().clone()
                for key, value in model.state_dict().items()
            }
            stale_epochs = 0
        else:
            stale_epochs += 1
            if stale_epochs >= config.patience:
                break

    if best_state is None:
        raise RuntimeError(f"{station}: LSTM training did not produce a valid checkpoint.")
    model.load_state_dict(best_state)
    model.to(device)

    test_scaled_predictions = _predict(model, test_dataset, config.batch_size, device)
    test_predictions = test_scaled_predictions * target_scales + target_means
    test_predictions = np.maximum(0.0, test_predictions)

    test_origin_indices = origin_indices[test_positions]
    test_origins = pd.to_datetime(frame["timestamp_utc"].iloc[test_origin_indices], utc=True).reset_index(drop=True)
    prediction_rows: list[dict[str, Any]] = []
    metric_rows: list[dict[str, Any]] = []
    rolling_1h = pd.Series(pm25).rolling(window=4, min_periods=1).mean().to_numpy(dtype=np.float64)

    for column, (horizon_label, horizon_steps) in enumerate(horizon_items):
        mask = test_mask[test_positions, column]
        selected_origins = test_origins.loc[mask].reset_index(drop=True)
        selected_origin_indices = test_origin_indices[mask]
        actual = target_values[test_positions, column][mask]
        predicted = test_predictions[:, column][mask]
        target_time_values = timestamps_ns[selected_origin_indices + horizon_steps]
        persistence = pm25[selected_origin_indices]
        rolling_baseline = rolling_1h[selected_origin_indices]
        seasonal_lag = max(0, 96 - horizon_steps)
        seasonal_indices = selected_origin_indices - seasonal_lag
        seasonal = np.full(len(selected_origin_indices), np.nan, dtype=np.float64)
        valid_seasonal = seasonal_indices >= 0
        seasonal[valid_seasonal] = pm25[seasonal_indices[valid_seasonal]]

        baselines = {
            "persistence": persistence,
            "rolling_1h": rolling_baseline,
            "seasonal_naive_24h": seasonal,
        }
        metric_rows.append(
            _metric_row(
                station,
                horizon_label,
                actual,
                predicted,
                baselines,
                int(train_counts[column]),
                int(validation_counts[column]),
            )
        )
        for row_index in range(len(actual)):
            prediction_rows.append({
                "station": station,
                "horizon": horizon_label,
                "origin_timestamp_utc": selected_origins.iloc[row_index].isoformat(),
                "target_timestamp_utc": pd.Timestamp(target_time_values[row_index], tz="UTC").isoformat(),
                "actual_pm25_ug_m3": float(actual[row_index]),
                "lstm_prediction_pm25_ug_m3": float(predicted[row_index]),
                "persistence_prediction_pm25_ug_m3": _finite_or_none(persistence[row_index]),
                "rolling_1h_prediction_pm25_ug_m3": _finite_or_none(rolling_baseline[row_index]),
                "seasonal_naive_24h_prediction_pm25_ug_m3": _finite_or_none(seasonal[row_index]),
            })

    checkpoint = {
        "state_dict": best_state,
        "architecture": {
            "input_size": int(feature_matrix.shape[1]),
            "hidden_size": int(config.hidden_size),
            "horizon_count": int(len(horizon_items)),
            "dropout": float(config.dropout),
        },
    }
    metadata = {
        "station": station,
        "target": TARGET_COLUMN,
        "target_unit": TARGET_UNIT,
        "model": MODEL_NAME,
        "horizons": [{"label": label, "steps": steps, "minutes": steps * 15} for label, steps in horizon_items],
        "sequence_length": int(config.sequence_length),
        "source_interval_minutes": 15,
        "feature_preprocessing": preprocessing,
        "target_means_fit_on_training_targets": target_means.tolist(),
        "target_scales_fit_on_training_targets": target_scales.tolist(),
        "split_bounds": split_bounds,
        "target_counts": {
            "train": train_counts.astype(int).tolist(),
            "validation": validation_counts.astype(int).tolist(),
            "test": test_counts.astype(int).tolist(),
        },
        "sample_counts": {
            "train_windows_used": int(len(train_dataset)),
            "validation_windows_used": int(len(validation_dataset)),
            "test_windows_evaluated": int(len(test_dataset)),
        },
        "training": {
            **asdict(config),
            "device_used": str(device),
            "best_epoch": int(best_epoch),
            "best_validation_masked_mse": float(best_validation_loss),
            "epochs_completed": int(len(history)),
            "training_sample_subsampling": "deterministic evenly spaced windows when above configured maximum",
        },
        "software": {"pytorch": torch.__version__, "numpy": np.__version__, "pandas": pd.__version__},
    }
    return {
        "station": station,
        "checkpoint": checkpoint,
        "metadata": metadata,
        "history": history,
        "metrics": pd.DataFrame(metric_rows),
        "predictions": pd.DataFrame(prediction_rows),
    }


def _finite_or_none(value: Any) -> float | None:
    if value is None or pd.isna(value):
        return None
    number = float(value)
    return number if math.isfinite(number) else None


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(json.dumps(payload, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    temporary.replace(path)


def _write_csv(frame: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    frame.to_csv(temporary, index=False, encoding="utf-8")
    temporary.replace(path)


def _load_phase5_reference_predictions() -> tuple[pd.DataFrame, str]:
    """Load the verified Phase 5 HGB test predictions for a paired comparison."""
    summary_path = REPORT_DIR / "phase5_summary.json"
    if not summary_path.is_file():
        raise FileNotFoundError(
            "Existing Phase 5 summary is missing. Run and verify RUN_PHASE5.bat before the LSTM experiment."
        )
    phase5_summary = json.loads(summary_path.read_text(encoding="utf-8"))
    run_id = str(phase5_summary.get("run_id", ""))
    if not run_id:
        raise ValueError("Existing Phase 5 summary does not contain a run_id.")
    reference_path = REPORT_DIR / "runs" / run_id / "forecast_test_predictions.csv"
    if not reference_path.is_file():
        raise FileNotFoundError(
            f"Existing Phase 5 test predictions were not found: {reference_path}"
        )
    required = [
        "station",
        "horizon",
        "origin_timestamp_utc",
        "target_timestamp_utc",
        "actual_pm25_ug_m3",
        "hgb_prediction",
    ]
    reference = pd.read_csv(reference_path, usecols=required)
    if reference.duplicated(["station", "horizon", "origin_timestamp_utc"]).any():
        raise ValueError("Phase 5 reference predictions contain duplicate station/horizon/origin keys.")
    return reference, run_id


def _paired_hgb_comparison(
    lstm_predictions: pd.DataFrame,
    reference: pd.DataFrame,
    phase5_run_id: str,
) -> tuple[pd.DataFrame, pd.DataFrame, str]:
    """Pair LSTM and HGB predictions on identical station/horizon/origin test rows."""
    reference = reference.rename(
        columns={
            "target_timestamp_utc": "hgb_target_timestamp_utc",
            "actual_pm25_ug_m3": "hgb_actual_pm25_ug_m3",
            "hgb_prediction": "hist_gradient_boosting_prediction_pm25_ug_m3",
        }
    ).copy()
    lstm = lstm_predictions.copy()
    lstm["_origin_ns"] = pd.to_datetime(lstm["origin_timestamp_utc"], utc=True).astype("int64")
    reference["_origin_ns"] = pd.to_datetime(reference["origin_timestamp_utc"], utc=True).astype("int64")
    keys = ["station", "horizon", "_origin_ns"]
    if reference.duplicated(keys).any():
        raise ValueError("Phase 5 reference predictions contain duplicate station/horizon/origin keys.")

    paired = lstm.merge(
        reference,
        on=keys,
        how="left",
        validate="one_to_one",
        indicator=True,
    )
    unmatched = int(paired["_merge"].ne("both").sum())
    if unmatched:
        raise ValueError(
            f"Could not pair {unmatched} LSTM test predictions with the existing Phase 5 HGB test output."
        )

    actual_lstm = pd.to_numeric(paired["actual_pm25_ug_m3"], errors="coerce").to_numpy(dtype="float64")
    actual_hgb = pd.to_numeric(paired["hgb_actual_pm25_ug_m3"], errors="coerce").to_numpy(dtype="float64")
    if not np.allclose(actual_lstm, actual_hgb, rtol=0.0, atol=1e-8, equal_nan=True):
        raise ValueError("LSTM and Phase 5 HGB predictions do not reference identical PM2.5 test targets.")
    lstm_target_times = pd.to_datetime(paired["target_timestamp_utc"], utc=True)
    hgb_target_times = pd.to_datetime(paired["hgb_target_timestamp_utc"], utc=True)
    if not np.array_equal(lstm_target_times.astype("int64"), hgb_target_times.astype("int64")):
        raise ValueError("LSTM and Phase 5 HGB target timestamps are not identical.")

    comparison_rows: list[dict[str, Any]] = []
    for (station, horizon), group in paired.groupby(["station", "horizon"], sort=True):
        actual = pd.to_numeric(group["actual_pm25_ug_m3"], errors="coerce").to_numpy(dtype="float64")
        lstm_values = pd.to_numeric(group["lstm_prediction_pm25_ug_m3"], errors="coerce").to_numpy(dtype="float64")
        hgb_values = pd.to_numeric(
            group["hist_gradient_boosting_prediction_pm25_ug_m3"], errors="coerce"
        ).to_numpy(dtype="float64")
        valid = np.isfinite(actual) & np.isfinite(lstm_values) & np.isfinite(hgb_values)
        if not valid.any():
            raise ValueError(f"{station}/{horizon}: no common finite rows for LSTM vs HGB comparison.")
        lstm_mae = float(mean_absolute_error(actual[valid], lstm_values[valid]))
        hgb_mae = float(mean_absolute_error(actual[valid], hgb_values[valid]))
        skill_pct = None if hgb_mae == 0 else (hgb_mae - lstm_mae) / hgb_mae * 100.0
        comparison_rows.append({
            "station": station,
            "horizon": horizon,
            "paired_test_n_vs_hist_gradient_boosting": int(valid.sum()),
            "paired_lstm_mae": lstm_mae,
            "hist_gradient_boosting_mae_paired": hgb_mae,
            "skill_vs_hist_gradient_boosting_pct": skill_pct,
            "beats_hist_gradient_boosting": bool(skill_pct is not None and skill_pct > 0),
        })

    paired = paired.drop(
        columns=["_merge", "_origin_ns", "hgb_actual_pm25_ug_m3", "hgb_target_timestamp_utc"]
    )
    return paired, pd.DataFrame(comparison_rows), phase5_run_id


def _compare_against_phase5_hgb(
    lstm_predictions: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame, str]:
    reference, phase5_run_id = _load_phase5_reference_predictions()
    return _paired_hgb_comparison(lstm_predictions, reference, phase5_run_id)


def _write_report(summary: dict[str, Any], metrics: pd.DataFrame) -> str:
    rows = [
        "# AtmosIQ — PyTorch LSTM PM2.5 Forecasting Experiment",
        "",
        f"Run ID: {summary['run_id']}",
        f"Generated (UTC): {summary['generated_utc']}",
        "",
        "## Experiment design",
        "",
        f"- Model: station-specific, multi-output PyTorch LSTM ({summary['model_count']} models for {len(summary['stations'])} stations).",
        f"- Target: {TARGET_COLUMN} ({TARGET_UNIT}); horizons: {', '.join(summary['horizons'])}.",
        f"- Input window: previous {summary['sequence_length']} 15-minute slots ({summary['sequence_length'] * 15 / 60:.0f} hours).",
        "- Input features: PM2.5, PM10, NO2, temperature, relative humidity, wind speed, missingness masks, and known calendar encodings.",
        "- Preprocessing statistics are fitted only on observations at or before the chronological training cutoff.",
        "- Training, validation and test target masks use the same chronological target-time boundaries as the existing Phase 5 pipeline.",
        "- One LSTM is trained per station with a shared output head for all five horizons; no future input measurements are used.",
        f"- Device: {summary['device_policy']}; best checkpoint selected using validation masked MSE and early stopping.",
        "",
        "## Test results",
        "",
        "| Station | Horizon | Test N | LSTM MAE | HGB MAE (paired) | Skill vs HGB | LSTM RMSE | R² | Skill vs persistence |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for row in metrics.to_dict(orient="records"):
        def fmt(value: Any, suffix: str = "") -> str:
            number = _finite_or_none(value)
            return "n/a" if number is None else f"{number:.3f}{suffix}"
        rows.append(
            f"| {row['station']} | {row['horizon']} | {row['test_n']} | {fmt(row['mae'])} | "
            f"{fmt(row.get('hist_gradient_boosting_mae_paired'))} | {fmt(row.get('skill_vs_hist_gradient_boosting_pct'), '%')} | "
            f"{fmt(row['rmse'])} | {fmt(row['r2'])} | {fmt(row.get('skill_vs_persistence_pct'), '%')} |"
        )
    positive = int((pd.to_numeric(metrics["skill_vs_persistence_pct"], errors="coerce") > 0).sum())
    positive_hgb = int(metrics["beats_hist_gradient_boosting"].sum())
    rows.extend([
        "",
        f"Positive skill vs persistence: {positive}/{len(metrics)} station/horizon comparisons.",
        f"Positive paired skill vs the existing HistGradientBoosting model: {positive_hgb}/{len(metrics)} comparisons.",
        "",
        "## Interpretation and limitations",
        "",
        "- These are retrospective chronological holdout results, not live forecasts or public-health alerts.",
        "- The LSTM is an additional research candidate. It does not replace the existing HistGradientBoosting model.",
        "- Compare models using the reported test MAE/RMSE and paired baseline skill; a neural network is not assumed to be better.",
        "- Validation drives early stopping. The test period is used only for final evaluation.",
        "- Training windows are deterministically subsampled when the configured limit is exceeded; test windows are evaluated without subsampling.",
        "- The five horizon outputs share a station-specific LSTM encoder. Each horizon is scored only where its target is valid and belongs to the chronological test period.",
        "- No model is promoted to production. The existing dashboard remains retrospective and the LSTM is not wired to live inference.",
        "",
        "## Artifacts",
        "",
        "- lstm_metrics_by_station_horizon.csv — LSTM performance and baseline skill.",
        "- lstm_test_predictions.csv — chronological test predictions and paired baselines.",
        "- models/ — state-dict checkpoints and preprocessing metadata for each station.",
        "- lstm_training_history.csv — train/validation masked loss by epoch.",
        "- lstm_summary.json and lstm_manifest.json — run metadata and SHA-256 integrity records.",
        "",
    ])
    return "\n".join(rows)


def run_lstm_experiment(
    pollutant: pd.DataFrame,
    provenance: dict[str, Any] | None = None,
    report_root: Path | None = None,
    config: LSTMConfig | None = None,
) -> dict[str, Any]:
    """Train and publish one versioned multi-horizon LSTM experiment for the four pilot stations."""
    config = config or LSTMConfig()
    report_root = Path(report_root or (REPORT_DIR / "lstm_runs"))
    stations = tuple(sorted(pollutant["station_name"].astype(str).unique()))
    if stations != tuple(sorted(EXPECTED_STATIONS)):
        raise ValueError(f"Expected stations {EXPECTED_STATIONS!r}; found {stations!r}.")
    if len(pollutant) == 0:
        raise ValueError("Pollutant dataset is empty.")

    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    generated = datetime.now(timezone.utc).isoformat()
    report_root.mkdir(parents=True, exist_ok=True)
    runs_dir = report_root / "runs"
    runs_dir.mkdir(parents=True, exist_ok=True)
    staging = report_root / f".staging_{run_id}"
    staging.mkdir(parents=True, exist_ok=False)
    (staging / "models").mkdir()
    all_metrics: list[pd.DataFrame] = []
    all_predictions: list[pd.DataFrame] = []
    all_history: list[dict[str, Any]] = []
    model_metadata: dict[str, Any] = {}
    try:
        for station in EXPECTED_STATIONS:
            result = train_station_lstm(pollutant, station, config)
            station_slug = re.sub(r"[^a-z0-9]+", "_", station.lower()).strip("_")
            model_path = staging / "models" / f"{station_slug}.pt"
            metadata_path = staging / "models" / f"{station_slug}.json"
            torch.save(result["checkpoint"], model_path)
            _write_json(metadata_path, result["metadata"])
            all_metrics.append(result["metrics"])
            all_predictions.append(result["predictions"])
            for item in result["history"]:
                all_history.append({"station": station, **item})
            model_metadata[station] = {
                "checkpoint": model_path.relative_to(staging).as_posix(),
                "metadata": metadata_path.relative_to(staging).as_posix(),
                "best_epoch": result["metadata"]["training"]["best_epoch"],
                "test_metrics": result["metrics"].to_dict(orient="records"),
            }

        metrics = pd.concat(all_metrics, ignore_index=True)
        predictions = pd.concat(all_predictions, ignore_index=True)
        predictions, hgb_comparison, phase5_reference_run_id = _compare_against_phase5_hgb(predictions)
        metrics = metrics.merge(hgb_comparison, on=["station", "horizon"], how="left", validate="one_to_one")
        history = pd.DataFrame(all_history)
        _write_csv(metrics, staging / "lstm_metrics_by_station_horizon.csv")
        _write_csv(predictions, staging / "lstm_test_predictions.csv")
        _write_csv(history, staging / "lstm_training_history.csv")

        summary = {
            "phase": "phase5_pytorch_lstm_pm25_forecasting",
            "status": "completed",
            "run_id": run_id,
            "generated_utc": generated,
            "model": MODEL_NAME,
            "model_count": len(EXPECTED_STATIONS),
            "station_horizon_evaluations": int(len(metrics)),
            "stations": list(EXPECTED_STATIONS),
            "horizons": list(HORIZONS),
            "target": TARGET_COLUMN,
            "target_unit": TARGET_UNIT,
            "sequence_length": config.sequence_length,
            "device_policy": config.device,
            "models": model_metadata,
            "phase3_provenance": provenance or {},
            "phase5_reference_run_id": phase5_reference_run_id,
            "positive_skill_vs_hist_gradient_boosting": int(metrics["beats_hist_gradient_boosting"].sum()),
            "positive_skill_vs_persistence": int(
                (pd.to_numeric(metrics["skill_vs_persistence_pct"], errors="coerce") > 0).sum()
            ),
            "station_horizon_comparisons": int(len(metrics)),
            "production_models_promoted": 0,
            "limitations": [
                "Retrospective evaluation only; not live inference or a public-health alert.",
                "Additional research candidate; does not replace HistGradientBoosting.",
                "No model is promoted to production.",
            ],
        }
        _write_json(staging / "lstm_summary.json", summary)
        (staging / "LSTM_FORECAST_REPORT.md").write_text(_write_report(summary, metrics), encoding="utf-8")

        output_records = []
        for path in sorted(staging.rglob("*")):
            if path.is_file() and path.name != "lstm_manifest.json":
                output_records.append({
                    "path": path.relative_to(staging).as_posix(),
                    "bytes": path.stat().st_size,
                    "sha256": _sha256(path),
                })
        manifest = {
            "run_id": run_id,
            "status": "verified",
            "output_count": len(output_records),
            "outputs": output_records,
        }
        _write_json(staging / "lstm_manifest.json", manifest)
        for record in output_records:
            path = staging / record["path"]
            if path.stat().st_size != record["bytes"] or _sha256(path) != record["sha256"]:
                raise RuntimeError(f"LSTM artifact integrity check failed: {record['path']}")

        destination = runs_dir / run_id
        staging.replace(destination)
        for name in (
            "LSTM_FORECAST_REPORT.md",
            "lstm_summary.json",
            "lstm_manifest.json",
            "lstm_metrics_by_station_horizon.csv",
        ):
            temporary = report_root / (name + ".tmp")
            temporary.write_bytes((destination / name).read_bytes())
            temporary.replace(report_root / name)
        return summary
    except Exception:
        import shutil
        shutil.rmtree(staging, ignore_errors=True)
        raise


def verify_lstm_outputs(report_root: Path | None = None) -> dict[str, Any]:
    report_root = Path(report_root or (REPORT_DIR / "lstm_runs"))
    manifest_path = report_root / "lstm_manifest.json"
    if not manifest_path.is_file():
        raise FileNotFoundError(f"LSTM manifest not found: {manifest_path}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    summary = json.loads((report_root / "lstm_summary.json").read_text(encoding="utf-8"))
    run_dir = report_root / "runs" / str(manifest["run_id"])
    if not run_dir.is_dir():
        raise FileNotFoundError(f"Versioned LSTM run directory not found: {run_dir}")
    verified = 0
    for record in manifest.get("outputs", []):
        path = run_dir / record["path"]
        if not path.is_file():
            raise FileNotFoundError(f"Missing LSTM artifact: {record['path']}")
        if path.stat().st_size != record["bytes"] or _sha256(path) != record["sha256"]:
            raise RuntimeError(f"LSTM artifact integrity mismatch: {record['path']}")
        verified += 1
    if summary.get("run_id") != manifest.get("run_id"):
        raise RuntimeError("LSTM summary and manifest run IDs do not match.")
    model_files = list((run_dir / "models").glob("*.pt"))
    metrics = pd.read_csv(run_dir / "lstm_metrics_by_station_horizon.csv")
    if len(model_files) != len(EXPECTED_STATIONS):
        raise RuntimeError(f"Expected {len(EXPECTED_STATIONS)} LSTM checkpoints; found {len(model_files)}.")
    if len(metrics) != len(EXPECTED_STATIONS) * len(HORIZONS):
        raise RuntimeError("LSTM metrics do not contain all station/horizon combinations.")
    return {
        "run_id": manifest["run_id"],
        "verified_outputs": verified,
        "models": len(model_files),
        "station_horizon_evaluations": len(metrics),
    }
