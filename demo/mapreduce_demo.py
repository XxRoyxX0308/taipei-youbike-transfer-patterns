"""MapReduce demo: the pipeline's RDD job vs a Spark DataFrame groupBy, on ONE month.

This runs the real map and reduce functions from ``youbike_patterns.analysis.mappers``
(``map_all_jobs`` and ``count_by_key``, the same ones ``ybp analyze`` uses) on one
month of trips. It then computes the same four aggregates with DataFrame ``groupBy``
and compares every key and count. Expected output: 0 mismatched keys per job.

Usage (after ``ybp organize``)::

    python demo/mapreduce_demo.py                  # January 2023
    python demo/mapreduce_demo.py --month 2023-10

Each step prints its wall time. On a 20-core test machine the whole run takes about
1 minute; the full year is in ``ybp analyze``.
"""

from __future__ import annotations

import argparse
import dataclasses
import time

import pandas as pd

from youbike_patterns.analysis.mappers import count_by_key, map_all_jobs, split_by_job
from youbike_patterns.analysis.spark import read_parquet, spark_session
from youbike_patterns.config import load_config
from youbike_patterns.layout import DataLayout

COLUMNS = ["rent_hour", "return_hour", "origin_id", "dest_id", "split", "day_type", "period"]


class Timer:
    def __init__(self) -> None:
        self.start = time.perf_counter()
        self.last = self.start

    def lap(self, what: str) -> float:
        now = time.perf_counter()
        took = now - self.last
        self.last = now
        print(f"  {what:<45} {took:6.1f} s")
        return took


def rdd_results(trips) -> dict[str, pd.DataFrame]:
    """Run the pipeline's multi-output MapReduce and return one frame per job."""
    pairs = split_by_job(count_by_key(trips.rdd, map_all_jobs).collect())
    station_hour = [(sid, hour, dep, arr) for (sid, hour), (dep, arr) in pairs["station_hour"]]
    return {
        "hourly_rentals": pd.DataFrame(pairs["hourly_rentals"], columns=["rent_hour", "n"]),
        "station_hour": pd.DataFrame(
            station_hour, columns=["station_id", "hour", "departures", "arrivals"]
        ),
        "od_pairs": pd.DataFrame(
            [(*k, n) for k, n in pairs["od_pairs"]],
            columns=["split", "day_type", "period", "origin_id", "dest_id", "n"],
        ),
        "daily_destinations": pd.DataFrame(
            [(*k, n) for k, n in pairs["daily_destinations"]],
            columns=["date", "period", "dest_id", "n"],
        ),
    }


def dataframe_results(trips) -> dict[str, pd.DataFrame]:
    """The same four aggregates with DataFrame groupBy (no Python per row)."""
    from pyspark.sql import functions as F

    # The full join below does not match NULL keys, while reduceByKey would merge them.
    # The processed trips have no NULL hours; fail loudly if that ever changes.
    null_hours = trips.where(F.col("rent_hour").isNull() | F.col("return_hour").isNull()).count()
    if null_hours:
        raise ValueError(f"{null_hours} trips have a NULL rent or return hour")
    dep = (
        trips.where(F.col("origin_id").isNotNull())
        .groupBy(F.col("origin_id").alias("station_id"), F.col("rent_hour").alias("hour"))
        .agg(F.count("*").alias("departures"))
    )
    arr = (
        trips.where(F.col("dest_id").isNotNull())
        .groupBy(F.col("dest_id").alias("station_id"), F.col("return_hour").alias("hour"))
        .agg(F.count("*").alias("arrivals"))
    )
    station_hour = dep.join(arr, ["station_id", "hour"], "full").fillna(
        0, ["departures", "arrivals"]
    )
    both = trips.where(F.col("origin_id").isNotNull() & F.col("dest_id").isNotNull())
    return {
        "hourly_rentals": trips.groupBy("rent_hour").agg(F.count("*").alias("n")).toPandas(),
        "station_hour": station_hour.toPandas(),
        "od_pairs": both.groupBy("split", "day_type", "period", "origin_id", "dest_id")
        .agg(F.count("*").alias("n"))
        .toPandas(),
        "daily_destinations": trips.where(F.col("dest_id").isNotNull())
        .groupBy(F.to_date("rent_hour").alias("date"), "period", "dest_id")
        .agg(F.count("*").alias("n"))
        .toPandas(),
    }


def compare(name: str, left: pd.DataFrame, right: pd.DataFrame) -> int:
    """Outer-join on every key column and count keys whose values differ or are missing."""
    values = [c for c in ("n", "departures", "arrivals") if c in left.columns]
    keys = [c for c in left.columns if c not in values]
    left, right = left.copy(), right.copy()
    for frame in (left, right):
        for column in keys:
            if column in ("rent_hour", "hour"):
                frame[column] = pd.to_datetime(frame[column])
            elif column == "date":
                frame[column] = pd.to_datetime(frame[column]).dt.date
            else:
                frame[column] = frame[column].astype(str)
        frame[values] = frame[values].astype("int64")
    merged = left.merge(right, on=keys, how="outer", suffixes=("_rdd", "_df"), indicator=True)
    differ = merged["_merge"] != "both"
    for column in values:
        differ |= merged[f"{column}_rdd"] != merged[f"{column}_df"]
    bad = int(differ.sum())
    total = int(left[values[0]].sum())
    print(
        f"  {name:<20} rdd rows {len(left):>9,}  df rows {len(right):>9,}  "
        f"count {total:>9,}  mismatched keys {bad}"
    )
    return bad


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--config", default=None)
    parser.add_argument("--month", default="2023-01")
    parser.add_argument("--cores", type=int, default=4, help="local Spark cores (default 4)")
    parser.add_argument("--partitions", type=int, default=8, help="shuffle partitions (default 8)")
    args = parser.parse_args()
    config = load_config(args.config)
    # One month is small: fewer cores and partitions mean fewer Python worker
    # processes to start, which is most of the cost on Windows.
    spark_settings = dataclasses.replace(
        config.spark, master=f"local[{args.cores}]", shuffle_partitions=args.partitions
    )
    layout = DataLayout(config.paths)

    timer = Timer()
    print(f"MapReduce demo on {args.month} ({spark_settings.master}, {args.partitions} partitions)")
    with spark_session(spark_settings, app_name="mapreduce-demo") as spark:
        timer.lap("start Spark")
        trips = read_parquet(spark, layout.trips, COLUMNS, equals={"month": args.month}).cache()
        n = trips.count()
        timer.lap(f"load {n:,} trips")
        rdd = rdd_results(trips)
        t_rdd = timer.lap("RDD flatMap + reduceByKey (pipeline mappers)")
        df = dataframe_results(trips)
        t_df = timer.lap("DataFrame groupBy (same 4 aggregates)")
    print("Row-by-row comparison:")
    bad = sum(compare(name, rdd[name], df[name]) for name in rdd)
    print(
        f"RDD {t_rdd:.1f} s vs DataFrame {t_df:.1f} s; "
        f"total {time.perf_counter() - timer.start:.1f} s"
    )
    print("RESULT: 0 mismatched keys" if bad == 0 else f"RESULT: {bad} mismatched keys")
    raise SystemExit(0 if bad == 0 else 1)


if __name__ == "__main__":
    main()
