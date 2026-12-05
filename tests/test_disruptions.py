from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest

from youbike_patterns.config import load_config
from youbike_patterns.organize.disruptions import (
    load_typhoon_warnings,
    load_work_suspension_days,
    typhoon_days,
)

HEADER = (
    "typhoon_id,name_zh,name_en,sea_warning_issued,sea_warning_lifted,"
    "land_warning_issued,land_warning_lifted,source\n"
)


def _warnings(tmp_path: Path, *rows: str) -> Path:
    path = tmp_path / "typhoon_warnings.csv"
    path.write_text(HEADER + "".join(f"{row}\n" for row in rows), encoding="utf-8")
    return path


def test_typhoon_days_span_every_day_a_warning_was_in_effect(tmp_path: Path) -> None:
    path = _warnings(
        tmp_path,
        # Sea warning only, issued late in the evening: that day counts.
        "1,甲,ONE,2023-05-29 20:30,2023-05-31 17:30,,,x",
        # Land warning lifted after the sea warning: the later lift time counts.
        "2,乙,TWO,2023-08-01 20:30,2023-08-02 11:30,2023-08-01 23:30,2023-08-03 05:30,x",
    )
    assert typhoon_days(load_typhoon_warnings(path)) == {
        date(2023, 5, 29),
        date(2023, 5, 30),
        date(2023, 5, 31),
        date(2023, 8, 1),
        date(2023, 8, 2),
        date(2023, 8, 3),
    }


def test_warnings_need_sea_warning_times(tmp_path: Path) -> None:
    path = _warnings(tmp_path, "1,甲,ONE,,2023-05-31 17:30,,,x")
    with pytest.raises(ValueError, match="sea-warning"):
        load_typhoon_warnings(path)


def test_warnings_lifted_before_issue_are_rejected(tmp_path: Path) -> None:
    path = _warnings(tmp_path, "1,甲,ONE,2023-05-31 20:30,2023-05-29 17:30,,,x")
    with pytest.raises(ValueError, match="lifted before"):
        typhoon_days(load_typhoon_warnings(path))


def test_curated_lists_for_2023() -> None:
    config = load_config()
    days = typhoon_days(load_typhoon_warnings(config.disruptions.typhoon_warnings))
    # Six typhoons with CWA warnings in 2023 (Mawar, Doksuri, Khanun, Saola, Haikui, Koinu).
    assert len(days) == 26
    assert {date(2023, 8, 3), date(2023, 10, 4)} <= days
    suspensions = load_work_suspension_days(config.disruptions.work_suspensions)
    assert suspensions == {date(2023, 8, 3)}
    assert suspensions <= days
