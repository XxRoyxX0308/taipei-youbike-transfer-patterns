"""Audit (agent C): H4 corridor concentration, recomputed from data/raw by recompute/r_corridors.py.

Teammate claims are taken from `git show main:reports/metrics/h4_corridors.json`.
The recomputation keys pairs by normalised station NAME; the pipeline keys them by
matched station ID and drops unmatched ends, so pair/trip counts differ by a few percent.
"""

from __future__ import annotations

from pathlib import Path

import pytest

pytestmark = pytest.mark.audit

ROOT = Path(__file__).resolve().parents[2]
CLAIMS_TEST = {  # main:reports/metrics/h4_corridors.json, splits.test
    "pairs": 131803,
    "trips": 1501337,
    "gini": 0.8237359187731748,
    "top_shares": {
        "0.001": 0.15145700132615128,
        "0.01": 0.4490370916056821,
        "0.05": 0.6888093745774599,
        "0.1": 0.7838886272702265,
        "0.2": 0.8670132022324102,
    },
    "independent_null_top10": 0.47145540941174435,
    "gravity_null_top10": 0.744015634064837,
    "learn_vs_test_top100_jaccard": 0.6949152542372882,
}
CLAIMS_LEARN_TOP10 = 0.8427116943461077
CLAIMS_VALIDATE_TOP10 = 0.7893096882931018


@pytest.fixture(scope="module")
def r():
    import r_corridors

    return r_corridors.load()


def test_test_split_concentration_matches(r):
    mine = r["variants"]["spec_names_dedup_noDurationFilter"]["test"]
    assert mine["gini"] == pytest.approx(CLAIMS_TEST["gini"], abs=0.005)
    for key, value in CLAIMS_TEST["top_shares"].items():
        assert mine["top_shares"][key] == pytest.approx(value, abs=0.005)


def test_other_splits_top10_match(r):
    v = r["variants"]["spec_names_dedup_noDurationFilter"]
    assert v["learn"]["top_shares"]["0.1"] == pytest.approx(CLAIMS_LEARN_TOP10, abs=0.005)
    assert v["validate"]["top_shares"]["0.1"] == pytest.approx(CLAIMS_VALIDATE_TOP10, abs=0.005)


def test_pair_and_trip_counts_explained_by_station_matching(r):
    names = r["variants"]["names_noDedup_pipelineDurationFilters"]["test"]
    exact = r["variants"]["exactkey_both_ends_matched_noDedup_pipelineFilters"]["test"]
    # Teammate's ID-matched counts lie between exact-key-only matching and keeping every name.
    assert exact["trips"] <= CLAIMS_TEST["trips"] <= names["trips"]
    assert exact["pairs"] <= CLAIMS_TEST["pairs"] <= names["pairs"]
    assert abs(names["trips"] - CLAIMS_TEST["trips"]) / CLAIMS_TEST["trips"] < 0.03


def test_dedup_effect_on_pairs_is_small(r):
    a = r["variants"]["names_dedup_pipelineDurationFilters"]["test"]
    b = r["variants"]["names_noDedup_pipelineDurationFilters"]["test"]
    assert abs(a["trips"] - b["trips"]) / b["trips"] < 0.01
    assert abs(a["top_shares"]["0.1"] - b["top_shares"]["0.1"]) < 0.002


def test_independent_null_value_reproduces(r):
    null = r["null_independent"]["test"]
    assert null["null_top10pct_of_null_nonempty_mean"] == pytest.approx(
        CLAIMS_TEST["independent_null_top10"], abs=0.005
    )


@pytest.mark.xfail(
    strict=True,
    reason=(
        "FINDING H4-1: analysis/corridors.py:228/237 takes each null's top 10% of ITS OWN non-empty cells "
        "(independent null ~471k cells in the pipeline) and compares it with the top 10% of ~132k observed "
        "pairs. At the same NUMBER of top cells (K = 10% of observed pairs) the independent null carries ~25%, "
        "not 47%. Not like-for-like (conservative for the verdict)."
    ),
)
def test_independent_null_compared_at_same_number_of_pairs(r):
    null = r["null_independent"]["test"]
    assert abs(CLAIMS_TEST["independent_null_top10"] - null["null_topK_share_mean"]) < 0.05


def test_observed_exceeds_independent_null_at_equal_pair_count(r):
    """The independent null ignores distance; it is the EASY null. Passing it says little."""
    null = r["null_independent"]["test"]
    assert null["observed_top10pct"] > null["null_topK_share_max"]


def test_gravity_null_rebuild_reproduces_pipeline_value(r):
    g = r["null_gravity"]
    assert g["learn_fit_error"] < 1e-5 and g["test_fit_error"] < 1e-5
    assert g["gravity_mean_trip_km"] == pytest.approx(g["observed_mean_trip_km"], abs=0.05)
    assert g["null_top10pct_of_null_nonempty_mean"] == pytest.approx(
        CLAIMS_TEST["gravity_null_top10"], abs=0.01
    )


def test_observed_exceeds_gravity_null_at_equal_pair_count(r):
    """Main H4 check: observed top 10% of observed pairs vs the share carried by the SAME
    NUMBER of top cells in each gravity-null sample (sizes and distance decay held)."""
    g = r["null_gravity"]
    assert g["observed_top10pct"] > g["null_topK_share_max"]
    # The excess beyond size + distance is modest (about 6 pp), not the 31 pp the independent null suggests.
    assert 0.0 < g["observed_top10pct"] - g["null_topK_share_mean"] < 0.15


def test_unfiltered_pair_lift_is_tiny_count_noise(r):
    lift = r["lift"]["test"]
    assert lift["top20_unfiltered_max_observed"] <= 10
    assert lift["top20_unfiltered_median_expected"] < 0.01


def test_filtered_pair_lift_has_min_support(r):
    lift = r["lift"]["test"]
    rows = lift["top20_filtered_expected_ge5_observed_ge30"]
    assert len(rows) == 20
    assert all(x["observed"] >= 30 and x["expected"] >= 5 for x in rows)


def test_filtered_top_lift_pairs_are_short_hops(r):
    lift = r["lift"]["test"]
    assert lift["top20_filtered_median_km"] < lift["trip_weighted_median_km_sample"]


@pytest.mark.xfail(
    strict=True,
    reason=(
        "FINDING H4-3: corridors ranked by raw volume; no pair lift with minimum support "
        "(main:reports/tables/h4_top_corridors.csv has no lift/expected column)."
    ),
)
def test_corridor_table_reports_lift_or_expected():
    import io
    import subprocess

    import pandas as pd

    try:
        text = subprocess.run(
            ["git", "show", "main:reports/tables/h4_top_corridors.csv"],
            cwd=ROOT,
            capture_output=True,
            check=True,
        ).stdout.decode("utf-8")
    except (OSError, subprocess.CalledProcessError):
        pytest.skip("main:reports/tables/h4_top_corridors.csv not available")
    columns = {c.lower() for c in pd.read_csv(io.StringIO(text), nrows=1).columns}
    assert any("lift" in c or "expected" in c for c in columns)


def test_top100_jaccard_close_to_claim(r):
    mine = r["stability"]["learn_vs_test_top100_jaccard"]
    assert mine == pytest.approx(CLAIMS_TEST["learn_vs_test_top100_jaccard"], abs=0.05)
