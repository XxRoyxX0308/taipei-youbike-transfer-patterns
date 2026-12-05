from __future__ import annotations

import pytest

from youbike_patterns.analysis import TASK_ORDER
from youbike_patterns.cli import ANALYSIS_TASKS, build_parser


def test_every_stage_is_exposed() -> None:
    parser = build_parser()
    for stage in (
        "collect",
        "verify",
        "cleanse",
        "organize",
        "analyze",
        "visualize",
        "report",
        "run",
    ):
        assert parser.parse_args([stage]).command == stage


def test_collect_accepts_repeated_sources() -> None:
    args = build_parser().parse_args(["collect", "--source", "trips", "--source", "weather"])
    assert args.source == ["trips", "weather"]


def test_unknown_source_is_rejected() -> None:
    with pytest.raises(SystemExit):
        build_parser().parse_args(["collect", "--source", "bikes"])


def test_cli_tasks_match_the_analysis_runner() -> None:
    assert set(ANALYSIS_TASKS) == set(TASK_ORDER)
