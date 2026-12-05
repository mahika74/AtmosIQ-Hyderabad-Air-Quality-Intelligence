from __future__ import annotations

from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from app.eda.config import TARGET_FEATURES, FEATURES


def _clean_label(feature: str) -> str:
    info = FEATURES.get(feature, {})
    label = info.get("description", feature.replace("_", " ").title())
    unit = info.get("unit")
    return f"{label} ({unit})" if unit else label


def _save(fig: plt.Figure, path: Path) -> None:
    fig.savefig(path, dpi=150, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def _safe_values(frame: pd.DataFrame, column: str) -> pd.Series:
    values = pd.to_numeric(frame[column], errors="coerce")
    return values.replace([np.inf, -np.inf], np.nan).dropna()


def plot_distributions(pollutant: pd.DataFrame, output_dir: Path) -> str:
    stations = sorted(pollutant["station_name"].astype(str).unique())
    fig, axes = plt.subplots(len(stations), len(TARGET_FEATURES), figsize=(14, 16), squeeze=False)
    for row, station in enumerate(stations):
        group = pollutant.loc[pollutant["station_name"] == station]
        for col, feature in enumerate(TARGET_FEATURES):
            ax = axes[row, col]
            values = _safe_values(group, feature)
            if values.empty:
                ax.text(0.5, 0.5, "No valid measurements", ha="center", va="center", transform=ax.transAxes)
            else:
                upper = float(values.quantile(0.995))
                lower = float(values.min())
                if upper <= lower:
                    upper = lower + 1
                visible = values.loc[values.le(upper)]
                ax.hist(visible, bins=45, density=True, alpha=0.78)
                clipped = int((values > upper).sum())
                if clipped:
                    ax.text(0.98, 0.94, f"{clipped:,} above p99.5\nnot shown here", ha="right", va="top",
                            transform=ax.transAxes, fontsize=8)
            ax.set_title(f"{station} · {'PM2.5' if feature == 'pm25_ug_m3' else 'PM10'}", pad=8)
            ax.set_xlabel(f"{'PM2.5' if feature == 'pm25_ug_m3' else 'PM10'} concentration (µg/m³)")
            ax.set_ylabel("Density")
            ax.grid(alpha=0.2)
    fig.suptitle("Pollutant distributions by monitoring station", fontsize=15, y=0.995)
    fig.text(0.5, 0.012, "Display limited to each panel's 99.5th percentile for readability; no source values are removed from analysis.",
             ha="center", fontsize=9)
    fig.subplots_adjust(hspace=0.62, wspace=0.25, top=0.95, bottom=0.07, left=0.09, right=0.98)
    path = output_dir / "pollutant_distributions_by_station.png"
    _save(fig, path)
    return path.name

def plot_daily_trends(daily: pd.DataFrame, output_dir: Path) -> str:
    fig, axes = plt.subplots(2, 1, figsize=(15, 9), sharex=True)
    if daily.empty:
        for ax in axes:
            ax.text(0.5, 0.5, "No daily summaries available", ha="center", va="center", transform=ax.transAxes)
    else:
        dates = pd.to_datetime(daily["local_date"], errors="coerce")
        for ax, feature, label in zip(axes, ("pm25_mean_ug_m3", "pm10_mean_ug_m3"), ("PM2.5", "PM10")):
            for station in sorted(daily["station_name"].unique()):
                subset = daily.loc[daily["station_name"] == station].copy()
                subset["plot_date"] = pd.to_datetime(subset["local_date"])
                ax.plot(subset["plot_date"], subset[feature], linewidth=0.65, alpha=0.75, label=station)
            ax.set_ylabel(f"{label} mean (µg/m³)")
            ax.set_title(f"Daily {label} mean · India Standard Time")
            ax.grid(alpha=0.22)
            ax.legend(ncol=4, fontsize=8, loc="upper right")
        axes[-1].xaxis.set_major_locator(mdates.MonthLocator(interval=2))
        axes[-1].xaxis.set_major_formatter(mdates.DateFormatter("%b %Y"))
        fig.autofmt_xdate()
    fig.suptitle("Daily pollutant trends by station", fontsize=15)
    fig.text(0.5, 0.005, "Gaps in lines are retained; no missing-day interpolation or smoothing is applied.", ha="center", fontsize=9)
    path = output_dir / "daily_pollutant_trends_ist.png"
    _save(fig, path)
    return path.name


def plot_diurnal_profiles(hourly: pd.DataFrame, output_dir: Path) -> str:
    fig, axes = plt.subplots(2, 1, figsize=(13, 8), sharex=True)
    for ax, feature, label in zip(axes, ("pm25_mean_ug_m3", "pm10_mean_ug_m3"), ("PM2.5", "PM10")):
        if hourly.empty:
            ax.text(0.5, 0.5, "No hourly profile available", ha="center", va="center", transform=ax.transAxes)
        else:
            for station in sorted(hourly["station_name"].unique()):
                subset = hourly.loc[hourly["station_name"] == station].sort_values("local_hour")
                ax.plot(subset["local_hour"], subset[feature], marker="o", markersize=3, label=station)
        ax.set_ylabel(f"Mean {label} (µg/m³)")
        ax.set_title(f"Average {label} by local hour")
        ax.set_xticks(range(24))
        ax.grid(alpha=0.2)
        ax.legend(ncol=4, fontsize=8)
    axes[-1].set_xlabel("Hour of day (IST)")
    fig.suptitle("Diurnal pollutant profiles", fontsize=15)
    path = output_dir / "diurnal_profiles_ist.png"
    _save(fig, path)
    return path.name


def plot_monthly_coverage(monthly: pd.DataFrame, output_dir: Path) -> str:
    fig, axes = plt.subplots(2, 1, figsize=(15, 7), sharex=True)
    for ax, metric, title in zip(axes, ("pm25_coverage_pct", "pm10_coverage_pct"), ("PM2.5 coverage", "PM10 coverage")):
        if monthly.empty:
            ax.text(0.5, 0.5, "No monthly coverage available", ha="center", va="center", transform=ax.transAxes)
            continue
        pivot = monthly.pivot(index="station_name", columns="local_year_month", values=metric)
        values = pivot.to_numpy(dtype=float)
        masked = np.ma.masked_invalid(values)
        image = ax.imshow(masked, aspect="auto", vmin=0, vmax=100, interpolation="nearest")
        ax.set_yticks(range(len(pivot.index)), labels=pivot.index)
        ax.set_title(title)
        fig.colorbar(image, ax=ax, label="Valid source slots (%)")
        ax.set_xticks(range(len(pivot.columns)), labels=pivot.columns, rotation=55, ha="right", fontsize=8)
    fig.suptitle("Monthly data coverage by station · IST months", fontsize=15)
    path = output_dir / "monthly_measurement_coverage_heatmap.png"
    _save(fig, path)
    return path.name


def plot_weather_relationships(weather_corr: pd.DataFrame, output_dir: Path) -> str:
    fig, axes = plt.subplots(2, 1, figsize=(16, 10))
    features = sorted(weather_corr["weather_feature"].unique()) if not weather_corr.empty else []
    stations = sorted(weather_corr["station"].unique()) if not weather_corr.empty else []
    display_names = {
        "air_temperature_c": "Air temp.",
        "barometric_pressure_mmhg": "Pressure",
        "rainfall_mm": "Rainfall",
        "relative_humidity_pct": "Humidity",
        "solar_radiation_w_m2": "Solar rad.",
        "total_rainfall_mm": "Total rain",
        "vertical_wind_speed_m_s": "Vertical WS",
        "wind_direction_cos": "Wind dir. cos",
        "wind_direction_sin": "Wind dir. sin",
        "wind_speed_m_s": "Wind speed",
    }
    for ax, target, title in zip(axes, TARGET_FEATURES, ("PM2.5 vs weather", "PM10 vs weather")):
        subset = weather_corr.loc[weather_corr["target"] == target] if not weather_corr.empty else pd.DataFrame()
        if subset.empty or not features or not stations:
            ax.text(0.5, 0.5, "Insufficient paired weather observations", ha="center", va="center", transform=ax.transAxes)
            ax.set_title(title)
            continue
        matrix = subset.pivot(index="station", columns="weather_feature", values="spearman_rho").reindex(index=stations, columns=features)
        image = ax.imshow(np.ma.masked_invalid(matrix.to_numpy(dtype=float, na_value=np.nan)),
                          aspect="auto", vmin=-1, vmax=1, interpolation="nearest")
        ax.set_yticks(range(len(matrix.index)), labels=matrix.index)
        ax.set_xticks(range(len(matrix.columns)), labels=[display_names.get(c, c) for c in matrix.columns],
                      rotation=28, ha="right", fontsize=9)
        ax.set_title(f"{title} · Spearman ρ")
        fig.colorbar(image, ax=ax, label="Spearman correlation")
    fig.suptitle("Contemporaneous weather–pollutant associations", fontsize=15, y=0.99)
    fig.text(0.5, 0.012, "Pairwise complete observations; blank cells indicate insufficient/constant data; association does not imply causation. Wind direction uses circular sine/cosine transforms.",
             ha="center", fontsize=8)
    fig.subplots_adjust(hspace=0.62, top=0.93, bottom=0.15, left=0.13, right=0.92)
    path = output_dir / "weather_pollutant_spearman_heatmap.png"
    _save(fig, path)
    return path.name

def plot_missingness(missingness: pd.DataFrame, output_dir: Path) -> str:
    focus = missingness.loc[missingness["feature"].isin(TARGET_FEATURES)].copy()
    fig, ax = plt.subplots(figsize=(11, 6))
    if focus.empty:
        ax.text(0.5, 0.5, "No missingness metrics available", ha="center", va="center", transform=ax.transAxes)
    else:
        stations = sorted(focus["station"].unique())
        x = np.arange(len(stations))
        width = 0.34
        for offset, feature, label in ((-width / 2, "pm25_ug_m3", "PM2.5"), (width / 2, "pm10_ug_m3", "PM10")):
            subset = focus.loc[focus["feature"] == feature].set_index("station").reindex(stations)
            coverage = 100 - subset["missing_pct"].to_numpy(dtype=float)
            ax.bar(x + offset, coverage, width, label=label)
        ax.set_xticks(x, labels=stations)
        ax.set_ylim(0, 100)
        ax.set_ylabel("Valid measurement coverage (%)")
        ax.legend()
        ax.grid(axis="y", alpha=0.2)
    ax.set_title("Overall PM measurement coverage by station")
    path = output_dir / "station_pm_coverage.png"
    _save(fig, path)
    return path.name


def plot_historical_aqi(historical: pd.DataFrame, output_dir: Path) -> list[str]:
    files: list[str] = []
    stations = sorted(historical["station_name"].unique())
    fig, axes = plt.subplots(len(stations), 1, figsize=(14, max(8, 2.5 * len(stations))), sharex=True)
    axes = np.atleast_1d(axes)
    for ax, station in zip(axes, stations):
        subset = historical.loc[historical["station_name"] == station].sort_values("timestamp")
        # Monthly means provide a readable descriptive view; raw hourly rows remain unchanged.
        monthly = subset.set_index("timestamp")["aqi"].resample("MS").agg(["mean", "count"])
        ax.plot(monthly.index, monthly["mean"], marker=".", linewidth=0.9)
        ax.set_ylabel("Mean AQI")
        ax.set_title(station)
        ax.grid(alpha=0.2)
    axes[-1].xaxis.set_major_locator(mdates.YearLocator())
    axes[-1].xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    fig.autofmt_xdate()
    fig.suptitle("Historical monthly AQI profile · source timezone unresolved", fontsize=15)
    path = output_dir / "historical_aqi_monthly_trends.png"
    _save(fig, path)
    files.append(path.name)

    fig, axes = plt.subplots(2, 2, figsize=(12, 8))
    axes = axes.flatten()
    for ax, station in zip(axes, stations):
        subset = _safe_values(historical.loc[historical["station_name"] == station], "aqi")
        if subset.empty:
            ax.text(0.5, 0.5, "No AQI values", ha="center", va="center", transform=ax.transAxes)
        else:
            ax.hist(subset, bins=45, alpha=0.8)
        ax.set_title(station)
        ax.set_xlabel("AQI index points")
        ax.set_ylabel("Observations")
        ax.grid(alpha=0.15)
    fig.suptitle("Historical AQI distributions — separate from pollutant concentrations", fontsize=14)
    path = output_dir / "historical_aqi_distributions.png"
    _save(fig, path)
    files.append(path.name)
    return files


def generate_all_charts(
    pollutant: pd.DataFrame,
    historical: pd.DataFrame,
    temporal: dict[str, pd.DataFrame],
    weather_corr: pd.DataFrame,
    missingness: pd.DataFrame,
    output_dir: Path,
) -> list[str]:
    output_dir.mkdir(parents=True, exist_ok=True)
    files = [
        plot_distributions(pollutant, output_dir),
        plot_daily_trends(temporal["daily"], output_dir),
        plot_diurnal_profiles(temporal["hour_of_day"], output_dir),
        plot_monthly_coverage(temporal["monthly"], output_dir),
        plot_weather_relationships(weather_corr, output_dir),
        plot_missingness(missingness, output_dir),
    ]
    files.extend(plot_historical_aqi(historical, output_dir))
    return files
