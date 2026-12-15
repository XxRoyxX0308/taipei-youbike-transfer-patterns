"""Entry point for stages 3-4: join trips, stations, weather and calendar; store Parquet.

Outputs (``data/processed``):

* ``hours.parquet``     one row per hour: weather, rain flags, day type, split, period
* ``stations.parquet``  station attributes, name tags, 2023 trip-end volumes
* ``trips/``            one row per trip with rent-hour context, partitioned by month

Master table v2 adds, from the committed research files (see ``local_context``): the
zoning label of both ends and the local rain at the origin's nearest gauge.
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
from youbike_patterns.organize.hours import build_hours
from youbike_patterns.organize.local_context import (
    add_local_context,
    landuse_series,
    local_rain_table,
    read_gauge_readings,
    read_landuse_labels,
    read_station_gauges,
    used_gauges,
)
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
]

# Master table v2: added after the original columns, which stay unchanged.
LOCAL_CONTEXT_COLUMNS = [
    "origin_landuse",
    "dest_landuse",
    "origin_gauge_id",
    "rain_local_mm",
    "is_rainy_local",
    "is_dry_local",
]


def organize(config: Config) -> None:
    layout = DataLayout(config.paths)

    hours = build_hours(
        read_parquet(layout.interim_weather), read_parquet(layout.interim_calendar), config
    )
    write_parquet(hours, layout.hours)
    logger.info(
        "Hours: %d (rainy %d, dry %d) by split %s",
        len(hours),
        int(hours["is_rainy"].sum()),
        int(hours["is_dry"].sum()),
        hours["split"].value_counts().to_dict(),
    )

    stations = read_parquet(layout.interim_stations)
    context = hours[HOUR_CONTEXT_COLUMNS].rename(columns={"hour_start": "rent_hour"})
    labels = landuse_series(read_landuse_labels(layout.landuse_labels))
    gauges = read_station_gauges(layout.station_gauges)
    local_rain = local_rain_table(
        read_gauge_readings(layout.gauge_precipitation, hours["hour_start"]),
        used_gauges(gauges),
        reference=config.weather_source.station_id,
        rain_threshold_mm=config.weather.rain_threshold_mm,
        dry_buffer_hours=config.weather.dry_buffer_hours,
    )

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
        trips = trips[TRIP_COLUMNS].astype(
            {"split": "category", "day_type": "category", "period": "category"}
        )
        trips = add_local_context(trips, labels, gauges, local_rain)[
            TRIP_COLUMNS + LOCAL_CONTEXT_COLUMNS
        ]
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
