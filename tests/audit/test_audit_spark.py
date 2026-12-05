"""Audit (agent E): the Spark MapReduce step, recomputed by recompute/r_spark.py.

The pipeline's RDD counts from run 1 are compared row by row with a Spark DataFrame
groupBy and a pandas groupby over the same processed trips. These tests only read
audit/recomputed/r_spark.json; they never start Spark. Run the script first:

    .venv/Scripts/python tests/audit/recompute/r_spark.py --force
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

pytestmark = pytest.mark.audit

OUT = Path(__file__).resolve().parents[2] / "audit" / "recomputed" / "r_spark.json"
AGGS = ["hourly_rentals", "station_hour", "od_pairs", "daily_destinations"]
PAIRS = ["rdd_vs_df", "rdd_vs_pandas", "df_vs_pandas"]


@pytest.fixture(scope="module")
def r() -> dict:
    if not OUT.exists():
        pytest.skip("audit/recomputed/r_spark.json missing; run recompute/r_spark.py")
    return json.loads(OUT.read_text(encoding="utf-8"))


@pytest.mark.parametrize("agg", AGGS)
@pytest.mark.parametrize("pair", PAIRS)
def test_rows_identical(r: dict, agg: str, pair: str) -> None:
    c = r["comparisons"][agg][pair]
    assert c["rows_a"] == c["rows_b"]
    assert c["mismatched_keys"] == 0, c.get("examples")
    assert c["dup_keys_a"] == 0 and c["dup_keys_b"] == 0
    assert c["sums_a"] == c["sums_b"]


def test_all_trips_counted(r: dict) -> None:
    n = r["pandas_meta"]["trips"]
    assert r["df_meta"]["trips"] == n
    assert r["comparisons"]["hourly_rentals"]["rdd_vs_pandas"]["sums_a"]["rentals"] == n


def test_hourly_grid_drops_nothing(r: dict) -> None:
    # The pipeline right-joins rentals to the 8760-hour grid: rentals outside it would vanish.
    f = r["pandas_hour_fill"]
    assert f["grid_hours"] == 8760
    assert f["rent_hours_outside_grid"] == 0 and f["rentals_outside_grid"] == 0


def test_station_hour_balances(r: dict) -> None:
    m = r["pandas_meta"]
    s = r["comparisons"]["station_hour"]["rdd_vs_pandas"]["sums_a"]
    assert s["departures"] == m["trips"] - m["null_origin"]
    assert s["arrivals"] == m["trips"] - m["null_dest"]


def test_mini_rdd_matches(r: dict) -> None:
    mini = r["mini_rdd"]
    assert mini["df_vs_pandas"]["mismatched_keys"] == 0
    if not mini.get("rdd_ok"):
        pytest.xfail(f"own RDD job failed on this machine: {mini.get('rdd_error', '')[:200]}")
    assert mini["rdd_vs_df"]["mismatched_keys"] == 0
    assert mini["rdd_vs_pandas"]["mismatched_keys"] == 0


def test_timings_recorded(r: dict) -> None:
    t = r["pipeline_rdd_timing"]
    assert t["rdd_job_s"] == 1915.0  # 04:56:49 -> 05:28:44
    assert r["df_meta"]["total_s"] > 0
    assert "java" in r["versions"] and r["versions"]["pyspark"]
