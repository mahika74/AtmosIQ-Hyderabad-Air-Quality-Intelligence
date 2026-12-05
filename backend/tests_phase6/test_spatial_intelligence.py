from __future__ import annotations

import pytest

from app.intelligence.config import load_geo_registry
from app.intelligence.spatial import build_geojson, build_spatial_products, haversine_km


def test_haversine_distance_is_symmetric_and_positive():
    a = haversine_km(17.35, 78.45, 17.47, 78.57)
    b = haversine_km(17.47, 78.57, 17.35, 78.45)
    assert a > 0
    assert a == pytest.approx(b, rel=1e-12)


def test_geojson_uses_longitude_latitude_and_marks_candidate_status():
    registry = load_geo_registry()
    payload = build_geojson(registry)
    assert payload["type"] == "FeatureCollection"
    assert len(payload["features"]) == 4
    first = payload["features"][0]
    assert len(first["geometry"]["coordinates"]) == 2
    assert first["properties"]["coordinate_status"] == "external_reference_candidate_unverified"
    assert "not a spatial estimate" in first["properties"]["warning"]


def test_spatial_products_are_same_timestamp_and_station_scoped(synthetic_station_frame):
    products = build_spatial_products(synthetic_station_frame)
    assert len(products["station_summary"]) == 8
    assert len(products["station_pairwise_distances"]) == 6
    assert len(products["station_pairwise_associations"]) == 12
    assert not products["same_timestamp_monthly_comparison"].empty
    assert products["station_summary"]["coordinate_status"].eq("external_reference_candidate_unverified").all()
    assert products["same_timestamp_monthly_comparison"]["comparison_scope"].str.contains("same timestamp").all()


def test_spatial_products_reject_station_id_mismatch(synthetic_station_frame):
    frame = synthetic_station_frame.copy()
    frame.loc[frame["station_name"].eq("ECIL Kapra"), "station_id"] = "wrong-id"
    with pytest.raises(Exception, match="Station ID mismatch"):
        build_spatial_products(frame)


def test_same_timestamp_comparison_excludes_timestamps_with_only_one_station(synthetic_station_frame):
    frame = synthetic_station_frame.copy()
    last_time = frame["timestamp_utc"].max()
    non_ecil = frame["station_name"].ne("ECIL Kapra") & frame["timestamp_utc"].eq(last_time)
    frame.loc[non_ecil, ["pm25_ug_m3", "pm10_ug_m3"]] = float("nan")
    products = build_spatial_products(frame)
    comparisons = products["same_timestamp_monthly_comparison"]
    ecil_pm25 = comparisons.loc[
        comparisons["station"].eq("ECIL Kapra") & comparisons["pollutant"].eq("PM2.5")
    ].iloc[0]
    assert ecil_pm25["valid_same_timestamp_observations"] == 239
