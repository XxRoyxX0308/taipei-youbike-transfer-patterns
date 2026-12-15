"""Nearest-gauge rain flags and the land-use / local-rain columns of the master table."""

from __future__ import annotations

import pandas as pd

from youbike_patterns.organize.local_context import (
    add_local_context,
    local_rain_table,
    rain_flags,
)


def _flags(values: list[float | None], reference: list[float | None]) -> pd.DataFrame:
    return rain_flags(pd.Series(values, dtype=float), pd.Series(reference, dtype=float), 0.5, 2)


def test_rainy_needs_half_a_millimetre_and_both_gauges_present() -> None:
    f = _flags([0.5, 0.4, 2.0, 2.0], [0.0, 0.0, None, -999.5])
    assert f["rainy"].tolist() == [True, False, False, False]
    assert f["missing"].tolist() == [False, False, True, True]


def test_dry_needs_three_clear_hours_at_both_gauges() -> None:
    f = _flags([0.0, 0.0, 0.0, 0.0, 0.0], [0.0, 0.0, 0.0, 0.0, 0.0])
    # The first two hours cannot be confirmed dry: their earlier hours are unknown.
    assert f["dry"].tolist() == [False, False, True, True, True]


def test_trace_is_never_dry_nor_rainy_at_either_gauge() -> None:
    local_trace = _flags([0.0, 0.0, -9.8, 0.0, 0.0, 0.0], [0.0] * 6)
    reference_trace = _flags([0.0] * 6, [0.0, 0.0, -9.8, 0.0, 0.0, 0.0])
    for f in (local_trace, reference_trace):
        assert not f["rainy"].any()
        assert f["dry"].tolist() == [False, False, False, False, False, True]
        assert not f["missing"].any()


def test_missing_hour_before_means_not_dry() -> None:
    f = _flags([0.0, None, 0.0, 0.0, 0.0], [0.0] * 5)
    assert f["dry"].tolist() == [False, False, False, False, True]


def test_master_table_columns() -> None:
    hours = pd.date_range("2023-03-01 06:00", periods=4, freq="h").astype("datetime64[us]")
    readings = pd.DataFrame({"G1": [0.0, 0.0, 0.0, 1.5], "REF": [0.0, 0.0, 0.0, -9.8]}, index=hours)
    rain = local_rain_table(readings, ["G1"], "REF", 0.5, 2)
    trips = pd.DataFrame(
        {
            "rent_hour": [hours[2], hours[3], hours[3]],
            "origin_id": ["s1", "s1", "x9"],
            "dest_id": ["s2", "x9", "s1"],
        }
    )
    labels = pd.Series({"s1": "residential", "s2": "work_school"})
    gauges = pd.Series({"s1": "G1"})
    out = add_local_context(trips, labels, gauges, rain)

    assert list(out.columns[:3]) == ["rent_hour", "origin_id", "dest_id"]
    assert out["origin_landuse"].tolist()[:2] == ["residential", "residential"]
    assert out["origin_landuse"].isna().tolist() == [False, False, True]
    assert out["dest_landuse"].tolist()[0] == "work_school"
    assert out["dest_landuse"].isna().tolist() == [False, True, False]
    assert out["origin_gauge_id"].isna().tolist() == [False, False, True]
    assert out["is_dry_local"].tolist()[:2] == [True, False]
    assert out["is_rainy_local"].tolist()[:2] == [False, True]
    assert out["rain_local_mm"].tolist()[:2] == [0.0, 1.5]
    assert out["is_rainy_local"].isna().tolist() == [False, False, True]
