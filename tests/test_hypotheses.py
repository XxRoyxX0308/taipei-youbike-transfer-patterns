"""Unit tests for the hypothesis-specific building blocks (H1-H4, FP-growth scoring)."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from youbike_patterns.analysis.commute import share_difference
from youbike_patterns.analysis.corridors import (
    distance_band_edges,
    fit_gravity,
    haversine_km,
    independent_null,
    jaccard,
    null_samples,
    pair_counts,
    summarise_null,
    trip_table,
)
from youbike_patterns.analysis.rain import match_controls, percent_change
from youbike_patterns.analysis.rules import score_rules
from youbike_patterns.analysis.station_types import (
    ROLE_GROUP_HOME,
    ROLE_GROUP_OTHER,
    ROLE_GROUP_WORK,
    build_profiles,
    label_types,
    role_group,
    split_months,
    split_profiles,
)
from youbike_patterns.config import load_config
from youbike_patterns.organize.hours import assign_day_split

# ---- H1 -------------------------------------------------------------------------------


def _hours(days: int = 2) -> pd.DataFrame:
    stamps = pd.date_range("2023-01-02", periods=24 * days, freq="h")
    return pd.DataFrame(
        {
            "hour_start": stamps.astype("datetime64[us]"),
            "date": stamps.normalize().astype("datetime64[us]"),
            "hour_of_day": stamps.hour,
            "day_type": ["workday"] * 24 + ["day_off"] * 24 * (days - 1),
            "split": "learn",
        }
    )


def test_profiles_are_normalised_per_station_and_filtered_by_volume() -> None:
    hours = _hours()
    station_hour = pd.DataFrame(
        {
            "station_id": ["busy", "busy", "quiet"],
            "hour_start": hours["hour_start"].iloc[[8, 32, 8]].to_numpy(),
            "departures": [30, 10, 1],
            "arrivals": [10, 0, 0],
        }
    )
    profiles = build_profiles(station_hour, hours, "learn", (6, 24), min_trip_ends=10)
    assert list(profiles.shares.index) == ["busy"]
    assert profiles.shares.sum(axis=1).iloc[0] == pytest.approx(1.0)
    assert profiles.shares.loc["busy", ("workday", "departures", 8)] == pytest.approx(30 / 50)
    assert profiles.volume["busy"] == 50


def test_profiles_keep_stations_with_any_trip_at_a_zero_threshold() -> None:
    hours = _hours()
    station_hour = pd.DataFrame(
        {
            "station_id": ["busy", "quiet"],
            "hour_start": hours["hour_start"].iloc[[8, 8]].to_numpy(),
            "departures": [30, 1],
            "arrivals": [10, 0],
        }
    )
    profiles = split_profiles(station_hour, hours, {"learn": 1.0}, (6, 24), 0)
    assert sorted(profiles["learn"].shares.index) == ["busy", "quiet"]
    assert not profiles["learn"].shares.isna().any().any()


def _year_days() -> pd.DataFrame:
    dates = pd.date_range("2023-01-01", "2023-12-31", freq="D")
    return pd.DataFrame(
        {
            "date": dates.astype("datetime64[us]"),
            "day_type": np.where(dates.dayofweek >= 5, "day_off", "workday"),
        }
    )


def test_day_split_is_stratified_by_month_and_day_type() -> None:
    days = _year_days()
    labels = assign_day_split(days, (0.8, 0.1, 0.1), seed=42)
    assert set(labels) == {"learn", "validate", "test"}
    counts = labels.value_counts()
    assert counts["learn"] == pytest.approx(0.8 * len(days), abs=12)
    # Every month has workdays in every part, so every part covers every season.
    workdays = days["day_type"] == "workday"
    per_month = pd.crosstab(days.loc[workdays, "date"].dt.month, labels[workdays])
    assert (per_month > 0).all().all()


def test_day_split_is_reproducible_and_ignores_row_order() -> None:
    days = _year_days()
    first = assign_day_split(days, (0.8, 0.1, 0.1), seed=7)
    shuffled = days.sample(frac=1, random_state=0)
    second = assign_day_split(shuffled, (0.8, 0.1, 0.1), seed=7)
    assert first.equals(second.loc[first.index])
    assert not first.equals(assign_day_split(days, (0.8, 0.1, 0.1), seed=8))
    with pytest.raises(ValueError, match="one row per date"):
        assign_day_split(pd.concat([days, days.head(1)]), (0.8, 0.1, 0.1), seed=7)


def test_split_months_scales_the_day_split_by_its_days() -> None:
    config = load_config()
    hours = _year_days().assign(split="learn")
    hours.loc[hours.index[:73], "split"] = "test"
    months = split_months(hours, config, by_day=True)
    assert months["test"] == pytest.approx(73 / (365 / 12))
    assert months["validate"] == 0
    assert split_months(hours, config, by_day=False) == {
        "learn": 6.0,
        "validate": 3.0,
        "test": 3.0,
    }


def test_label_rules() -> None:
    summary = pd.DataFrame(
        {
            "type_id": [0, 1, 2, 3, 4],
            "stations": [10, 10, 10, 10, 10],
            "departure_share": [0.1, 0.1, 0.8, 0.1, 0.4],
            "day_off_share": [0.2, 0.2, 0.2, 0.2, 0.2],
            "am_arrival_share": [0.30, 0.30, 0.05, 0.05, 0.05],
            "pm_arrival_share": [0.05, 0.05, 0.05, 0.30, 0.30],
            "tag_campus_lift": [3.0, 0.5, 0.0, 0.0, 0.0],
        }
    )
    labelled = label_types(summary)
    assert labelled["type_label"].tolist() == [
        "campus",
        "office",
        "transit hub",
        "residential",
        "residential (two-way)",
    ]
    assert labelled["role_group"].tolist() == [
        ROLE_GROUP_WORK,
        ROLE_GROUP_WORK,
        ROLE_GROUP_OTHER,
        ROLE_GROUP_HOME,
        ROLE_GROUP_HOME,
    ]


def test_duplicate_labels_get_numbered() -> None:
    summary = pd.DataFrame(
        {
            "type_id": [0, 1],
            "stations": [10, 10],
            "departure_share": [0.1, 0.1],
            "day_off_share": [0.2, 0.2],
            "am_arrival_share": [0.05, 0.06],
            "pm_arrival_share": [0.30, 0.31],
        }
    )
    assert label_types(summary)["type_label"].tolist() == ["residential 1", "residential 2"]


def test_role_group_handles_qualified_labels() -> None:
    assert role_group("office 2") == ROLE_GROUP_WORK
    assert role_group("residential (two-way)") == ROLE_GROUP_HOME
    assert role_group("residential 1") == ROLE_GROUP_HOME
    assert role_group("transit hub") == ROLE_GROUP_OTHER


# ---- H2 -------------------------------------------------------------------------------


def test_share_difference() -> None:
    columns = pd.MultiIndex.from_tuples(
        [("am_peak", "work"), ("am_peak", "home"), ("pm_peak", "work"), ("pm_peak", "home")],
        names=["period", "group"],
    )
    table = pd.DataFrame([[80, 20, 30, 70]], columns=columns)
    assert share_difference(table, "work", "am_peak", "pm_peak") == pytest.approx(0.8 - 0.3)
    assert share_difference(table, "home", "pm_peak", "am_peak") == pytest.approx(0.7 - 0.2)


# ---- H3 -------------------------------------------------------------------------------


def test_match_controls_uses_same_hour_day_type_and_window() -> None:
    stamps = pd.to_datetime(
        [
            "2023-03-01 08:00",
            "2023-03-02 08:00",
            "2023-03-03 08:00",
            "2023-03-03 09:00",
            "2023-05-01 08:00",
        ]
    )
    hours = pd.DataFrame(
        {
            "hour_start": stamps,
            "date": stamps.normalize(),
            "hour_of_day": stamps.hour,
            "day_type": "workday",
            "split": "learn",
            "rentals": [50, 100, 100, 999, 999],
            "is_rainy": [True, False, False, False, False],
        }
    )
    matched = match_controls(hours, hours["is_rainy"], ~hours["is_rainy"], 14, 2)
    assert len(matched) == 1
    assert matched.loc[0, "controls"] == 2  # 09:00 and the May hour are excluded
    assert matched.loc[0, "control_rentals"] == 100
    assert percent_change(matched) == pytest.approx(51 / 101 - 1)


# ---- H4 -------------------------------------------------------------------------------


def _pairs(rows: dict[tuple[str, str], int], dtype: str = "int64") -> pd.Series:
    return pd.Series(
        np.array(list(rows.values()), dtype=dtype),
        index=pd.MultiIndex.from_tuples(list(rows), names=["origin_id", "dest_id"]),
    )


# Four stations on a line, about 0.5 km apart (0.0045 degrees of latitude).
COORDINATES = pd.DataFrame(
    {"latitude": [25.0, 25.0045, 25.009, 25.0135], "longitude": 121.5},
    index=pd.Index(["A", "B", "C", "D"], name="station_id"),
)
EDGES = distance_band_edges(0.6, 1.2)  # bands: < 0.6 km, 0.6-1.2 km, >= 1.2 km


def test_pair_counts_drop_round_trips() -> None:
    od = pd.DataFrame(
        {
            "split": "test",
            "day_type": "workday",
            "period": "am_peak",
            "origin_id": ["A", "A", "B", "C", "A"],
            "dest_id": ["B", "B", "C", "A", "A"],
            "trips": [10, 5, 3, 2, 4],
        }
    )
    assert pair_counts(od, "test").to_dict() == {("A", "B"): 15, ("B", "C"): 3, ("C", "A"): 2}


def test_haversine_and_distance_bands() -> None:
    # One degree of latitude is about 111.2 km.
    assert haversine_km(25.0, 121.5, 26.0, 121.5) == pytest.approx(111.19, abs=0.01)
    np.testing.assert_allclose(EDGES, [0.0, 0.6, 1.2, np.inf])
    with pytest.raises(ValueError, match="multiple"):
        distance_band_edges(0.3, 1.0)


def test_trip_table_places_counts_and_excludes_the_diagonal() -> None:
    table = trip_table(_pairs({("A", "B"): 7, ("C", "A"): 2}), COORDINATES, EDGES)
    assert list(table.stations) == ["A", "B", "C"]
    assert table.observed[0, 1] == 7
    assert table.observed[2, 0] == 2
    assert (np.diag(table.band) == -1).all()
    assert table.band[0, 1] == 0  # A-B is about 0.5 km
    assert table.band[0, 2] == 1  # A-C is about 1.0 km
    with pytest.raises(ValueError, match="Same-station"):
        trip_table(_pairs({("A", "A"): 1}), COORDINATES, EDGES)
    with pytest.raises(ValueError, match="lack coordinates"):
        trip_table(_pairs({("A", "Z"): 1}), COORDINATES, EDGES)


def test_independent_null_keeps_trips_and_never_assigns_round_trips() -> None:
    table = trip_table(_pairs({("A", "B"): 100, ("B", "A"): 100}), COORDINATES, EDGES)
    expected = independent_null(table)
    assert expected.sum() == pytest.approx(200)
    assert np.diag(expected).sum() == 0
    (sample,) = null_samples(expected, table.trips, 1, np.random.default_rng(0))
    assert sample.sum() == 200
    assert len(sample) == 2  # only A->B and B->A are possible


def test_independent_null_handles_counts_beyond_int32_products() -> None:
    # 100,000 x 100,000 overflows int32; the probabilities must still be valid.
    counts = _pairs({("A", "B"): 100_000, ("B", "A"): 100_000, ("A", "C"): 1}, "int32")
    table = trip_table(counts, COORDINATES, EDGES)
    (sample,) = null_samples(independent_null(table), table.trips, 1, np.random.default_rng(2))
    assert sample.sum() == counts.sum()


def test_gravity_fit_reproduces_station_margins_and_trip_lengths() -> None:
    counts = _pairs(
        {
            ("A", "B"): 40,
            ("B", "A"): 30,
            ("B", "C"): 25,
            ("C", "D"): 20,
            ("A", "C"): 6,
            ("D", "B"): 5,
            ("A", "D"): 2,
        }
    )
    table = trip_table(counts, COORDINATES, EDGES)
    fit = fit_gravity(table, tolerance=1e-9)
    np.testing.assert_allclose(fit.expected.sum(axis=1), table.departures, rtol=1e-6)
    np.testing.assert_allclose(fit.expected.sum(axis=0), table.arrivals, rtol=1e-6)
    np.testing.assert_allclose(
        table.band_totals(fit.expected), table.band_totals(table.observed), rtol=1e-6
    )
    assert np.diag(fit.expected).sum() == 0
    assert fit.deterrence.max() == pytest.approx(1.0)
    assert fit.deterrence[0] > fit.deterrence[1]  # short trips are favoured


def test_gravity_with_fixed_deterrence_only_fits_margins() -> None:
    table = trip_table(_pairs({("A", "B"): 10, ("B", "C"): 10, ("C", "A"): 10}), COORDINATES, EDGES)
    deterrence = np.array([1.0, 0.5, 0.25])
    fit = fit_gravity(table, deterrence, tolerance=1e-9)
    np.testing.assert_allclose(fit.deterrence, deterrence)
    np.testing.assert_allclose(fit.expected.sum(axis=1), table.departures, rtol=1e-6)
    np.testing.assert_allclose(fit.expected.sum(axis=0), table.arrivals, rtol=1e-6)


def test_summarise_null_reports_mean_and_range() -> None:
    samples = [np.array([8, 1, 1]), np.array([6, 2, 2])]
    summary = summarise_null(samples, (0.3,))
    assert summary["replicates"] == 2
    assert summary["top_shares"]["0.3"] == pytest.approx(0.7)
    assert summary["top_share_range"]["0.3"] == pytest.approx([0.6, 0.8])


def test_jaccard() -> None:
    assert jaccard({1, 2, 3}, {2, 3, 4}) == pytest.approx(0.5)
    assert np.isnan(jaccard(set(), set()))


# ---- FP-growth --------------------------------------------------------------------------


def test_score_rules_on_another_split() -> None:
    rules = pd.DataFrame({"antecedent": [["a"], ["a"]], "consequent": [["b"], ["z"]]})
    itemsets = {frozenset({"a"}): 50, frozenset({"b"}): 40, frozenset({"a", "b"}): 30}
    scored = score_rules(rules, itemsets, total=100)
    assert scored.loc[0, "test_confidence"] == pytest.approx(0.6)
    assert scored.loc[0, "test_lift"] == pytest.approx(0.6 / 0.4)
    assert scored.loc[1].isna().all()
