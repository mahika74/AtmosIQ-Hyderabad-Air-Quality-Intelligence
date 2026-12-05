import pandas as pd

from app.services.csv_audit import audit_csv


def test_audit_profiles_missingness_station_and_pollutant(tmp_path) -> None:
    source = tmp_path / "sample.csv"
    pd.DataFrame(
        {
            "Timestamp": ["2024-01-01 00:00:00", "2024-01-01 01:00:00", "2024-01-01 01:00:00"],
            "Station Name": ["Station A", "Station A", "Station A"],
            "PM2.5 (ug/m3)": [10.0, None, None],
        }
    ).to_csv(source, index=False)

    report = audit_csv(source)
    assert report["row_count"] == 3
    assert report["duplicate_row_count"] == 1
    assert "Station Name" in report["station_column_candidates"]
    assert report["pollutant_column_candidates"][0]["pollutant_candidate"] == "PM2.5"
    assert report["datetime_candidates"][0]["parseable_count"] == 3
