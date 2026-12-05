"""Download hourly observations for CWA station 466920 (Taipei) from CODiS.

CODiS (the CWA climate data service) answers a form POST with one month of hourly
observations as JSON. One file is stored per month.
"""

from __future__ import annotations

import calendar
import logging
import time

from youbike_patterns.collect.context import CollectContext

logger = logging.getLogger(__name__)


def codis_request(station_id: str, station_type: str, year: int, month: int) -> dict[str, str]:
    """Form fields for one month of hourly observations."""
    last_day = calendar.monthrange(year, month)[1]
    start = f"{year:04d}-{month:02d}-01T00:00:00"
    return {
        "date": f"{start}.000+08:00",
        "type": "report_date",
        "stn_ID": station_id,
        "stn_type": station_type,
        "more": "",
        "start": start,
        "end": f"{year:04d}-{month:02d}-{last_day:02d}T23:59:59",
        "item": "",
    }


def collect_weather(ctx: CollectContext) -> None:
    source = ctx.config.weather_source
    for month_index in range(1, 13):
        month = f"{ctx.config.year:04d}-{month_index:02d}"
        destination = ctx.layout.raw_weather(source.station_id, month)
        if ctx.should_skip(destination):
            continue
        form = codis_request(source.station_id, source.station_type, ctx.config.year, month_index)
        ctx.fetch(source, source.endpoint, destination, method="POST", data=form)
        time.sleep(source.request_pause_seconds)  # be polite to a public service
