"""Typed access to ``configs/pipeline.toml``.

The configuration file is the single place where data sources, split boundaries and
every analysis threshold are defined. This module turns it into frozen dataclasses so
the rest of the code base never deals with raw dictionaries.
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass, fields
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
class Split:
    name: str
    start: date
    end: date  # inclusive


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
    gap_references: int
    null_n_init: int
    null_replicates: int
    min_test_ari: float
    min_test_persistence: float
    name_keywords: dict[str, tuple[str, ...]]


@dataclass(frozen=True)
class RainSettings:
    matching_window_days: int
    min_matched_dry_hours: int
    bootstrap_resamples: int
    confidence_level: float


@dataclass(frozen=True)
class CorridorSettings:
    top_pair_fraction: float
    min_top_share: float
    reported_top_fractions: tuple[float, ...]
    null_replicates: int
    distance_band_km: float
    max_band_km: float
    corridor_map_top_n: int


@dataclass(frozen=True)
class FPGrowthSettings:
    min_support: float
    min_confidence: float
    min_lift: float
    max_rules_reported: int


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
    splits: tuple[Split, ...]
    day_split: DaySplitSettings
    periods: Periods
    spark: SparkSettings
    station_types: StationTypeSettings
    rain: RainSettings
    corridors: CorridorSettings
    fpgrowth: FPGrowthSettings

    def split(self, name: str) -> Split:
        for split in self.splits:
            if split.name == name:
                return split
        raise KeyError(f"Unknown split {name!r}; expected one of {SPLIT_NAMES}")


def _settings(cls: type, raw: dict[str, Any], **overrides: Any) -> Any:
    """Build a settings dataclass from its TOML table; lists become tuples."""
    values = {f.name: raw[f.name] for f in fields(cls) if f.name not in overrides}
    values = {k: tuple(v) if isinstance(v, list) else v for k, v in values.items()}
    return cls(**values, **overrides)


def _source(cls: type, key: str, raw: dict[str, Any], **extra: Any) -> Any:
    info = {
        "key": key,
        "title": raw["title"],
        "license": raw["license"],
        "license_url": raw["license_url"],
        "catalogue_url": raw.get("catalogue_url", raw.get("taipei_catalogue_url", "")),
        "publisher": raw.get("publisher", ""),
    }
    own = {f.name for f in fields(cls)} - set(info) - set(extra)
    return cls(**info, **{name: raw[name] for name in own if name in raw}, **extra)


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

    paths = Paths(root=root, **{key: root / value for key, value in raw["paths"].items()})
    src = raw["sources"]
    splits = tuple(
        Split(name, *(date.fromisoformat(d) for d in raw["splits"][name])) for name in SPLIT_NAMES
    )
    _validate_splits(splits)
    day_split = _settings(DaySplitSettings, raw["day_split"])
    _validate_day_split(day_split)
    analysis = raw["analysis"]
    st_raw = analysis["station_types"]

    return Config(
        year=int(raw["project"]["year"]),
        timezone=raw["project"]["timezone"],
        random_seed=int(raw["project"]["random_seed"]),
        paths=paths,
        trips=_source(
            TripSource,
            "trips",
            src["trips"],
            resources=tuple(sorted(src["trips"]["resources"].items())),
        ),
        stations=_source(StationSource, "stations", src["stations"]),
        weather_source=_source(
            WeatherSource, "weather", src["weather"], station_id=str(src["weather"]["station_id"])
        ),
        calendar=_source(CalendarSource, "calendar", src["calendar"]),
        http=_settings(HttpSettings, raw["http"]),
        cleansing=_settings(
            CleansingSettings,
            raw["cleansing"],
            station_aliases=root / raw["cleansing"]["station_aliases"],
        ),
        weather=_settings(WeatherSettings, raw["weather"]),
        splits=splits,
        day_split=day_split,
        periods=_settings(Periods, raw["periods"]),
        spark=_settings(SparkSettings, raw["spark"]),
        station_types=_settings(
            StationTypeSettings,
            st_raw,
            name_keywords={k: tuple(v) for k, v in st_raw["name_keywords"].items()},
        ),
        rain=_settings(RainSettings, analysis["rain"]),
        corridors=_settings(CorridorSettings, analysis["corridors"]),
        fpgrowth=_settings(FPGrowthSettings, analysis["fpgrowth"]),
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
