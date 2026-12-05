"""Spark MapReduce counting jobs: the driver.

Each job is a classic map -> reduceByKey: the mapper emits ``(key, count)`` pairs and
the reducer adds them. The jobs produce the aggregate tables every later analysis
builds on:

* ``hourly_rentals``: key ``rent_hour`` -> rentals
* ``station_hour``: key ``(station_id, hour)`` -> ``(departures, arrivals)``
* ``od_pairs``: key ``(split, day_type, period, origin_id, dest_id)`` -> trips
* ``daily_destinations``: key ``(rent date, period, dest_id)`` -> trips

The four jobs share one pass over the data (a multi-output MapReduce): a single map
phase emits every job's pairs with the job name prepended to the key, and one
``reduceByKey`` aggregates them all. This reads and deserialises each trip once
instead of four times. The map and reduce functions live in
:mod:`youbike_patterns.analysis.mappers`, which Spark's Python workers import.

Results are small, so they are collected to the driver and written with pyarrow
(this also avoids Hadoop's ``winutils`` requirement for Spark writes on Windows).
"""

from __future__ import annotations

import logging
from typing import Any

import pandas as pd

from youbike_patterns.analysis.mappers import count_by_key, map_all_jobs, split_by_job
from youbike_patterns.analysis.spark import read_parquet as read_spark_parquet
from youbike_patterns.config import Config
from youbike_patterns.io import read_parquet, write_parquet
from youbike_patterns.layout import DataLayout

logger = logging.getLogger(__name__)

TRIP_COLUMNS = ["rent_hour", "return_hour", "origin_id", "dest_id", "split", "day_type", "period"]

# ---- driver -------------------------------------------------------------------------


def run_counts(config: Config, spark: Any) -> None:
    layout = DataLayout(config.paths)
    trips = read_spark_parquet(spark, layout.trips, TRIP_COLUMNS)
    logger.info("MapReduce input: %d trips", trips.count())
    results = split_by_job(count_by_key(trips.rdd, map_all_jobs).collect())

    hours = read_parquet(layout.hours, columns=["hour_start"])
    hourly = (
        pd.DataFrame(results["hourly_rentals"], columns=["hour_start", "rentals"])
        .astype({"hour_start": "datetime64[us]"})
        .merge(hours, on="hour_start", how="right")
        .fillna({"rentals": 0})
        .astype({"rentals": "int64"})
        .sort_values("hour_start", ignore_index=True)
    )
    write_parquet(hourly, layout.counts("hourly_rentals"))
    logger.info("hourly_rentals: %d hours, %d rentals", len(hourly), hourly["rentals"].sum())

    station_hour = (
        pd.DataFrame(
            [(sid, hour, dep, arr) for (sid, hour), (dep, arr) in results["station_hour"]],
            columns=["station_id", "hour_start", "departures", "arrivals"],
        )
        .astype({"hour_start": "datetime64[us]", "departures": "int32", "arrivals": "int32"})
        .sort_values(["station_id", "hour_start"], ignore_index=True)
    )
    write_parquet(station_hour, layout.counts("station_hour"))
    logger.info("station_hour: %d station-hours", len(station_hour))

    od_pairs = pd.DataFrame(
        [(*key, n) for key, n in results["od_pairs"]],
        columns=["split", "day_type", "period", "origin_id", "dest_id", "trips"],
    ).astype({"trips": "int32"})
    write_parquet(od_pairs, layout.counts("od_pairs"))
    logger.info("od_pairs: %d split/day-type/period/pair rows", len(od_pairs))

    daily = (
        pd.DataFrame(
            [(*key, n) for key, n in results["daily_destinations"]],
            columns=["date", "period", "dest_id", "trips"],
        )
        .astype({"date": "datetime64[us]", "trips": "int32"})
        .sort_values(["date", "period", "dest_id"], ignore_index=True)
    )
    write_parquet(daily, layout.counts("daily_destinations"))
    logger.info("daily_destinations: %d date/period/destination rows", len(daily))
