"""Cleanse one monthly rental file.

Raw columns (Chinese headers in the source file)::

    借車時間  rent time, truncated to the hour, ISO-8601 with +08:00
    借車站    rent station name
    還車時間  "return time" - in practice a copy of the rent hour (see below)
    還車站    return station name
    租借時數  rental duration, HH:MM:SS
    借車日期  rent date

Return hour
-----------
The published return time equals the rent hour on every row checked, so it carries no
information. Following the proposal ("return hour = rent hour + duration") the return
hour is derived from the duration. Because the rent minute is unknown, it is assumed to
be ``assumed_rent_minute`` (default 30, the middle of the hour)::

    return_hour = floor(rent_hour + assumed_rent_minute + duration)

With the rent minute uniform over the hour, this is the most likely return hour: a
20-minute ride most likely ends in the rent hour, a 40-minute ride in the next one.
(Using minute 0 would systematically place returns too early.) How often the published
field merely repeats the rent hour is recorded in the cleansing report.
"""

from __future__ import annotations

import logging
from dataclasses import asdict, dataclass, field
from pathlib import Path

import pandas as pd
import pyarrow as pa
import pyarrow.csv as pacsv

from youbike_patterns.cleanse.station_names import display_name
from youbike_patterns.config import CleansingSettings

logger = logging.getLogger(__name__)

RAW_COLUMNS = {
    "借車時間": "rent_time",
    "借車站": "rent_station",
    "還車時間": "return_time",
    "還車站": "return_station",
    "租借時數": "duration",
    "借車日期": "rent_date",
}
EXPECTED_UTC_OFFSET = "+08:00"
_TIMESTAMP_FORMAT = "%Y-%m-%dT%H:%M:%S"
_DURATION_PATTERN = r"^(\d{1,3}):([0-5]\d):([0-5]\d)$"


@dataclass
class FileReport:
    """Row accounting for one raw file; every dropped row is attributed to one rule."""

    file: str
    rows_read: int = 0
    dropped: dict[str, int] = field(default_factory=dict)
    rows_kept: int = 0
    rent_time_not_on_hour: int = 0
    reported_return_equals_rent_hour: float = float("nan")
    derived_return_after_rent_hour: float = float("nan")

    def drop(self, rule: str, mask: pd.Series) -> pd.Series:
        """Record rows removed by ``rule`` and return the mask of rows to keep."""
        count = int(mask.sum())
        self.dropped[rule] = self.dropped.get(rule, 0) + count
        return ~mask

    def as_dict(self) -> dict:
        return asdict(self)


def read_raw_trips(path: Path) -> pd.DataFrame:
    """Read a raw monthly CSV with every column as text."""
    table = pacsv.read_csv(
        path,
        read_options=pacsv.ReadOptions(encoding="utf-8"),
        convert_options=pacsv.ConvertOptions(
            column_types=dict.fromkeys(RAW_COLUMNS, pa.string()), strings_can_be_null=True
        ),
    )
    frame = table.to_pandas()
    missing = set(RAW_COLUMNS) - set(frame.columns)
    if missing:
        raise ValueError(f"{path} lacks columns {sorted(missing)}; found {list(frame.columns)}")
    return frame.rename(columns=RAW_COLUMNS)[list(RAW_COLUMNS.values())]


def parse_duration_seconds(values: pd.Series) -> pd.Series:
    """Parse ``HH:MM:SS`` (hours may exceed 24) into seconds; invalid values become NaN."""
    parts = values.str.strip().str.extract(_DURATION_PATTERN).astype("float64")
    return parts[0] * 3600 + parts[1] * 60 + parts[2]


def parse_local_timestamp(values: pd.Series) -> tuple[pd.Series, pd.Series]:
    """Parse ISO-8601 strings with a +08:00 offset into naive local timestamps.

    Returns:
        The parsed timestamps (NaT where invalid) and a mask of rows whose UTC offset
        is not +08:00.
    """
    text = values.str.strip()
    wrong_offset = text.str.slice(19) != EXPECTED_UTC_OFFSET
    parsed = pd.to_datetime(text.str.slice(0, 19), format=_TIMESTAMP_FORMAT, errors="coerce")
    return parsed, wrong_offset & text.notna()


def derive_return_hour(
    rent_hour: pd.Series, duration_seconds: pd.Series, assumed_rent_minute: float
) -> pd.Series:
    """``floor(rent_hour + assumed_rent_minute + duration)`` - see the module docstring."""
    offset = pd.to_timedelta(duration_seconds + assumed_rent_minute * 60, unit="s")
    return (rent_hour + offset).dt.floor("h")


def cleanse_trips(
    raw: pd.DataFrame, settings: CleansingSettings, year: int, file_label: str
) -> tuple[pd.DataFrame, FileReport]:
    """Apply the cleansing rules to one raw file.

    Returns:
        Columns ``rent_hour``, ``return_hour``, ``return_hour_reported``, ``duration_s``,
        ``origin_name`` and ``dest_name`` (normalised display names), plus a report.
    """
    report = FileReport(file=file_label, rows_read=len(raw))
    keep = report.drop(
        "missing_field",
        raw[["rent_time", "rent_station", "return_station", "duration"]].isna().any(axis=1),
    )
    frame = raw[keep]

    rent_time, wrong_offset = parse_local_timestamp(frame["rent_time"])
    duration = parse_duration_seconds(frame["duration"])
    keep = report.drop("unparseable_time_or_duration", rent_time.isna() | duration.isna())
    keep &= report.drop("unexpected_utc_offset", wrong_offset & keep)
    keep &= report.drop("outside_study_year", (rent_time.dt.year != year) & keep)

    same_station = frame["rent_station"].str.strip() == frame["return_station"].str.strip()
    keep &= report.drop("too_short", (duration < settings.min_duration_seconds) & keep)
    keep &= report.drop(
        "same_station_docking_retry",
        same_station & (duration < settings.min_same_station_duration_seconds) & keep,
    )
    keep &= report.drop("too_long", (duration > settings.max_duration_hours * 3600) & keep)

    frame = frame[keep]
    rent_time = rent_time[keep]
    duration = duration[keep]

    rent_hour = rent_time.dt.floor("h")
    report.rent_time_not_on_hour = int((rent_time != rent_hour).sum())
    return_hour = derive_return_hour(rent_hour, duration, settings.assumed_rent_minute)
    reported, _ = parse_local_timestamp(frame["return_time"])
    reported_hour = reported.dt.floor("h")
    if len(frame):
        report.reported_return_equals_rent_hour = round(
            float((reported_hour == rent_hour).mean()), 6
        )
        report.derived_return_after_rent_hour = round(float((return_hour > rent_hour).mean()), 6)

    names = pd.concat([frame["rent_station"], frame["return_station"]]).unique()
    normalised = {name: display_name(name) for name in names}
    cleansed = pd.DataFrame(
        {
            "rent_hour": rent_hour.astype("datetime64[us]"),
            "return_hour": return_hour.astype("datetime64[us]"),
            "return_hour_reported": reported_hour.astype("datetime64[us]"),
            "duration_s": duration.astype("int32"),
            "origin_name": frame["rent_station"].map(normalised),
            "dest_name": frame["return_station"].map(normalised),
        }
    ).reset_index(drop=True)
    report.rows_kept = len(cleansed)
    if report.rows_read != report.rows_kept + sum(report.dropped.values()):
        raise AssertionError(f"Row accounting does not balance for {file_label}")
    return cleansed, report
