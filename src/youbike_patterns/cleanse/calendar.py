"""Parse the DGPA government office calendar.

The file lists every date of the year with a flag: ``2`` for a day off (weekends,
national holidays, bridge days) and ``0`` for a workday (including make-up Saturdays).
This is more accurate than a weekday/weekend split around Lunar New Year and long
weekends.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

_COLUMNS = {"西元日期": "date", "是否放假": "day_off_flag", "備註": "note_zh"}


def parse_office_calendar(path: Path) -> pd.DataFrame:
    raw = pd.read_csv(path, dtype=str, encoding="utf-8-sig").rename(columns=_COLUMNS)
    missing = {"date", "day_off_flag"} - set(raw.columns)
    if missing:
        raise ValueError(f"{path} lacks columns {sorted(missing)}; found {list(raw.columns)}")
    calendar = pd.DataFrame(
        {
            "date": pd.to_datetime(raw["date"], format="%Y%m%d").dt.date,
            "is_day_off": raw["day_off_flag"].str.strip() == "2",
            "note_zh": raw.get("note_zh", pd.Series("", index=raw.index)).fillna("").str.strip(),
        }
    )
    if calendar["date"].duplicated().any():
        raise ValueError(f"{path} lists some dates twice")
    return calendar.sort_values("date").reset_index(drop=True)
