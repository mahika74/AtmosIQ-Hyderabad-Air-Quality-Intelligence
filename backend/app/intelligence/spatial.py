from __future__ import annotations

import math
from itertools import combinations
from typing import Any

import numpy as np
import pandas as pd

from .config import EXPECTED_STATIONS, LOCAL_TIMEZONE, load_geo_registry


class SpatialIntelligenceError(ValueError):
    """Raised when same-time station comparisons or station metadata are invalid."""


def haversine_km(lat_a: float, lon_a: float, lat_b: float, lon_b: float) -> float:
    radius_km = 6371.0088
    phi_a = math.radians(float(lat_a))
    phi_b = math.radians(float(lat_b))
    delta_phi = math.radians(float(lat_b) - float(lat_a))
    delta_lambda = math.radians(float(lon_b) - float(lon_a))
    value = math.sin(delta_phi / 2.0) ** 2 + math.cos(phi_a) * math.cos(phi_b) * math.sin(delta_lambda / 2.0) ** 2
    return 2.0 * radius_km * math.asin(min(1.0, math.sqrt(value)))


def _station_metadata(registry: dict[str, Any]) -> dict[str, dict[str, Any]]:
    rows = registry.get("stations", [])
    return {str(row["station"]): dict(row) for row in rows}


def _ensure_pollutant_frame(pollutant: pd.DataFrame) -> pd.DataFrame:
    required = {"station_name", "station_id", "timestamp_utc", "pm25_ug_m3", "pm10_ug_m3"}
    missing = required.difference(pollutant.columns)
    if missing:
        raise SpatialIntelligenceError(f"Pollutant data is missing required columns: {sorted(missing)}")
    work = pollutant.copy()
    work["timestamp_utc"] = pd.to_datetime(work["timestamp_utc"], utc=True, errors="coerce")
    if work["timestamp_utc"].isna().any():
        raise SpatialIntelligenceError("Pollutant data contains invalid timestamps.")
    station_names = tuple(sorted(work["station_name"].astype(str).unique()))
    if station_names != tuple(sorted(EXPECTED_STATIONS)):
        raise SpatialIntelligenceError(f"Expected {EXPECTED_STATIONS}; found {station_names}.")
    if work.duplicated(["station_name", "timestamp_utc"]).any():
        raise SpatialIntelligenceError("Duplicate station/timestamp keys block same-time comparisons.")
    return work.sort_values(["timestamp_utc", "station_name"]).reset_index(drop=True)


def build_geojson(registry: dict[str, Any]) -> dict[str, Any]:
    features = []
    for station in registry["stations"]:
        features.append(
            {
                "type": "Feature",
                "id": station["station_id"],
                "geometry": {"type": "Point", "coordinates": [float(station["longitude"]), float(station["latitude"])]},
                "properties": {
                    "station": station["station"],
                    "station_id": station["station_id"],
                    "coordinate_status": station["coordinate_status"],
                    "coordinate_source": station["coordinate_source"],
                    "coordinate_source_url": station["coordinate_source_url"],
                    "warning": "Station location reference only; not a spatial estimate of nearby pollution.",
                },
            }
        )
    return {
        "type": "FeatureCollection",
        "name": "AtmosIQ Hyderabad monitoring station reference candidates",
        "coordinate_policy": registry.get("coordinate_policy"),
        "features": features,
    }


def build_spatial_products(pollutant: pd.DataFrame, registry: dict[str, Any] | None = None) -> dict[str, pd.DataFrame | dict[str, Any]]:
    work = _ensure_pollutant_frame(pollutant)
    registry = registry or load_geo_registry()
    meta = _station_metadata(registry)
    if set(meta) != set(EXPECTED_STATIONS):
        raise SpatialIntelligenceError("Station geospatial registry does not match the four pilot stations.")
    for station in EXPECTED_STATIONS:
        station_ids = set(work.loc[work["station_name"].eq(station), "station_id"].astype(str))
        if station_ids != {str(meta[station]["station_id"])}:
            raise SpatialIntelligenceError(f"Station ID mismatch for {station}: data={station_ids}, registry={meta[station]['station_id']}.")

    summary_rows: list[dict[str, Any]] = []
    for station, group in work.groupby("station_name", sort=True):
        meta_row = meta[str(station)]
        expected_n = len(group)
        for feature in ("pm25_ug_m3", "pm10_ug_m3"):
            valid = pd.to_numeric(group[feature], errors="coerce")
            summary_rows.append(
                {
                    "station": station,
                    "station_id": str(group["station_id"].iloc[0]),
                    "pollutant": "PM2.5" if feature == "pm25_ug_m3" else "PM10",
                    "source_rows": expected_n,
                    "valid_count": int(valid.notna().sum()),
                    "coverage_pct": round(float(valid.notna().mean() * 100.0), 3),
                    "median_ug_m3": _finite(valid.median()),
                    "p75_ug_m3": _finite(valid.quantile(0.75)),
                    "p95_ug_m3": _finite(valid.quantile(0.95)),
                    "p99_ug_m3": _finite(valid.quantile(0.99)),
                    "latitude_reference_candidate": float(meta_row["latitude"]),
                    "longitude_reference_candidate": float(meta_row["longitude"]),
                    "coordinate_status": meta_row["coordinate_status"],
                    "coordinate_source_url": meta_row["coordinate_source_url"],
                    "interpretation": "Monitoring-station summary; does not represent all surrounding neighbourhoods.",
                }
            )
    station_summary = pd.DataFrame(summary_rows)

    relative_rows: list[dict[str, Any]] = []
    association_rows: list[dict[str, Any]] = []
    for feature, pollutant_name in (("pm25_ug_m3", "PM2.5"), ("pm10_ug_m3", "PM10")):
        wide = work.pivot(index="timestamp_utc", columns="station_name", values=feature).reindex(columns=EXPECTED_STATIONS)
        network_median = wide.median(axis=1, skipna=True)
        concurrent_n = wide.notna().sum(axis=1)
        comparable_timestamps = concurrent_n.ge(2)
        delta = wide.sub(network_median, axis=0).where(comparable_timestamps, axis=0)
        rank = wide.rank(axis=1, ascending=False, method="min").where(comparable_timestamps, axis=0)
        local_month = wide.index.tz_convert(LOCAL_TIMEZONE).strftime("%Y-%m")
        for station in EXPECTED_STATIONS:
            station_values = wide[station]
            frame = pd.DataFrame(
                {
                    "month_ist": local_month,
                    "station_value": station_values.to_numpy(),
                    "delta_from_same_timestamp_station_median": delta[station].to_numpy(),
                    "station_rank_highest_first": rank[station].to_numpy(),
                    "concurrent_station_count": concurrent_n.to_numpy(),
                }
            )
            for month, group in frame.groupby("month_ist", sort=True):
                valid = group.dropna(subset=["station_value", "delta_from_same_timestamp_station_median"])
                if valid.empty:
                    continue
                relative_rows.append(
                    {
                        "month_ist": month,
                        "station": station,
                        "pollutant": pollutant_name,
                        "valid_same_timestamp_observations": int(len(valid)),
                        "median_station_value_ug_m3": float(valid["station_value"].median()),
                        "median_delta_from_concurrent_station_median_ug_m3": float(valid["delta_from_same_timestamp_station_median"].median()),
                        "share_above_concurrent_station_median_pct": float((valid["delta_from_same_timestamp_station_median"] > 0).mean() * 100.0),
                        "mean_rank_highest_first": float(valid["station_rank_highest_first"].mean()),
                        "min_concurrent_station_count": int(valid["concurrent_station_count"].min()),
                        "comparison_scope": "Only stations with observations at the same timestamp; not a citywide average.",
                    }
                )

        for station_a, station_b in combinations(EXPECTED_STATIONS, 2):
            pair = wide[[station_a, station_b]].dropna()
            if len(pair) < 30:
                pearson = spearman = None
            else:
                pearson = _finite(pair[station_a].corr(pair[station_b], method="pearson"))
                spearman = _finite(pair[station_a].corr(pair[station_b], method="spearman"))
            association_rows.append(
                {
                    "pollutant": pollutant_name,
                    "station_a": station_a,
                    "station_b": station_b,
                    "paired_same_timestamp_n": int(len(pair)),
                    "pearson_r": pearson,
                    "spearman_rho": spearman,
                    "interpretation": "Same-time co-movement only; not sensor agreement or proof either station represents the other area.",
                }
            )

    distance_rows = []
    for station_a, station_b in combinations(EXPECTED_STATIONS, 2):
        a, b = meta[station_a], meta[station_b]
        distance_rows.append(
            {
                "station_a": station_a,
                "station_b": station_b,
                "straight_line_distance_km": round(
                    haversine_km(a["latitude"], a["longitude"], b["latitude"], b["longitude"]), 3
                ),
                "coordinate_status_a": a["coordinate_status"],
                "coordinate_status_b": b["coordinate_status"],
                "distance_method": "Haversine great-circle approximation using external coordinate candidates; not road distance.",
            }
        )

    return {
        "station_summary": station_summary,
        "same_timestamp_monthly_comparison": pd.DataFrame(relative_rows),
        "station_pairwise_associations": pd.DataFrame(association_rows),
        "station_pairwise_distances": pd.DataFrame(distance_rows),
        "geojson": build_geojson(registry),
        "registry": registry,
    }


def _finite(value: Any) -> float | None:
    if value is None or pd.isna(value):
        return None
    number = float(value)
    return number if np.isfinite(number) else None
