"""Command-line interface: ``ybp <stage> [options]``.

Stages follow the data lifecycle in the project proposal::

    ybp collect     1. download raw sources, record date and SHA-256 in data/manifest.json
    ybp verify         re-hash raw files against the manifest
    ybp cleanse     2. normalise station names, parse times, derive return hours
    ybp organize    3-4. join trips, stations, weather and calendar; write Parquet
    ybp analyze     5. Spark MapReduce counts, k-means (H1), H2, H3, H4, FP-growth
    ybp visualize   6. figures and interactive maps
    ybp report         assemble reports/FINDINGS.md from the metrics
    ybp run            all of the above, in order

Stage modules are imported lazily so that, for example, ``ybp collect`` does not need
to start a JVM.
"""

from __future__ import annotations

import argparse
import logging
import sys
import time
from collections.abc import Callable, Sequence

from youbike_patterns.config import Config, load_config
from youbike_patterns.logging_utils import configure_logging

logger = logging.getLogger("youbike_patterns")

ANALYSIS_TASKS = ("counts", "station-types", "commute", "rain", "corridors", "rules")


def _cmd_collect(config: Config, args: argparse.Namespace) -> int:
    from youbike_patterns.collect import collect

    collect(config, args.source, force=args.force)
    return 0


def _cmd_verify(config: Config, _args: argparse.Namespace) -> int:
    from youbike_patterns.collect.manifest import Manifest

    results = Manifest(config.paths.manifest).verify()
    if not results:
        logger.warning("Manifest %s is empty; run `ybp collect` first", config.paths.manifest)
        return 1
    failures = [r for r in results if r.status != "ok"]
    for result in results:
        log = logger.info if result.status == "ok" else logger.error
        log("%-8s %s", result.status.upper(), result.path)
    logger.info("%d of %d files verified", len(results) - len(failures), len(results))
    return 1 if failures else 0


def _cmd_cleanse(config: Config, _args: argparse.Namespace) -> int:
    from youbike_patterns.cleanse import cleanse

    cleanse(config)
    return 0


def _cmd_organize(config: Config, _args: argparse.Namespace) -> int:
    from youbike_patterns.organize import organize

    organize(config)
    return 0


def _cmd_analyze(config: Config, args: argparse.Namespace) -> int:
    from youbike_patterns.analysis import analyze

    analyze(config, args.task)
    return 0


def _cmd_visualize(config: Config, _args: argparse.Namespace) -> int:
    from youbike_patterns.visualization import visualize

    visualize(config)
    return 0


def _cmd_report(config: Config, _args: argparse.Namespace) -> int:
    from youbike_patterns.reporting import write_findings

    write_findings(config)
    return 0


def _cmd_run(config: Config, args: argparse.Namespace) -> int:
    args.source = None
    args.task = None
    for step in (_cmd_collect, _cmd_cleanse, _cmd_organize, _cmd_analyze, _cmd_visualize):
        step(config, args)
    return _cmd_report(config, args)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ybp",
        description="Where and When Taipei Rides - YouBike transit-transfer pattern mining.",
    )
    parser.add_argument(
        "--config", help="Path to a pipeline TOML file (default: configs/pipeline.toml)"
    )
    verbosity = parser.add_mutually_exclusive_group()
    verbosity.add_argument("-v", "--verbose", action="store_true", help="Debug logging")
    verbosity.add_argument("-q", "--quiet", action="store_true", help="Warnings only")
    sub = parser.add_subparsers(dest="command", required=True, metavar="<stage>")

    p_collect = sub.add_parser("collect", help="Download raw sources")
    p_collect.add_argument(
        "--source",
        action="append",
        choices=("trips", "stations", "weather", "calendar"),
        help="Source to download (repeatable; default: all)",
    )
    p_collect.add_argument(
        "--force", action="store_true", help="Re-download files that are up to date"
    )
    p_collect.set_defaults(handler=_cmd_collect)

    sub.add_parser("verify", help="Verify raw files against the manifest").set_defaults(
        handler=_cmd_verify
    )
    sub.add_parser("cleanse", help="Cleanse raw files into typed tables").set_defaults(
        handler=_cmd_cleanse
    )
    sub.add_parser("organize", help="Join and store analysis-ready Parquet").set_defaults(
        handler=_cmd_organize
    )

    p_analyze = sub.add_parser("analyze", help="Run analyses")
    p_analyze.add_argument(
        "--task",
        action="append",
        choices=ANALYSIS_TASKS,
        help="Analysis to run (repeatable; default: all, in dependency order)",
    )
    p_analyze.set_defaults(handler=_cmd_analyze)

    sub.add_parser("visualize", help="Render figures and maps").set_defaults(handler=_cmd_visualize)
    sub.add_parser("report", help="Write reports/FINDINGS.md").set_defaults(handler=_cmd_report)

    p_run = sub.add_parser("run", help="Run every stage end to end")
    p_run.add_argument("--force", action="store_true", help="Re-download raw files")
    p_run.set_defaults(handler=_cmd_run)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    configure_logging(1 if args.verbose else -1 if args.quiet else 0)
    config = load_config(args.config)
    handler: Callable[[Config, argparse.Namespace], int] = args.handler
    started = time.perf_counter()
    try:
        status = handler(config, args)
    except KeyboardInterrupt:
        logger.error("Interrupted")
        return 130
    logger.info("`%s` finished in %.1f s", args.command, time.perf_counter() - started)
    return status


if __name__ == "__main__":
    sys.exit(main())
