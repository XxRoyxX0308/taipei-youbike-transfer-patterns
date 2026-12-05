from __future__ import annotations

import pandas as pd
import pytest

from youbike_patterns.cleanse.trips import (
    cleanse_trips,
    derive_return_hour,
    parse_duration_seconds,
    parse_local_timestamp,
)
from youbike_patterns.config import Config


def _raw(rows: list[tuple]) -> pd.DataFrame:
    return pd.DataFrame(
        rows,
        columns=[
            "rent_time",
            "rent_station",
            "return_time",
            "return_station",
            "duration",
            "rent_date",
        ],
    )


def test_duration_parsing_accepts_long_hours_and_rejects_garbage() -> None:
    parsed = parse_duration_seconds(pd.Series(["00:04:39", "25:00:01", "4:39", None, "00:61:00"]))
    assert parsed.iloc[0] == 279
    assert parsed.iloc[1] == 25 * 3600 + 1
    assert parsed.iloc[2:].isna().all()


def test_timestamp_parsing_flags_unexpected_offsets() -> None:
    parsed, wrong = parse_local_timestamp(
        pd.Series(["2023-01-09T08:00:00+08:00", "2023-01-09T08:00:00+00:00", "not a time"])
    )
    assert parsed.iloc[0] == pd.Timestamp("2023-01-09 08:00")
    assert wrong.tolist() == [False, True, True]
    assert pd.isna(parsed.iloc[2])


def test_cleansing_rules_and_row_accounting(config: Config) -> None:
    t = "2023-03-01T08:00:00+08:00"
    raw = _raw(
        [
            (t, "A站", t, "B站", "00:10:00", "2023-03-01"),  # kept
            (t, "A站", "2023-03-01T09:00:00+08:00", "C站", "00:55:00", "2023-03-01"),  # kept
            (t, "A站", t, "A站", "00:00:45", "2023-03-01"),  # same-station retry
            (t, "A站", t, "B站", "00:00:10", "2023-03-01"),  # too short
            (t, "A站", t, "B站", "07:00:00", "2023-03-01"),  # too long
            (t, None, t, "B站", "00:10:00", "2023-03-01"),  # missing field
            (
                "2022-12-31T23:00:00+08:00",
                "A站",
                t,
                "B站",
                "00:10:00",
                "2022-12-31",
            ),  # outside year
            ("garbage", "A站", t, "B站", "00:10:00", "2023-03-01"),  # unparseable
        ]
    )
    trips, report = cleanse_trips(raw, config.cleansing, 2023, "test.csv")

    assert report.rows_read == 8
    assert report.rows_kept == 2
    assert report.dropped == {
        "missing_field": 1,
        "unparseable_time_or_duration": 1,
        "unexpected_utc_offset": 0,
        "outside_study_year": 1,
        "too_short": 1,
        "same_station_docking_retry": 1,
        "too_long": 1,
    }
    # 10 min from mid-hour stays in 08:00; 55 min crosses into 09:00.
    assert trips["return_hour"].tolist() == [
        pd.Timestamp("2023-03-01 08:00"),
        pd.Timestamp("2023-03-01 09:00"),
    ]
    assert trips["duration_s"].tolist() == [600, 3300]
    assert report.reported_return_equals_rent_hour == pytest.approx(0.5)
    assert report.derived_return_after_rent_hour == pytest.approx(0.5)


@pytest.mark.parametrize(
    ("minutes", "expected_hour"), [(0, 8), (29, 8), (30, 9), (89, 9), (90, 10)]
)
def test_return_hour_is_the_most_likely_hour(minutes: int, expected_hour: int) -> None:
    rent = pd.Series([pd.Timestamp("2023-03-01 08:00")])
    derived = derive_return_hour(rent, pd.Series([minutes * 60.0]), assumed_rent_minute=30)
    assert derived.iloc[0].hour == expected_hour


def test_station_names_are_normalised(config: Config) -> None:
    t = "2023-03-01T08:00:00+08:00"
    raw = _raw([(t, "捷運士林站（2號出口）", t, " B站 ", "00:10:00", "2023-03-01")])
    trips, _ = cleanse_trips(raw, config.cleansing, 2023, "test.csv")
    assert trips.loc[0, "origin_name"] == "捷運士林站(2號出口)"
    assert trips.loc[0, "dest_name"] == "B站"
