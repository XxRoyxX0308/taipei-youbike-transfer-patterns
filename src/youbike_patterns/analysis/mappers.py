"""Map and reduce functions for the Spark MapReduce counting jobs.

Spark pickles these functions by reference, so every Python worker imports this module
before it processes its first record. The module therefore depends on the standard
library only: on Windows each worker is a fresh process, and Spark aborts the job if a
worker takes longer than ten seconds to start (importing pandas alone can take several
seconds on a busy machine). ``tests/test_mappers.py`` guards this.

The jobs (see :mod:`youbike_patterns.analysis.mapreduce`):

* ``hourly_rentals``: key ``rent_hour`` -> rentals
* ``station_hour``: key ``(station_id, hour)`` -> ``(departures, arrivals)``
* ``od_pairs``: key ``(split, day_type, period, origin_id, dest_id)`` -> trips
* ``daily_destinations``: key ``(rent date, period, dest_id)`` -> trips
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable, Hashable, Iterable, Iterator
from datetime import datetime
from operator import add
from typing import Any

Mapper = Callable[[Any], Iterable[tuple[Hashable, Any]]]

# ---- mappers ------------------------------------------------------------------------
# Plain module-level functions (not lambdas), so they are unit-testable without Spark.


def map_hourly_rental(trip: Any) -> Iterator[tuple[datetime, int]]:
    yield trip.rent_hour, 1


def map_station_hour(trip: Any) -> Iterator[tuple[tuple[str, datetime], tuple[int, int]]]:
    """A departure at the origin (rent hour) and an arrival at the destination
    (return hour); values are ``(departures, arrivals)`` pairs."""
    if trip.origin_id is not None:
        yield (trip.origin_id, trip.rent_hour), (1, 0)
    if trip.dest_id is not None:
        yield (trip.dest_id, trip.return_hour), (0, 1)


def map_od_pair(trip: Any) -> Iterator[tuple[tuple[str, str, str, str, str], int]]:
    if trip.origin_id is not None and trip.dest_id is not None:
        yield (trip.split, trip.day_type, trip.period, trip.origin_id, trip.dest_id), 1


def map_daily_destination(trip: Any) -> Iterator[tuple[tuple[Any, str, str], int]]:
    if trip.dest_id is not None:
        yield (trip.rent_hour.date(), trip.period, trip.dest_id), 1


JOBS: dict[str, Mapper] = {
    "hourly_rentals": map_hourly_rental,
    "station_hour": map_station_hour,
    "od_pairs": map_od_pair,
    "daily_destinations": map_daily_destination,
}


def map_all_jobs(trip: Any) -> Iterator[tuple[tuple[str, Hashable], Any]]:
    """The shared map phase: every job's pairs, keyed by ``(job name, key)``."""
    for name, mapper in JOBS.items():
        for key, value in mapper(trip):
            yield (name, key), value


# ---- reducer ------------------------------------------------------------------------


def add_counts(left: Any, right: Any) -> Any:
    """Add scalar counts, or add tuples of counts element-wise."""
    if isinstance(left, tuple):
        return tuple(map(add, left, right))
    return left + right


# ---- composition --------------------------------------------------------------------


def count_by_key(rdd: Any, mapper: Mapper) -> Any:
    """Spark: map every record to ``(key, count)`` pairs and reduce them per key."""
    return rdd.flatMap(mapper).reduceByKey(add_counts)


def count_locally(records: Iterable[Any], mapper: Mapper) -> dict[Hashable, Any]:
    """Pure-Python reference implementation of :func:`count_by_key` (used in tests)."""
    counts: dict[Hashable, Any] = {}
    for record in records:
        for key, value in mapper(record):
            counts[key] = add_counts(counts[key], value) if key in counts else value
    return counts


def split_by_job(pairs: Iterable[tuple[tuple[str, Hashable], Any]]) -> dict[str, list]:
    """Separate the multi-output result into one ``[(key, value), ...]`` list per job."""
    results: dict[str, list] = defaultdict(list)
    for (name, key), value in pairs:
        results[name].append((key, value))
    return {name: results.get(name, []) for name in JOBS}
