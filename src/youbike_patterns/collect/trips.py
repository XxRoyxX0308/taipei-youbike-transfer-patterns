"""Download the twelve monthly transit-transfer rental files from data.taipei.

data.taipei throttles each connection (roughly 50-100 KB/s), so months are fetched
concurrently; ``http.max_parallel_downloads`` bounds the number of connections.
"""

from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor, as_completed

from youbike_patterns.collect.context import CollectContext

logger = logging.getLogger(__name__)


def collect_trips(ctx: CollectContext, months: tuple[str, ...] | None = None) -> None:
    source = ctx.config.trips
    pending = [
        month
        for month in (months or source.months)
        if not ctx.should_skip(ctx.layout.raw_trips(month))
    ]
    if not pending:
        return
    workers = min(ctx.config.http.max_parallel_downloads, len(pending))
    logger.info("Downloading %d monthly files with %d connections", len(pending), workers)
    with ThreadPoolExecutor(max_workers=workers, thread_name_prefix="trips") as pool:
        futures = {
            pool.submit(
                ctx.fetch, source, source.download_url(month), ctx.layout.raw_trips(month)
            ): month
            for month in pending
        }
        failures = []
        for future in as_completed(futures):
            month = futures[future]
            try:
                future.result()
                logger.info("Finished %s", month)
            except Exception:
                logger.exception("Failed to download %s", month)
                failures.append(month)
    if failures:
        raise RuntimeError(f"Downloads failed for months: {sorted(failures)}; rerun to retry")
