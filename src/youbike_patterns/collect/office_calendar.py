"""Download the 2023 government office calendar (workdays, holidays, make-up days)."""

from __future__ import annotations

from youbike_patterns.collect.context import CollectContext


def collect_calendar(ctx: CollectContext) -> None:
    source = ctx.config.calendar
    destination = ctx.layout.raw_calendar
    if not ctx.should_skip(destination):
        ctx.fetch(source, source.url, destination)
