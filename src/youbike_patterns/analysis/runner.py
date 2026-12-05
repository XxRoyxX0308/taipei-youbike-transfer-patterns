"""Entry point for stage 5: run the analyses in dependency order.

    counts -> station-types -> commute
                            -> rules
           -> rain
           -> corridors

Spark is started once and shared by the tasks that need it.
"""

from __future__ import annotations

import logging
from collections.abc import Iterable
from contextlib import ExitStack

from youbike_patterns.config import Config

logger = logging.getLogger(__name__)

TASK_ORDER = ("counts", "station-types", "commute", "rain", "corridors", "rules")
SPARK_TASKS = frozenset({"counts", "rules"})


def analyze(config: Config, tasks: Iterable[str] | None = None) -> None:
    selected = [task for task in TASK_ORDER if not tasks or task in set(tasks)]
    with ExitStack() as stack:
        spark = None
        if SPARK_TASKS & set(selected):
            from youbike_patterns.analysis.spark import spark_session

            spark = stack.enter_context(spark_session(config.spark))
        for task in selected:
            logger.info("Analysis task: %s", task)
            _run(task, config, spark)


def _run(task: str, config: Config, spark: object) -> None:
    if task == "counts":
        from youbike_patterns.analysis.mapreduce import run_counts

        run_counts(config, spark)
    elif task == "station-types":
        from youbike_patterns.analysis.station_types import run_station_types

        run_station_types(config)
    elif task == "commute":
        from youbike_patterns.analysis.commute import run_commute

        run_commute(config)
    elif task == "rain":
        from youbike_patterns.analysis.rain import run_rain

        run_rain(config)
    elif task == "corridors":
        from youbike_patterns.analysis.corridors import run_corridors

        run_corridors(config)
    elif task == "rules":
        from youbike_patterns.analysis.rules import run_rules

        run_rules(config, spark)
    else:  # pragma: no cover - guarded by argparse choices
        raise ValueError(f"Unknown analysis task {task!r}")
