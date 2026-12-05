"""Station dimension enriched with name-based tags.

Tags such as ``campus`` or ``mrt`` come from keywords in the station name. They are
deliberately independent of ridership, so they can be used to check whether the
ridership-based station types (H1) line up with what the stations actually are.
"""

from __future__ import annotations

import re

import pandas as pd


def tag_station_names(names: pd.Series, keywords: dict[str, tuple[str, ...]]) -> pd.DataFrame:
    """One boolean ``tag_<name>`` column per keyword group."""
    tags = {}
    for tag, words in keywords.items():
        pattern = "|".join(re.escape(word) for word in words)
        tags[f"tag_{tag}"] = names.str.contains(pattern, regex=True, na=False)
    return pd.DataFrame(tags, index=names.index)


def build_station_dimension(
    stations: pd.DataFrame, trip_ends: pd.DataFrame, keywords: dict[str, tuple[str, ...]]
) -> pd.DataFrame:
    """Join station attributes, name tags and trip-end volumes.

    Args:
        stations: Cleansed station list.
        trip_ends: ``station_id``, ``departures``, ``arrivals`` over the whole year.
        keywords: Tag name -> name keywords (from the configuration).
    """
    dimension = stations.merge(trip_ends, on="station_id", how="left")
    dimension[["departures", "arrivals"]] = (
        dimension[["departures", "arrivals"]].fillna(0).astype("int64")
    )
    dimension["used_in_2023"] = (dimension["departures"] + dimension["arrivals"]) > 0
    return pd.concat([dimension, tag_station_names(dimension["name"], keywords)], axis=1)
