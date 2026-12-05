"""Entry point for stage 1."""

from __future__ import annotations

import logging
from collections.abc import Callable, Iterable

from youbike_patterns.collect.context import CollectContext
from youbike_patterns.collect.http import build_session
from youbike_patterns.collect.manifest import Manifest
from youbike_patterns.collect.office_calendar import collect_calendar
from youbike_patterns.collect.stations import collect_stations
from youbike_patterns.collect.trips import collect_trips
from youbike_patterns.collect.weather import collect_weather
from youbike_patterns.config import Config
from youbike_patterns.layout import DataLayout

logger = logging.getLogger(__name__)

COLLECTORS: dict[str, Callable[[CollectContext], None]] = {
    "calendar": collect_calendar,
    "stations": collect_stations,
    "weather": collect_weather,
    "trips": collect_trips,
}


def collect(config: Config, sources: Iterable[str] | None = None, *, force: bool = False) -> None:
    """Download the requested sources (all by default) and update the manifest."""
    selected = list(sources) if sources else list(COLLECTORS)
    unknown = set(selected) - set(COLLECTORS)
    if unknown:
        raise ValueError(f"Unknown sources: {sorted(unknown)}; choose from {sorted(COLLECTORS)}")

    ctx = CollectContext(
        config=config,
        layout=DataLayout(config.paths),
        session=build_session(config.http),
        manifest=Manifest(config.paths.manifest),
        force=force,
    )
    with ctx.session:
        for name in selected:
            logger.info("Collecting %s", name)
            COLLECTORS[name](ctx)
