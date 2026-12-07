"""Descriptive type names (describe_types) next to the unchanged code labels."""

from __future__ import annotations

import pandas as pd

from youbike_patterns.analysis.station_types import describe_types, label_types, name_types


def _summary(rows: list[tuple[int, float, float, float]]) -> pd.DataFrame:
    """(stations, departure share, AM-peak arrival share, PM-peak arrival share) per type."""
    return pd.DataFrame(
        {
            "type_id": range(len(rows)),
            "stations": [r[0] for r in rows],
            "departure_share": [r[1] for r in rows],
            "day_off_share": [0.38] * len(rows),
            "am_arrival_share": [r[2] for r in rows],
            "pm_arrival_share": [r[3] for r in rows],
        }
    )


# k = 4 and k = 2 centroids of the real learn split (reports/tables/h1_type_summary.csv).
K4 = _summary(
    [
        (257, 0.185, 0.271, 0.079),
        (320, 0.342, 0.077, 0.117),
        (355, 0.090, 0.068, 0.205),
        (290, 0.773, 0.026, 0.036),
    ]
)
K2 = _summary([(808, 0.161, 0.132, 0.150), (414, 0.684, 0.045, 0.048)])


def test_k4_names() -> None:
    assert describe_types(K4).tolist() == ["AM-arrival", "balanced", "PM-arrival", "rental-heavy"]


def test_k2_names() -> None:
    assert describe_types(K2).tolist() == ["mixed", "rental-heavy"]


def test_code_labels_are_unchanged() -> None:
    named = name_types(K4)
    assert named["type_label"].tolist() == label_types(K4)["type_label"].tolist()
    assert named["type_label"].tolist() == [
        "office",
        "residential (two-way)",
        "residential",
        "transit hub",
    ]
    assert named.columns[:3].tolist() == ["type_id", "type_name", "type_label"]


def test_duplicate_names_get_a_suffix() -> None:
    two_hubs = _summary([(10, 0.8, 0.01, 0.01), (10, 0.7, 0.01, 0.01)])
    assert describe_types(two_hubs).tolist() == ["rental-heavy 1", "rental-heavy 2"]
