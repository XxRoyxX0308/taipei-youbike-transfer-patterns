"""Entry point for stage 2: raw files -> typed, cleansed tables in ``data/interim``."""

from __future__ import annotations

import logging
import shutil
from collections import Counter

import pandas as pd

from youbike_patterns.cleanse.calendar import parse_office_calendar
from youbike_patterns.cleanse.station_names import (
    MATCH_NONE,
    StationMatch,
    StationMatcher,
    load_aliases,
)
from youbike_patterns.cleanse.stations import build_station_table
from youbike_patterns.cleanse.trips import cleanse_trips, read_raw_trips
from youbike_patterns.cleanse.weather import parse_weather_files
from youbike_patterns.config import Config
from youbike_patterns.io import write_csv, write_json, write_parquet
from youbike_patterns.layout import DataLayout

logger = logging.getLogger(__name__)


def cleanse(config: Config) -> None:
    layout = DataLayout(config.paths)

    stations = build_station_table(layout.raw_stations_taipei, layout.raw_stations_new_taipei)
    write_parquet(stations, layout.interim_stations)
    logger.info("Stations: %d (%s)", len(stations), stations["city"].value_counts().to_dict())

    weather_files = [
        layout.raw_weather(config.weather_source.station_id, f"{config.year}-{m:02d}")
        for m in range(1, 13)
    ]
    weather = parse_weather_files(weather_files, config.year)
    write_parquet(weather, layout.interim_weather)
    logger.info("Weather: %d hours, %d missing", len(weather), int(weather["is_missing"].sum()))

    calendar = parse_office_calendar(layout.raw_calendar)
    write_parquet(calendar, layout.interim_calendar)
    logger.info("Calendar: %d days, %d days off", len(calendar), int(calendar["is_day_off"].sum()))

    matcher = StationMatcher(
        stations,
        aliases=load_aliases(config.cleansing.station_aliases),
        fuzzy_cutoff=config.cleansing.fuzzy_match_cutoff,
    )
    _cleanse_all_trips(config, layout, matcher)


def _cleanse_all_trips(config: Config, layout: DataLayout, matcher: StationMatcher) -> None:
    if layout.interim_trips.exists():
        shutil.rmtree(layout.interim_trips)

    matches: dict[str, StationMatch] = {}
    origin_volume: Counter[str] = Counter()
    dest_volume: Counter[str] = Counter()
    file_reports = []
    # Trips with an unmatched end are skipped by every station-level MapReduce job
    # (analysis/mappers.py), so the report must say how many there are.
    unmatched_trips: Counter[str] = Counter()

    for source_month in config.trips.months:
        raw_path = layout.raw_trips(source_month)
        raw = read_raw_trips(raw_path)
        trips, report = cleanse_trips(raw, config.cleansing, config.year, raw_path.name)
        del raw

        for name in pd.unique(pd.concat([trips["origin_name"], trips["dest_name"]])):
            if name not in matches:
                matches[name] = matcher.match(name)
        station_ids = {name: match.station_id for name, match in matches.items()}
        trips["origin_id"] = trips["origin_name"].map(station_ids)
        trips["dest_id"] = trips["dest_name"].map(station_ids)
        origin_volume.update(trips["origin_name"].value_counts().to_dict())
        dest_volume.update(trips["dest_name"].value_counts().to_dict())
        no_origin, no_dest = trips["origin_id"].isna(), trips["dest_id"].isna()
        unmatched_trips.update(
            {
                "origin": int(no_origin.sum()),
                "destination": int(no_dest.sum()),
                "either_end": int((no_origin | no_dest).sum()),
            }
        )

        for month, part in trips.groupby(trips["rent_hour"].dt.strftime("%Y-%m"), sort=True):
            write_parquet(
                part.reset_index(drop=True), layout.interim_trips_file(month, source_month)
            )
        file_reports.append(report.as_dict())
        logger.info(
            "%s: %d read, %d kept, dropped %s",
            raw_path.name,
            report.rows_read,
            report.rows_kept,
            {k: v for k, v in report.dropped.items() if v},
        )

    name_map = _name_map_table(matches, origin_volume, dest_volume)
    write_csv(name_map, layout.station_name_map)
    summary = _summarise(file_reports, name_map, unmatched_trips)
    write_json(summary, layout.cleansing_report)
    matching = summary["station_matching"]
    logger.info(
        "Trips kept: %d of %d; trip ends matched to a station: %.2f%%; "
        "both ends matched: %.2f%% (%d trips with an unmatched end are left out of "
        "station-level analyses)",
        summary["totals"]["rows_kept"],
        summary["totals"]["rows_read"],
        100 * matching["trip_end_match_rate"],
        100 * matching["both_ends_match_rate"],
        matching["unmatched_trips"]["either_end"],
    )


def _name_map_table(
    matches: dict[str, StationMatch], origin_volume: Counter[str], dest_volume: Counter[str]
) -> pd.DataFrame:
    table = pd.DataFrame([vars(match) for match in matches.values()])
    table["origin_trips"] = table["raw_name"].map(origin_volume).fillna(0).astype(int)
    table["dest_trips"] = table["raw_name"].map(dest_volume).fillna(0).astype(int)
    table["trip_ends"] = table["origin_trips"] + table["dest_trips"]
    return table.sort_values("trip_ends", ascending=False).reset_index(drop=True)


def _summarise(
    file_reports: list[dict], name_map: pd.DataFrame, unmatched_trips: Counter[str]
) -> dict:
    dropped: Counter[str] = Counter()
    for report in file_reports:
        dropped.update(report["dropped"])
    total_ends = int(name_map["trip_ends"].sum())
    by_method = name_map.groupby("method")["trip_ends"].sum()
    rows_kept = sum(r["rows_kept"] for r in file_reports)
    return {
        "totals": {
            "rows_read": sum(r["rows_read"] for r in file_reports),
            "rows_kept": rows_kept,
            "dropped": dict(dropped),
        },
        "station_matching": {
            "distinct_names": len(name_map),
            "names_by_method": name_map["method"].value_counts().to_dict(),
            "trip_ends_by_method": {k: int(v) for k, v in by_method.items()},
            "trip_end_match_rate": round(
                1 - int(by_method.get(MATCH_NONE, 0)) / total_ends if total_ends else 0.0, 6
            ),
            "ambiguous_names": int(name_map["ambiguous"].sum()),
            "both_ends_match_rate": round(
                1 - unmatched_trips["either_end"] / rows_kept if rows_kept else 0.0, 6
            ),
            "unmatched_trips": {
                key: unmatched_trips[key] for key in ("origin", "destination", "either_end")
            },
        },
        "files": file_reports,
    }
