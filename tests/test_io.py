from __future__ import annotations

import math
from pathlib import Path

import pandas as pd

from youbike_patterns.io import read_json, write_csv, write_json, write_text


def test_text_outputs_use_lf_line_endings(tmp_path: Path) -> None:
    write_csv(pd.DataFrame({"a": [1, 2], "b": ["x", "臺北"]}), tmp_path / "t.csv")
    write_json({"rows": [1, 2]}, tmp_path / "m.json")
    write_text(tmp_path / "r.md", "# Title\n\nBody\n")
    for name in ("t.csv", "m.json", "r.md"):
        content = (tmp_path / name).read_bytes()
        assert b"\r\n" not in content
        assert content.endswith(b"\n")


def test_write_csv_round_trips_without_index(tmp_path: Path) -> None:
    frame = pd.DataFrame({"station": ["臺北車站"], "trips": [3]})
    write_csv(frame, tmp_path / "nested" / "t.csv")
    pd.testing.assert_frame_equal(pd.read_csv(tmp_path / "nested" / "t.csv"), frame)


def test_write_json_turns_nan_into_null(tmp_path: Path) -> None:
    write_json({"value": math.nan, "nested": [math.nan, 1.5]}, tmp_path / "m.json")
    assert read_json(tmp_path / "m.json") == {"value": None, "nested": [None, 1.5]}
