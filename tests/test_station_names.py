from __future__ import annotations

import pandas as pd
import pytest

from youbike_patterns.cleanse.station_names import (
    MATCH_ALIAS,
    MATCH_EXACT,
    MATCH_FUZZY,
    MATCH_NONE,
    MATCH_WILDCARD,
    StationMatcher,
    display_name,
    match_key,
)


@pytest.fixture
def stations() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "station_id": ["1", "2", "3", "4", "5", "6", "7"],
            "name": [
                "捷運士林站(2號出口)",
                "臺灣科技大學後門",
                "後港公園",
                "後港公園",
                "南京東路五段59巷口",
                "糖廍文化園區",
                "水源路11_1號旁",
            ],
            "city": ["Taipei City"] * 2 + ["New Taipei City"] + ["Taipei City"] * 4,
        }
    )


def test_display_name_strips_prefix_and_normalises_width() -> None:
    assert display_name("YouBike2.0_捷運士林站（2號出口）") == "捷運士林站(2號出口)"
    assert display_name("  中山  青島路口 ") == "中山 青島路口"


def test_match_key_unifies_tai_variants_and_spacing() -> None:
    assert match_key("臺灣科技大學 後門") == match_key("台灣科技大學後門")


def test_exact_match(stations: pd.DataFrame) -> None:
    match = StationMatcher(stations).match("台灣科技大學後門")
    assert (match.station_id, match.method) == ("2", MATCH_EXACT)


def test_ambiguous_name_prefers_taipei(stations: pd.DataFrame) -> None:
    match = StationMatcher(stations).match("後港公園")
    assert match.station_id == "4"
    assert match.ambiguous


def test_fuzzy_match_above_cutoff(stations: pd.DataFrame) -> None:
    match = StationMatcher(stations, fuzzy_cutoff=0.85).match("南京東路五段59巷")
    assert (match.station_id, match.method) == ("5", MATCH_FUZZY)
    assert 0.85 <= match.score < 1


def test_fuzzy_match_never_changes_numbers(stations: pd.DataFrame) -> None:
    match = StationMatcher(stations, fuzzy_cutoff=0.85).match("南京東路五段58巷口")
    assert match.method == MATCH_NONE


def test_lost_character_wildcard(stations: pd.DataFrame) -> None:
    match = StationMatcher(stations).match("糖?文化園區")
    assert (match.station_id, match.method) == ("6", MATCH_WILDCARD)


def test_hyphen_and_underscore_are_equivalent(stations: pd.DataFrame) -> None:
    match = StationMatcher(stations).match("水源路11-1號旁")
    assert (match.station_id, match.method) == ("7", MATCH_EXACT)


def test_unmatched_below_cutoff(stations: pd.DataFrame) -> None:
    match = StationMatcher(stations).match("完全不同的站名")
    assert (match.station_id, match.method) == (None, MATCH_NONE)


def test_alias_wins_over_everything(stations: pd.DataFrame) -> None:
    matcher = StationMatcher(stations, aliases={match_key("舊站名"): "5"})
    match = matcher.match("舊站名")
    assert (match.station_id, match.method) == ("5", MATCH_ALIAS)


def test_alias_to_unknown_station_is_rejected(stations: pd.DataFrame) -> None:
    with pytest.raises(ValueError, match="unknown station"):
        StationMatcher(stations, aliases={"x": "999"})
