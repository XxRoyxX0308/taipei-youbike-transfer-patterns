"""Unit tests for the hypothesis-specific building blocks (H1-H4, FP-growth scoring)."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from youbike_patterns.analysis.commute import share_difference
from youbike_patterns.analysis.corridors import jaccard, null_model_sample, pair_counts
from youbike_patterns.analysis.rain import match_controls, percent_change
from youbike_patterns.analysis.rules import score_rules
from youbike_patterns.analysis.station_types import (
    ROLE_GROUP_HOME,
    ROLE_GROUP_OTHER,
    ROLE_GROUP_WORK,
    build_profiles,
    label_types,
    role_group,
    select_k,
)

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


def test_select_k_prefers_stability_then_silhouette() -> None:
    table = pd.DataFrame(
        {"k": [3, 4, 5], "validate_ari": [0.80, 0.81, 0.60], "learn_silhouette": [0.30, 0.20, 0.40]}
    )
    assert select_k(table, tolerance=0.02) == 3
    assert select_k(table, tolerance=0.0) == 4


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


def test_pair_counts_and_null_model() -> None:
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
    counts = pair_counts(od, "test")
    assert counts.to_dict() == {("A", "B"): 15, ("B", "C"): 3, ("C", "A"): 2}
    sample = null_model_sample(counts, seed=0)
    assert sample.sum() == counts.sum()


def test_null_model_never_assigns_round_trips() -> None:
    counts = pd.Series(
        [100, 100],
        index=pd.MultiIndex.from_tuples([("A", "B"), ("B", "A")], names=["origin_id", "dest_id"]),
    )
    # Only A->B and B->A are possible once the diagonal is removed.
    assert len(null_model_sample(counts, seed=1)) == 2


def test_null_model_handles_counts_beyond_int32_products() -> None:
    # 100,000 x 100,000 overflows int32; the probabilities must still be valid.
    counts = pd.Series(
        np.array([100_000, 100_000, 1], dtype="int32"),
        index=pd.MultiIndex.from_tuples(
            [("A", "B"), ("B", "A"), ("A", "C")], names=["origin_id", "dest_id"]
        ),
    )
    assert null_model_sample(counts, seed=2).sum() == counts.sum()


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
