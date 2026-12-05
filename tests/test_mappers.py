from __future__ import annotations

import subprocess
import sys
from datetime import datetime

import pytest
from pyspark.sql import Row

from youbike_patterns.analysis.mappers import (
    JOBS,
    add_counts,
    count_by_key,
    count_locally,
    map_all_jobs,
    map_daily_destination,
    map_hourly_rental,
    map_od_pair,
    map_station_hour,
    split_by_job,
)

# pyspark Rows (unlike namedtuples defined here) can be unpickled by Spark's workers.
Trip = Row("rent_hour", "return_hour", "origin_id", "dest_id", "split", "day_type", "period")
H8, H9 = datetime(2023, 3, 1, 8), datetime(2023, 3, 1, 9)
TRIPS = [
    Trip(H8, H8, "A", "B", "learn", "workday", "am_peak"),
    Trip(H8, H9, "A", "B", "learn", "workday", "am_peak"),
    Trip(H8, H8, "A", "C", "learn", "workday", "am_peak"),
    Trip(H9, H9, "B", None, "learn", "workday", "am_peak"),
]


def test_add_counts_handles_scalars_and_tuples() -> None:
    assert add_counts(2, 3) == 5
    assert add_counts((1, 0), (0, 1)) == (1, 1)


def test_hourly_rentals() -> None:
    assert count_locally(TRIPS, map_hourly_rental) == {H8: 3, H9: 1}


def test_station_hour_counts_departures_and_arrivals() -> None:
    counts = count_locally(TRIPS, map_station_hour)
    assert counts[("A", H8)] == (3, 0)
    assert counts[("B", H8)] == (0, 1)
    assert counts[("B", H9)] == (1, 1)  # one departure, one arrival
    assert ("None", H9) not in counts


def test_od_pairs_skip_unmatched_stations() -> None:
    counts = count_locally(TRIPS, map_od_pair)
    assert counts == {
        ("learn", "workday", "am_peak", "A", "B"): 2,
        ("learn", "workday", "am_peak", "A", "C"): 1,
    }


def test_daily_destinations() -> None:
    counts = count_locally(TRIPS, map_daily_destination)
    assert counts[(H8.date(), "am_peak", "B")] == 2


def test_multi_output_pass_equals_separate_jobs() -> None:
    combined = split_by_job(count_locally(TRIPS, map_all_jobs).items())
    for name, mapper in JOBS.items():
        assert dict(combined[name]) == count_locally(TRIPS, mapper)


@pytest.mark.spark
def test_spark_mapreduce_matches_reference(spark) -> None:
    rdd = spark.sparkContext.parallelize(TRIPS, numSlices=2)
    assert dict(count_by_key(rdd, map_all_jobs).collect()) == count_locally(TRIPS, map_all_jobs)


def test_worker_import_is_lightweight() -> None:
    """Spark workers import the mapper module; heavy imports there make them time out."""
    heavy = ("pandas", "numpy", "pyarrow", "pyspark", "sklearn", "scipy")
    script = (
        "import sys, youbike_patterns.analysis.mappers; "
        f"print(','.join(m for m in {heavy!r} if m in sys.modules))"
    )
    result = subprocess.run(
        [sys.executable, "-c", script], capture_output=True, text=True, check=True
    )
    assert result.stdout.strip() == ""
