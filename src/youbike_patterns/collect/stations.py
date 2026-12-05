"""Download the YouBike 2.0 station lists for Taipei City and New Taipei City.

Both feeds are live snapshots (they also carry current bike counts), so the retrieval
date recorded in the manifest matters: station names, coordinates and the set of
active stations drift over time.
"""

from __future__ import annotations

import json
import logging

from youbike_patterns.collect.context import CollectContext

logger = logging.getLogger(__name__)

_MAX_PAGES = 100


def collect_stations(ctx: CollectContext) -> None:
    source = ctx.config.stations

    taipei = ctx.layout.raw_stations_taipei
    if not ctx.should_skip(taipei):
        ctx.fetch(source, source.taipei_url, taipei)

    new_taipei = ctx.layout.raw_stations_new_taipei
    if ctx.should_skip(new_taipei):
        return
    # The New Taipei API is paginated; merge all pages into one JSON array.
    records: list[dict] = []
    for page in range(_MAX_PAGES):
        params = {"page": page, "size": source.new_taipei_page_size}
        response = ctx.session.get(
            source.new_taipei_url, params=params, timeout=ctx.config.http.timeout_seconds
        )
        response.raise_for_status()
        batch = response.json()
        if not batch:
            break
        records.extend(batch)
        logger.debug("New Taipei stations page %d: %d records", page, len(batch))
    else:
        raise RuntimeError(f"New Taipei station API returned more than {_MAX_PAGES} pages")
    logger.info("Fetched %d New Taipei stations", len(records))
    payload = json.dumps(records, ensure_ascii=False, indent=1).encode("utf-8")
    ctx.store(
        source,
        source.new_taipei_url,
        payload,
        new_taipei,
        request={"pagination": "page=0..N", "size": source.new_taipei_page_size},
    )
