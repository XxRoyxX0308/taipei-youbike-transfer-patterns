"""Canonical file locations for every pipeline stage.

All stages read and write through this class, so file names are defined exactly once.

Layout::

    data/
      manifest.json                 provenance of raw files (tracked in Git)
      raw/                          untouched downloads
      interim/                      cleansed, typed tables (Parquet)
      processed/                    analysis-ready joined tables and Spark counts
    reports/
      figures/ tables/ metrics/
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from youbike_patterns.config import Paths


@dataclass(frozen=True)
class DataLayout:
    paths: Paths

    # ----- raw ------------------------------------------------------------------------
    def raw_trips(self, month: str) -> Path:
        return self.paths.raw / "trips" / f"youbike_transfer_{month}.csv"

    @property
    def raw_stations_taipei(self) -> Path:
        return self.paths.raw / "stations" / "youbike2_taipei.json"

    @property
    def raw_stations_new_taipei(self) -> Path:
        return self.paths.raw / "stations" / "youbike2_new_taipei.json"

    def raw_weather(self, station_id: str, month: str) -> Path:
        return self.paths.raw / "weather" / f"cwa_{station_id}_{month}.json"

    @property
    def raw_calendar(self) -> Path:
        return self.paths.raw / "calendar" / "dgpa_office_calendar_2023.csv"

    # ----- interim --------------------------------------------------------------------
    @property
    def interim_trips(self) -> Path:
        """Directory of cleansed trips, Hive-partitioned by rent month.

        A raw file may contain a few rentals from a neighbouring month, so each
        partition holds one file per source file: ``month=YYYY-MM/from-YYYY-MM.parquet``.
        """
        return self.paths.interim / "trips"

    def interim_trips_file(self, month: str, source_month: str) -> Path:
        return self.interim_trips / f"month={month}" / f"from-{source_month}.parquet"

    @property
    def interim_stations(self) -> Path:
        return self.paths.interim / "stations.parquet"

    @property
    def interim_weather(self) -> Path:
        return self.paths.interim / "weather_hourly.parquet"

    @property
    def interim_calendar(self) -> Path:
        return self.paths.interim / "calendar.parquet"

    @property
    def station_name_map(self) -> Path:
        return self.paths.interim / "station_name_map.csv"

    @property
    def cleansing_report(self) -> Path:
        return self.paths.interim / "cleansing_report.json"

    # ----- processed ------------------------------------------------------------------
    @property
    def trips(self) -> Path:
        """Analysis-ready trips, partitioned as ``month=YYYY-MM/part-0.parquet``."""
        return self.paths.processed / "trips"

    def trips_partition(self, month: str) -> Path:
        return self.trips / f"month={month}" / "part-0.parquet"

    @property
    def stations(self) -> Path:
        return self.paths.processed / "stations.parquet"

    @property
    def hours(self) -> Path:
        """One row per hour of the year with weather, calendar and split labels."""
        return self.paths.processed / "hours.parquet"

    def counts(self, name: str) -> Path:
        return self.paths.processed / "counts" / f"{name}.parquet"

    @property
    def station_types(self) -> Path:
        return self.paths.processed / "station_types.parquet"

    # ----- committed research inputs (H2 v2 labels, nearest rain gauges) --------------
    @property
    def landuse_labels(self) -> Path:
        """Zoning labels per Taipei City station, frozen in the H2 v2 pre-registration."""
        return self.paths.root / "research" / "h2_landuse" / "station_landuse_labels.csv"

    @property
    def station_gauges(self) -> Path:
        """Nearest CWA rain gauge of each typed station."""
        return self.paths.root / "research" / "rain_gauges" / "station_to_gauge.csv"

    @property
    def gauge_precipitation(self) -> Path:
        """Hourly 2023 precipitation of the candidate gauges, from CODiS."""
        return self.paths.root / "research" / "rain_gauges" / "codis_hourly_precip_2023.csv"

    # ----- reports --------------------------------------------------------------------
    def metrics(self, name: str) -> Path:
        return self.paths.metrics / f"{name}.json"

    def table(self, name: str) -> Path:
        return self.paths.tables / f"{name}.csv"

    def figure(self, name: str) -> Path:
        return self.paths.figures / f"{name}.png"

    @property
    def findings(self) -> Path:
        return self.paths.reports / "FINDINGS.md"
