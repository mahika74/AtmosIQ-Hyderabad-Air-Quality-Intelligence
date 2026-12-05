from __future__ import annotations

import pandas as pd
import pytest


def test_real_pyarrow_parquet_round_trip(tmp_path):
    pytest.importorskip("pyarrow")
    source = pd.DataFrame({
        "station": ["ECIL Kapra", "Zoo Park"],
        "timestamp_utc": pd.to_datetime(["2024-01-01T00:00:00Z", "2024-01-01T00:15:00Z"], utc=True),
        "pm25_ug_m3": [12.5, None],
    })
    path = tmp_path / "phase4_pyarrow_roundtrip.parquet"
    source.to_parquet(path, index=False, engine="pyarrow", compression="zstd")
    restored = pd.read_parquet(path, engine="pyarrow")
    pd.testing.assert_frame_equal(source, restored)
