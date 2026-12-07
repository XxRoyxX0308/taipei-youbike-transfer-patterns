"""build_profiles on a tiny hand-checked example: per-day shares, volumes, eligibility."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from youbike_patterns.analysis.station_types import build_profiles

SERVICE_HOURS = (6, 24)
# Two workdays and one day off, all in the learn split.
DATES = {"2023-01-02": "workday", "2023-01-03": "workday", "2023-01-07": "day_off"}


def _hours() -> pd.DataFrame:
    stamps = pd.DatetimeIndex(
        [pd.Timestamp(d) + pd.Timedelta(hours=h) for d in DATES for h in range(24)]
    )
    return pd.DataFrame(
        {
            "hour_start": stamps,
            "date": stamps.normalize(),
            "hour_of_day": stamps.hour,
            "day_type": [DATES[str(s.date())] for s in stamps],
            "split": "learn",
        }
    )


def _station_hour() -> pd.DataFrame:
    rows = [
        # A: 2 departures at 08:00 on each workday, 1 arrival at 18:00 on the day off,
        # and 5 departures at 03:00 (outside service hours, so not counted anywhere).
        ("A", "2023-01-02 08:00", 2, 0),
        ("A", "2023-01-03 08:00", 2, 0),
        ("A", "2023-01-07 18:00", 0, 1),
        ("A", "2023-01-02 03:00", 5, 0),
        # B: 3 arrivals at 09:00 on one workday and 3 departures at 17:00 on the day off.
        ("B", "2023-01-02 09:00", 0, 3),
        ("B", "2023-01-07 17:00", 3, 0),
        # C: one trip end only, below the minimum.
        ("C", "2023-01-03 12:00", 1, 0),
    ]
    frame = pd.DataFrame(rows, columns=["station_id", "hour_start", "departures", "arrivals"])
    return frame.assign(hour_start=pd.to_datetime(frame["hour_start"]))


def _build(station_hour: pd.DataFrame):
    return build_profiles(station_hour, _hours(), "learn", SERVICE_HOURS, min_trip_ends=2)


def test_shares_are_per_day_and_sum_to_one() -> None:
    shares = _build(_station_hour()).shares
    assert shares.shape == (2, 72)
    a, b = shares.loc["A"], shares.loc["B"]
    # A: workday 08 departures 4 trips / 2 days = 2 per day; day-off 18 arrivals 1 per day.
    assert a[("workday", "departures", 8)] == pytest.approx(2 / 3)
    assert a[("day_off", "arrivals", 18)] == pytest.approx(1 / 3)
    # B: workday 09 arrivals 3 / 2 days = 1.5 per day; day-off 17 departures 3 per day.
    assert b[("workday", "arrivals", 9)] == pytest.approx(1.5 / 4.5)
    assert b[("day_off", "departures", 17)] == pytest.approx(3 / 4.5)
    np.testing.assert_allclose(shares.sum(axis=1), 1.0)
    assert (
        shares.drop(columns=[("workday", "departures", 8), ("day_off", "arrivals", 18)]).loc["A"]
        == 0
    ).all()


def test_volumes_count_service_hours_and_drop_inactive_stations() -> None:
    profiles = _build(_station_hour())
    assert profiles.volume.to_dict() == {"A": 5, "B": 6}  # A's 03:00 trips excluded
    assert "C" not in profiles.shares.index
    assert profiles.counts.loc["A", ("workday", "departures", 8)] == 4
    assert profiles.days.to_dict() == {"day_off": 1, "workday": 2}


def test_row_order_does_not_change_the_result() -> None:
    base = _build(_station_hour())
    shuffled = _station_hour().sample(frac=1, random_state=3).reset_index(drop=True)
    other = _build(shuffled)
    pd.testing.assert_frame_equal(other.shares, base.shares, check_exact=True)
    pd.testing.assert_series_equal(other.volume, base.volume, check_exact=True)
