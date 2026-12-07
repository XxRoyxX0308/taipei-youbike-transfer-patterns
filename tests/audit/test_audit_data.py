"""Audit (agent A, DATA): data-layer facts recomputed from raw vs. the pipeline.

Each test asserts the CORRECT behaviour. Where the pipeline currently violates it the
test is xfail(strict=True) with a FINDING id, so the suite documents the bug and fails
loudly once it is fixed (remove the xfail then).
"""

from __future__ import annotations

import subprocess

import pytest
import r_data

pytestmark = pytest.mark.audit

MONTHS = [f"2023-{m:02d}" for m in range(1, 13)]


@pytest.fixture(scope="module")
def d() -> dict:
    return r_data.load()


def _git_show(path: str) -> str:
    return subprocess.run(
        ["git", "show", f"main:{path}"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        cwd=r_data.ROOT,
        check=True,
    ).stdout


# ---------------------------------------------------------------- a. rows / duplicates
def test_rows_read_match_raw(d):
    assert d["year"]["rows"] == 7_388_479
    assert d["pipeline_report"]["rows_read"] == d["year"]["rows"]
    for m in MONTHS:
        assert d["pipeline_report"]["files"][m]["rows_read"] == d["months"][m]["rows"]


def test_duplicate_counts_recomputed(d):
    assert d["year"]["exact_dup_rows"] == 16_699
    assert d["year"]["unique_rows"] == 7_371_780


def test_teammate_reported_counts(d):
    text = _git_show("reports/FINDINGS.md")
    assert f"{d['year']['rows']:,} rentals read" in text
    assert f"{d['pipeline_report']['rows_kept']:,} kept" in text


def test_kept_count_equals_raw_minus_documented_drops(d):
    # Pipeline-equivalent filter (no dedup) reproduces the pipeline exactly.
    assert d["year"]["expected_kept"] == d["pipeline_report"]["rows_kept"]
    for m in MONTHS:
        assert d["months"][m]["expected_kept"] == d["pipeline_report"]["files"][m]["rows_kept"]


def test_exact_duplicates_look_like_chance_collisions_not_double_logging(d):
    """Rent time is truncated to the hour, so two riders on the same OD pair in the same
    hour can share a duration to the second.

    All-pairs counts within (rent_time, origin, dest): under chance, pairs with equal
    durations are about half as many as pairs 1 s apart (ratio 0.5). Double logging would
    also put twins next to each other in the raw file far more often than 1-s pairs.
    Reviewer D: 16,887 / 33,377 = 0.506; file-adjacent share 14.5% vs 14.3%.
    """
    y = d["year"]
    assert y["pairs_diff0"] == 16_887
    assert y["pairs_diff1"] == 33_377
    assert abs(y["pairs_ratio_0_to_1"] - 0.5) <= 0.03, y["pairs_ratio_0_to_1"]
    # adjacency in raw file order: twins vs 1-second pairs, margin 2 percentage points
    assert abs(y["dup_twins_file_adjacent_share"] - y["onesec_pairs_file_adjacent_share"]) <= 0.02
    assert d["dup_multiplicity"]["2"] > 0.95 * sum(d["dup_multiplicity"].values())
    assert d["dup_days_with_any"] >= 360  # spread over the year, no burst day


def test_pipeline_keeps_exact_duplicates(d):
    # Correct given the chance-collision evidence: duplicates are NOT removed.
    assert d["pipeline_report"]["rows_kept"] == d["year"]["expected_kept"]
    assert d["year"]["dups_among_kept"] == 16_698


def test_processed_total_equals_cleansed(d):
    assert d["processed_trips"]["total_rows"] == d["pipeline_report"]["rows_kept"]


# ---------------------------------------------------------------- b. return time
def test_published_return_time_is_rent_time(d):
    for m in MONTHS:
        assert d["months"][m]["return_time_eq_rent_time_parsed"] == 1.0
        assert d["pipeline_report"]["files"][m]["reported_return_equals_rent_hour"] == 1.0


# ---------------------------------------------------------------- c. durations
def test_drop_counts_match_raw(d):
    y, dropped = d["year"], d["pipeline_report"]["dropped"]
    assert dropped["missing_field"] == y["null_any_field"]
    assert dropped["unparseable_time_or_duration"] == y["dur_unparseable"]
    assert dropped["too_long"] == y["dur_gt6h"]
    # too_short is applied after missing-field drop; ensure same order of magnitude
    assert dropped["too_short"] <= y["dur_lt30"]
    assert dropped["same_station_docking_retry"] == y["dur_30_60_same_station"]


# ---------------------------------------------------------------- d. return hour
def test_return_hour_row_level(d):
    """Checks the CODE against the +30 min rule (return_hour = floor(rent_hour + 30 min +
    duration)), not the rule itself. The rule is an assumption: it moves 418,114 trips
    (5.7%) to a later hour than plain floor(rent_hour + duration)."""
    assert d["year"]["ret30_moves_later_than_ret0"] == 418_114
    p = d["processed_trips"]
    assert all(p["months"][m]["row_level"] for m in MONTHS)
    assert p["row_level_mismatches"] == {"rent_hour": 0, "return_hour": 0, "duration_s": 0}
    assert p["return_hour_dist_equal"]


def test_return_hour_midnight_and_year_end(d):
    y = d["year"]
    assert y["cross_midnight_ret30"] == 7007
    # 0 only because the 159 rentals of 2023-12-31 23:00 all last < 30 min; nothing in
    # the code keeps a 2024 return hour (station_types.py:113 inner-joins it away).
    assert y["into_2024_ret30"] == 0
    assert d["arrivals_outside_hours_table"] == 0


@pytest.mark.xfail(
    strict=True,
    reason="FINDING SPLIT-1 (MINOR): arrivals are assigned to the split of "
    "their return hour (station_types.py:111-113), so 58 arrivals of rentals on "
    "06-30/09-30 cross into the next split",
)
def test_arrivals_stay_in_rent_split(d):
    assert d["arrivals_split_differs_from_rent_split"] == 0


# ---------------------------------------------------------------- e. station names
def test_name_map_volumes_consistent(d):
    assert d["name_map"]["rows"] == d["pipeline_report"]["distinct_names"] == 2298
    assert d["name_map"]["volume_mismatch_names"] == 0


def test_january_station_counts_and_match_rates(d):
    j = d["months"]["2023-01"]
    assert j["raw_rent_stations"] == 1235
    assert j["raw_all_names"] == 1784
    assert j["match_rent_side"] == pytest.approx(0.991, abs=5e-4)
    # own exact-only normalisation gives 96.8% both ends (earlier audit quoted 95.0%)
    assert j["match_both_ends"] == pytest.approx(0.9679, abs=5e-4)


def test_trip_end_match_rate_reproducible(d):
    # pipeline 99.13% trip-end rate (alias+wildcard+fuzzy included) vs own exact-only rate
    assert d["pipeline_report"]["trip_end_match_rate"] == pytest.approx(0.991267, abs=1e-6)
    assert d["year"]["match_trip_ends"] <= d["pipeline_report"]["trip_end_match_rate"]


def test_processed_null_ids_equal_unmatched_volume(d):
    p, n = d["processed_trips"], d["name_map"]
    assert p["origin_id_null"] == n["unmatched_origin_trips"]
    assert p["dest_id_null"] == n["unmatched_dest_trips"]


def test_trips_lost_to_station_level_jobs_recorded(d):
    """Trips with a null origin_id or dest_id are skipped by analysis/mappers.py:38-50."""
    p = d["processed_trips"]
    assert p["either_id_null"] == 127_383
    assert p["either_id_null_share"] == pytest.approx(0.017245, abs=1e-6)
    assert (p["origin_id_null"], p["dest_id_null"]) == (30_736, 98_288)


def test_cleansing_report_discloses_both_ends_and_unmatched_trips():
    """FINDING NAME-2, fixed in 809ecc7: the report must state the both-ends match rate
    and the trips with an unmatched end (skipped by analysis/mappers.py)."""
    import json

    rep = json.loads(
        (r_data.ROOT / "data" / "interim" / "cleansing_report.json").read_text("utf-8")
    )
    m = rep["station_matching"]
    kept = rep["totals"]["rows_kept"]
    assert kept == 7_386_834
    assert m["unmatched_trips"] == {"origin": 30_736, "destination": 98_288, "either_end": 127_383}
    assert m["both_ends_match_rate"] == pytest.approx(1 - 127_383 / 7_386_834, abs=1e-6)
    assert m["both_ends_match_rate"] == pytest.approx(
        1 - m["unmatched_trips"]["either_end"] / kept, abs=1e-6
    )


# ---------------------------------------------------------------- f. day type
def test_day_type_matches_dgpa_calendar(d):
    c = d["calendar"]
    assert c["days"] == 365 and c["hours_days"] == 365
    assert c["days_with_multiple_day_types"] == 0
    assert c["day_type_mismatch_dates"] == []
    assert ["2023-01-20", "小年夜"] in c["weekday_days_off"]
    assert any(x[0] == "2023-01-07" for x in c["weekend_workdays"])


def test_typhoon_days_match_config(d):
    c = d["calendar"]
    assert c["typhoon_days_own"] == c["typhoon_days_pipeline"]
    assert c["work_suspension_config"] == c["work_suspension_pipeline"]


def test_work_suspension_day_labelled_workday_but_flagged(d):
    """2023-08-03 (Taipei work suspension, typhoon Khanun) keeps the DGPA day_type
    'workday'; the pipeline marks it with is_work_suspension_day (and is_typhoon_day)."""
    c = d["calendar"]
    assert c["work_suspension_day_type"]["2023-08-03"] == "workday"
    assert "2023-08-03" in c["work_suspension_pipeline"]
    assert "2023-08-03" in c["typhoon_days_pipeline"]


# ---------------------------------------------------------------- g. splits
def test_splits_whole_days_month_blocks(d):
    s = d["splits"]
    assert s["days_in_multiple_splits"] == 0
    assert s["dates_mismatching_config"] == []
    assert s["unassigned_days"] == 0
    assert not s["config_overlap"]
    assert s["month_blocks"]
    assert s["days_per_split"] == {"learn": 181, "validate": 92, "test": 92}
