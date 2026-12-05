from __future__ import annotations

from datetime import datetime
from pathlib import Path

import pandas as pd
import pytest

from youbike_patterns.analysis.spark import hadoop_native_io_available, read_parquet
from youbike_patterns.io import write_parquet


def test_native_io_detection(tmp_path: Path) -> None:
    assert hadoop_native_io_available("posix", {})
    assert not hadoop_native_io_available("nt", {})
    (tmp_path / "bin").mkdir()
    (tmp_path / "bin" / "winutils.exe").touch()
    assert not hadoop_native_io_available("nt", {"HADOOP_HOME": str(tmp_path)})
    (tmp_path / "bin" / "hadoop.dll").touch()
    assert hadoop_native_io_available("nt", {"HADOOP_HOME": str(tmp_path)})


@pytest.mark.spark
def test_read_parquet_keeps_naive_timestamps_and_filters(spark, tmp_path: Path) -> None:
    frame = pd.DataFrame(
        {
            "rent_hour": pd.to_datetime(["2023-03-01 08:00", "2023-11-01 18:00"]).astype(
                "datetime64[us]"
            ),
            "split": pd.Categorical(["learn", "test"]),
            "trips": [1, 2],
        }
    )
    write_parquet(frame, tmp_path / "month=2023-03" / "part-0.parquet")

    loaded = read_parquet(spark, tmp_path, ["rent_hour", "split"], equals={"split": "test"})
    rows = loaded.collect()
    assert len(rows) == 1
    # Naive local time must come back unchanged (no time-zone shift).
    assert rows[0].rent_hour == datetime(2023, 11, 1, 18, 0)
    assert rows[0].split == "test"
