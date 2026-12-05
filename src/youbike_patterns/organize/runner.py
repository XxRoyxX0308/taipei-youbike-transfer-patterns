"""Entry point for stages 3-4: join trips, stations, weather and calendar; store Parquet.

Outputs (``data/processed``):

* ``hours.parquet``     one row per hour: weather, rain flags, day type, split, period,
                        typhoon and work-suspension flags
* ``stations.parquet``  station attributes, name tags, 2023 trip-end volumes
* ``trips/``            one row per trip with rent-hour context, partitioned by month
"""

from __future__ import annotations

import logging
import shutil
from collections import Counter

import pandas as pd
import pyarrow.dataset as ds

from youbike_patterns.config import Config
from youbike_patterns.io import read_parquet, write_parquet
from youbike_patterns.layout import DataLayout
from youbike_patterns.organize.disruptions import (
    load_typhoon_warnings,
    load_work_suspension_days,
    typhoon_days,
)
from youbike_patterns.organize.hours import build_hours
from youbike_patterns.organize.stations import build_station_dimension

logger = logging.getLogger(__name__)

HOUR_CONTEXT_COLUMNS = [
    "hour_start",
    "split",
    "day_type",
    "period",
    "hour_of_day",
    "precipitation_mm",
    "is_rainy",
    "is_dry",
]

TRIP_COLUMNS = [
    "rent_hour",
    "return_hour",
    "duration_s",
    "origin_id",
    "dest_id",
    "origin_name",
    "dest_name",
    "split",
    "day_type",
    "period",
    "hour_of_day",
    "precipitation_mm",
    "is_rainy",
    "is_dry",
    "origin_district",
    "dest_district",
]


def organize(config: Config) -> None:
    layout = DataLayout(config.paths)

    hours = build_hours(
        read_parquet(layout.interim_weather),
        read_parquet(layout.interim_calendar),
        config,
        typhoon_days=typhoon_days(load_typhoon_warnings(config.disruptions.typhoon_warnings)),
        work_suspension_days=load_work_suspension_days(config.disruptions.work_suspensions),
    )
    write_parquet(hours, layout.hours)
    logger.info(
        "Hours: %d (rainy %d, dry %d) by split %s; typhoon days %d, work-suspension days %d",
        len(hours),
        int(hours["is_rainy"].sum()),
        int(hours["is_dry"].sum()),
        hours["split"].value_counts().to_dict(),
        hours.loc[hours["is_typhoon_day"], "date"].nunique(),
        hours.loc[hours["is_work_suspension_day"], "date"].nunique(),
    )

    stations = read_parquet(layout.interim_stations)
    district = dict(zip(stations["station_id"], stations["district"], strict=True))
    context = hours[HOUR_CONTEXT_COLUMNS].rename(columns={"hour_start": "rent_hour"})

    if layout.trips.exists():
        shutil.rmtree(layout.trips)
    departures: Counter[str] = Counter()
    arrivals: Counter[str] = Counter()
    dataset = ds.dataset(layout.interim_trips, format="parquet", partitioning="hive")
    months = sorted(dataset.to_table(columns=["month"])["month"].unique().to_pylist())
    total = 0
    for month in months:
        trips = dataset.to_table(filter=ds.field("month") == month).to_pandas()
        trips = trips.drop(columns=["month", "return_hour_reported"])
        trips = trips.merge(context, on="rent_hour", how="left", validate="many_to_one")
        if trips["split"].isna().any():
            raise ValueError(f"{month}: some rent hours are missing from the hour table")
        trips["origin_district"] = trips["origin_id"].map(district)
        trips["dest_district"] = trips["dest_id"].map(district)
        trips = trips[TRIP_COLUMNS].astype(
            {"split": "category", "day_type": "category", "period": "category"}
        )
        write_parquet(trips, layout.trips_partition(month))
        departures.update(trips["origin_id"].value_counts().to_dict())
        arrivals.update(trips["dest_id"].value_counts().to_dict())
        total += len(trips)
        logger.info("%s: %d trips", month, len(trips))

    trip_ends = (
        pd.DataFrame({"departures": pd.Series(departures), "arrivals": pd.Series(arrivals)})
        .rename_axis("station_id")
        .reset_index()
    )
    dimension = build_station_dimension(stations, trip_ends, config.station_types.name_keywords)
    write_parquet(dimension, layout.stations)
    logger.info(
        "Organised %d trips; %d of %d listed stations were used in %d",
        total,
        int(dimension["used_in_2023"].sum()),
        len(dimension),
        config.year,
    )
