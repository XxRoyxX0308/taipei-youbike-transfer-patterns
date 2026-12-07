"""Typed access to ``configs/pipeline.toml``.

The configuration file is the single place where data sources, split boundaries and
every analysis threshold are defined. This module turns it into frozen dataclasses so
the rest of the code base never deals with raw dictionaries.
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass
from datetime import date
from itertools import pairwise
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG_PATH = PROJECT_ROOT / "configs" / "pipeline.toml"

SPLIT_NAMES: tuple[str, ...] = ("learn", "validate", "test")


@dataclass(frozen=True)
class Paths:
    root: Path
    raw: Path
    interim: Path
    processed: Path
    reports: Path
    manifest: Path

    @property
    def figures(self) -> Path:
        return self.reports / "figures"

    @property
    def tables(self) -> Path:
        return self.reports / "tables"

    @property
    def maps(self) -> Path:
        return self.reports / "maps"

    @property
    def metrics(self) -> Path:
        return self.reports / "metrics"


@dataclass(frozen=True)
class SourceInfo:
    """Provenance shared by every source: what it is and under which licence."""

    key: str
    title: str
    license: str
    license_url: str
    catalogue_url: str
    publisher: str = ""


@dataclass(frozen=True)
class TripSource(SourceInfo):
    download_url_template: str = ""
    dataset_id: str = ""
    resources: tuple[tuple[str, str], ...] = ()

    def download_url(self, month: str) -> str:
        resource_id = dict(self.resources)[month]
        return self.download_url_template.format(
            dataset_id=self.dataset_id, resource_id=resource_id
        )

    @property
    def months(self) -> tuple[str, ...]:
        return tuple(month for month, _ in self.resources)


@dataclass(frozen=True)
class StationSource(SourceInfo):
    taipei_url: str = ""
    new_taipei_url: str = ""
    new_taipei_page_size: int = 1000


@dataclass(frozen=True)
class WeatherSource(SourceInfo):
    endpoint: str = ""
    station_id: str = ""
    station_type: str = ""
    request_pause_seconds: float = 1.0


@dataclass(frozen=True)
class CalendarSource(SourceInfo):
    url: str = ""


@dataclass(frozen=True)
class HttpSettings:
    timeout_seconds: float
    max_retries: int
    backoff_factor: float
    max_parallel_downloads: int
    user_agent: str


@dataclass(frozen=True)
class CleansingSettings:
    min_same_station_duration_seconds: int
    min_duration_seconds: int
    max_duration_hours: float
    assumed_rent_minute: float
    fuzzy_match_cutoff: float
    station_aliases: Path


@dataclass(frozen=True)
class WeatherSettings:
    rain_threshold_mm: float
    dry_buffer_hours: int


@dataclass(frozen=True)
class DisruptionSettings:
    """Curated lists of typhoon warnings and work-suspension days (``configs/``)."""

    typhoon_warnings: Path
    work_suspensions: Path


@dataclass(frozen=True)
class Split:
    name: str
    start: date
    end: date  # inclusive

    def contains(self, day: date) -> bool:
        return self.start <= day <= self.end


@dataclass(frozen=True)
class DaySplitSettings:
    """Whole-day learn/validate/test split used only as a stability check."""

    fractions: tuple[float, ...]  # learn, validate, test


@dataclass(frozen=True)
class Periods:
    am_peak: tuple[int, int]
    pm_peak: tuple[int, int]
    service_hours: tuple[int, int]


@dataclass(frozen=True)
class SparkSettings:
    master: str
    driver_memory: str
    shuffle_partitions: int
    log_level: str


@dataclass(frozen=True)
class StationTypeSettings:
    k: int
    alternative_k: tuple[int, ...]
    k_candidates: tuple[int, ...]
    min_trip_ends_per_month: int
    min_trip_ends_sweep: tuple[int, ...]
    n_init: int
    min_test_ari: float
    min_test_persistence: float
    name_keywords: dict[str, tuple[str, ...]]


@dataclass(frozen=True)
class CommuteSettings:
    bootstrap_resamples: int
    confidence_level: float
    withdrawn: bool = False
    replacement: str = ""


@dataclass(frozen=True)
class RainSettings:
    matching_window_days: int
    min_matched_dry_hours: int
    intensity_bins_mm: tuple[float, ...]
    bootstrap_resamples: int
    confidence_level: float


@dataclass(frozen=True)
class CorridorSettings:
    top_pair_fraction: float
    min_top_share: float
    reported_top_fractions: tuple[float, ...]
    stability_top_n: int
    null_replicates: int
    distance_band_km: float
    max_band_km: float


@dataclass(frozen=True)
class FPGrowthSettings:
    min_support: float
    min_confidence: float
    min_lift: float
    max_rules_reported: int


@dataclass(frozen=True)
class VisualizationSettings:
    map_center: tuple[float, float]
    map_zoom: int
    corridor_map_top_n: int
    figure_dpi: int


@dataclass(frozen=True)
class Config:
    year: int
    timezone: str
    random_seed: int
    paths: Paths
    trips: TripSource
    stations: StationSource
    weather_source: WeatherSource
    calendar: CalendarSource
    http: HttpSettings
    cleansing: CleansingSettings
    weather: WeatherSettings
    disruptions: DisruptionSettings
    splits: tuple[Split, ...]
    day_split: DaySplitSettings
    periods: Periods
    spark: SparkSettings
    station_types: StationTypeSettings
    commute: CommuteSettings
    rain: RainSettings
    corridors: CorridorSettings
    fpgrowth: FPGrowthSettings
    visualization: VisualizationSettings

    @property
    def sources(self) -> tuple[SourceInfo, ...]:
        return (self.trips, self.stations, self.weather_source, self.calendar)

    def split(self, name: str) -> Split:
        for split in self.splits:
            if split.name == name:
                return split
        raise KeyError(f"Unknown split {name!r}; expected one of {SPLIT_NAMES}")


def _source_info(key: str, raw: dict[str, Any]) -> dict[str, Any]:
    return {
        "key": key,
        "title": raw["title"],
        "license": raw["license"],
        "license_url": raw["license_url"],
        "catalogue_url": raw.get("catalogue_url", raw.get("taipei_catalogue_url", "")),
        "publisher": raw.get("publisher", ""),
    }


def load_config(path: str | Path | None = None, root: Path | None = None) -> Config:
    """Load and validate the pipeline configuration.

    Args:
        path: TOML file to read. Defaults to ``configs/pipeline.toml``.
        root: Directory that relative paths are resolved against. Defaults to the
            repository root.
    """
    config_path = Path(path) if path is not None else DEFAULT_CONFIG_PATH
    root = root if root is not None else PROJECT_ROOT
    with config_path.open("rb") as handle:
        raw = tomllib.load(handle)

    raw_paths = raw["paths"]
    paths = Paths(
        root=root,
        raw=root / raw_paths["raw"],
        interim=root / raw_paths["interim"],
        processed=root / raw_paths["processed"],
        reports=root / raw_paths["reports"],
        manifest=root / raw_paths["manifest"],
    )

    src = raw["sources"]
    trips_raw = src["trips"]
    trips = TripSource(
        **_source_info("trips", trips_raw),
        download_url_template=trips_raw["download_url_template"],
        dataset_id=trips_raw["dataset_id"],
        resources=tuple(sorted(trips_raw["resources"].items())),
    )
    stations_raw = src["stations"]
    stations = StationSource(
        **_source_info("stations", stations_raw),
        taipei_url=stations_raw["taipei_url"],
        new_taipei_url=stations_raw["new_taipei_url"],
        new_taipei_page_size=int(stations_raw["new_taipei_page_size"]),
    )
    weather_raw = src["weather"]
    weather_source = WeatherSource(
        **_source_info("weather", weather_raw),
        endpoint=weather_raw["endpoint"],
        station_id=str(weather_raw["station_id"]),
        station_type=weather_raw["station_type"],
        request_pause_seconds=float(weather_raw["request_pause_seconds"]),
    )
    calendar_raw = src["calendar"]
    calendar = CalendarSource(**_source_info("calendar", calendar_raw), url=calendar_raw["url"])

    splits = tuple(
        Split(
            name,
            date.fromisoformat(raw["splits"][name][0]),
            date.fromisoformat(raw["splits"][name][1]),
        )
        for name in SPLIT_NAMES
    )
    _validate_splits(splits)
    day_split = DaySplitSettings(fractions=tuple(float(f) for f in raw["day_split"]["fractions"]))
    _validate_day_split(day_split)

    cleansing_raw = raw["cleansing"]
    analysis = raw["analysis"]
    st_raw = analysis["station_types"]

    return Config(
        year=int(raw["project"]["year"]),
        timezone=raw["project"]["timezone"],
        random_seed=int(raw["project"]["random_seed"]),
        paths=paths,
        trips=trips,
        stations=stations,
        weather_source=weather_source,
        calendar=calendar,
        http=HttpSettings(**raw["http"]),
        cleansing=CleansingSettings(
            min_same_station_duration_seconds=int(
                cleansing_raw["min_same_station_duration_seconds"]
            ),
            min_duration_seconds=int(cleansing_raw["min_duration_seconds"]),
            max_duration_hours=float(cleansing_raw["max_duration_hours"]),
            assumed_rent_minute=float(cleansing_raw["assumed_rent_minute"]),
            fuzzy_match_cutoff=float(cleansing_raw["fuzzy_match_cutoff"]),
            station_aliases=root / cleansing_raw["station_aliases"],
        ),
        weather=WeatherSettings(
            rain_threshold_mm=float(raw["weather"]["rain_threshold_mm"]),
            dry_buffer_hours=int(raw["weather"]["dry_buffer_hours"]),
        ),
        disruptions=DisruptionSettings(
            typhoon_warnings=root / raw["disruptions"]["typhoon_warnings"],
            work_suspensions=root / raw["disruptions"]["work_suspensions"],
        ),
        splits=splits,
        day_split=day_split,
        periods=Periods(
            am_peak=tuple(raw["periods"]["am_peak"]),
            pm_peak=tuple(raw["periods"]["pm_peak"]),
            service_hours=tuple(raw["periods"]["service_hours"]),
        ),
        spark=SparkSettings(**raw["spark"]),
        station_types=StationTypeSettings(
            k=int(st_raw["k"]),
            alternative_k=tuple(int(k) for k in st_raw["alternative_k"]),
            k_candidates=tuple(st_raw["k_candidates"]),
            min_trip_ends_per_month=int(st_raw["min_trip_ends_per_month"]),
            min_trip_ends_sweep=tuple(int(n) for n in st_raw["min_trip_ends_sweep"]),
            n_init=int(st_raw["n_init"]),
            min_test_ari=float(st_raw["min_test_ari"]),
            min_test_persistence=float(st_raw["min_test_persistence"]),
            name_keywords={k: tuple(v) for k, v in st_raw["name_keywords"].items()},
        ),
        commute=CommuteSettings(**analysis["commute"]),
        rain=RainSettings(
            matching_window_days=int(analysis["rain"]["matching_window_days"]),
            min_matched_dry_hours=int(analysis["rain"]["min_matched_dry_hours"]),
            intensity_bins_mm=tuple(analysis["rain"]["intensity_bins_mm"]),
            bootstrap_resamples=int(analysis["rain"]["bootstrap_resamples"]),
            confidence_level=float(analysis["rain"]["confidence_level"]),
        ),
        corridors=CorridorSettings(
            top_pair_fraction=float(analysis["corridors"]["top_pair_fraction"]),
            min_top_share=float(analysis["corridors"]["min_top_share"]),
            reported_top_fractions=tuple(analysis["corridors"]["reported_top_fractions"]),
            stability_top_n=int(analysis["corridors"]["stability_top_n"]),
            null_replicates=int(analysis["corridors"]["null_replicates"]),
            distance_band_km=float(analysis["corridors"]["distance_band_km"]),
            max_band_km=float(analysis["corridors"]["max_band_km"]),
        ),
        fpgrowth=FPGrowthSettings(**analysis["fpgrowth"]),
        visualization=VisualizationSettings(
            map_center=tuple(raw["visualization"]["map_center"]),
            map_zoom=int(raw["visualization"]["map_zoom"]),
            corridor_map_top_n=int(raw["visualization"]["corridor_map_top_n"]),
            figure_dpi=int(raw["visualization"]["figure_dpi"]),
        ),
    )


def _validate_day_split(day_split: DaySplitSettings) -> None:
    fractions = day_split.fractions
    if len(fractions) != len(SPLIT_NAMES) or min(fractions) <= 0:
        raise ValueError(f"day_split.fractions needs {len(SPLIT_NAMES)} positive values")
    if abs(sum(fractions) - 1) > 1e-9:
        raise ValueError("day_split.fractions must sum to 1")


def _validate_splits(splits: tuple[Split, ...]) -> None:
    for split in splits:
        if split.end < split.start:
            raise ValueError(f"Split {split.name!r} ends before it starts")
    for earlier, later in pairwise(splits):
        if later.start <= earlier.end:
            raise ValueError(f"Splits {earlier.name!r} and {later.name!r} overlap")
