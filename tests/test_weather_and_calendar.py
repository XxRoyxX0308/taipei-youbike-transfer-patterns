from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from youbike_patterns.cleanse.calendar import parse_office_calendar
from youbike_patterns.cleanse.weather import parse_codis_records


def _record(time: str, rain: float | None, temperature: float = 20.0) -> dict:
    return {
        "DataTime": time,
        "Precipitation": {"Accumulation": rain},
        "PrecipitationDuration": {"Total": 0.0},
        "AirTemperature": {"Instantaneous": temperature},
        "RelativeHumidity": {"Instantaneous": 80},
        "WindSpeed": {"Mean": 2.0},
    }


def test_observations_are_keyed_by_the_hour_they_cover() -> None:
    frame = parse_codis_records(
        [_record("2023-01-01T01:00:00", 0.0), _record("2023-01-01T23:59:00", 1.5)]
    )
    assert frame["hour_start"].tolist() == [
        pd.Timestamp("2023-01-01 00:00"),
        pd.Timestamp("2023-01-01 23:00"),
    ]


def test_special_precipitation_codes() -> None:
    frame = parse_codis_records(
        [
            _record("2023-01-01T01:00:00", -9.8),  # trace
            _record("2023-01-01T02:00:00", -9.9),  # unavailable
            _record("2023-01-01T03:00:00", 2.5),
        ]
    )
    assert frame["is_trace"].tolist() == [True, False, False]
    assert frame["precipitation_mm"].iloc[0] == 0.0
    assert pd.isna(frame["precipitation_mm"].iloc[1])
    assert frame["precipitation_mm"].iloc[2] == pytest.approx(2.5)


def test_office_calendar(tmp_path: Path) -> None:
    path = tmp_path / "calendar.csv"
    path.write_text(
        "西元日期,星期,是否放假,備註\n20230106,五,0,\n20230107,六,0,補行上班\n20230108,日,2,\n",
        encoding="utf-8-sig",
    )
    calendar = parse_office_calendar(path)
    assert calendar["is_day_off"].tolist() == [False, False, True]
    assert calendar.loc[1, "note_zh"] == "補行上班"
