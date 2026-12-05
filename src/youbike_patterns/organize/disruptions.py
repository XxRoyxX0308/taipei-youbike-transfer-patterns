"""Typhoon days and work-suspension days from curated lists in ``configs/``.

* ``typhoon_warnings.csv``: CWA sea and land typhoon warnings with issue and lift
  times (local time), taken from the CWA typhoon database. Any calendar day on which a
  warning was in effect is a *typhoon day*.
* ``work_suspensions.csv``: days on which Taipei City suspended work and classes. On
  such days YouBike service is usually suspended too, so rentals fall to almost zero
  for reasons that have nothing to do with riders' choices.

The main analyses keep these days, because they were fixed before the test split was
examined; H3 reports a sensitivity analysis without them.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pandas as pd

_WARNING_COLUMNS = (
    "sea_warning_issued",
    "sea_warning_lifted",
    "land_warning_issued",
    "land_warning_lifted",
)


def load_typhoon_warnings(path: Path) -> pd.DataFrame:
    """Read the warning list; times are parsed, empty land-warning cells become NaT."""
    warnings = pd.read_csv(path, dtype=str, encoding="utf-8").fillna("")
    missing = {"typhoon_id", *_WARNING_COLUMNS} - set(warnings.columns)
    if missing:
        raise ValueError(f"{path} lacks columns {sorted(missing)}")
    for column in _WARNING_COLUMNS:
        warnings[column] = pd.to_datetime(
            warnings[column].replace("", None), format="%Y-%m-%d %H:%M"
        )
    if warnings["sea_warning_issued"].isna().any() or warnings["sea_warning_lifted"].isna().any():
        raise ValueError(f"{path}: every typhoon needs sea-warning issue and lift times")
    return warnings


def typhoon_days(warnings: pd.DataFrame) -> set[date]:
    """Calendar days on which any sea or land warning was in effect."""
    days: set[date] = set()
    for row in warnings.itertuples(index=False):
        start = min(t for t in (row.sea_warning_issued, row.land_warning_issued) if pd.notna(t))
        end = max(t for t in (row.sea_warning_lifted, row.land_warning_lifted) if pd.notna(t))
        if end < start:
            raise ValueError(f"Typhoon {row.typhoon_id}: warning lifted before it was issued")
        days.update(d.date() for d in pd.date_range(start.normalize(), end.normalize()))
    return days


def load_work_suspension_days(path: Path) -> set[date]:
    frame = pd.read_csv(path, dtype=str, encoding="utf-8")
    if "date" not in frame.columns:
        raise ValueError(f"{path} lacks a date column")
    return set(pd.to_datetime(frame["date"], format="%Y-%m-%d").dt.date)
