"""The hour dimension: one row per hour of the study year.

Each hour carries its calendar context (day type, split) and the weather observed
during that hour, including the rainy / dry flags used by the H3 analysis.
"""

from __future__ import annotations

from collections.abc import Collection
from datetime import date
from itertools import pairwise

import numpy as np
import pandas as pd

from youbike_patterns.config import SPLIT_NAMES, Config

DAY_TYPE_WORKDAY = "workday"
DAY_TYPE_DAY_OFF = "day_off"
SPLIT_UNASSIGNED = "unassigned"


def assign_split(dates: pd.Series, config: Config) -> pd.Series:
    """Label each date with its learn / validate / test split."""
    labels = pd.Series(SPLIT_UNASSIGNED, index=dates.index, dtype="object")
    timestamps = pd.to_datetime(dates)
    for split in config.splits:
        mask = timestamps.between(pd.Timestamp(split.start), pd.Timestamp(split.end))
        labels[mask] = split.name
    return labels


def assign_day_split(days: pd.DataFrame, fractions: tuple[float, ...], seed: int) -> pd.Series:
    """Whole-day learn / validate / test split, stratified by month and day type.

    Used only as a stability check next to the month-block split. Within every
    (month, day type) group the dates are shuffled with ``seed`` and cut in the given
    proportions, so every part covers every season and both day types.

    Args:
        days: One row per date, with ``date`` and ``day_type``.
        fractions: Learn, validate and test proportions (summing to one).
        seed: Seed of the shuffle.

    Returns:
        The split name of each row, on the index of ``days``.
    """
    if days["date"].duplicated().any():
        raise ValueError("assign_day_split needs one row per date")
    rng = np.random.default_rng(seed)
    labels = pd.Series(SPLIT_UNASSIGNED, index=days.index, dtype="object")
    month = pd.to_datetime(days["date"]).dt.to_period("M")
    cuts = np.cumsum(fractions)
    for _, group in days.sort_values("date").groupby([month, days["day_type"]], sort=True):
        order = rng.permutation(group.index.to_numpy())
        bounds = [0, *np.rint(cuts * len(order)).astype(int)]
        bounds[-1] = len(order)
        for name, start, end in zip(SPLIT_NAMES, bounds[:-1], bounds[1:], strict=True):
            labels.loc[order[start:end]] = name
    return labels


def rain_intensity_label(precipitation: pd.Series, bins_mm: tuple[float, ...]) -> pd.Series:
    """Bucket precipitation into ``[b0, b1)``, ..., ``>= bn`` labels; below b0 is empty."""
    edges = [*bins_mm, np.inf]
    labels = [f"{lo:g}-{hi:g} mm" for lo, hi in pairwise(edges[:-1])]
    labels.append(f">={edges[-2]:g} mm")
    binned = pd.cut(precipitation, bins=edges, right=False, labels=labels)
    return binned.astype("object").where(binned.notna(), "")


def build_hours(
    weather: pd.DataFrame,
    calendar: pd.DataFrame,
    config: Config,
    typhoon_days: Collection[date] = (),
    work_suspension_days: Collection[date] = (),
) -> pd.DataFrame:
    """One row per weather hour with calendar, split, rain and disruption context."""
    hours = weather.copy()
    hours["date"] = hours["hour_start"].dt.date
    hours["hour_of_day"] = hours["hour_start"].dt.hour.astype("int8")
    hours["weekday"] = hours["hour_start"].dt.day_of_week.astype("int8")
    hours["month"] = hours["hour_start"].dt.strftime("%Y-%m")

    day_off = dict(zip(calendar["date"], calendar["is_day_off"], strict=True))
    missing_days = set(hours["date"]) - set(day_off)
    if missing_days:
        raise ValueError(
            f"Calendar lacks {len(missing_days)} dates, e.g. {sorted(missing_days)[:3]}"
        )
    hours["is_day_off"] = hours["date"].map(day_off).astype(bool)
    hours["day_type"] = np.where(hours["is_day_off"], DAY_TYPE_DAY_OFF, DAY_TYPE_WORKDAY)
    hours["split"] = assign_split(hours["date"], config)
    hours["is_typhoon_day"] = hours["date"].isin(set(typhoon_days))
    hours["is_work_suspension_day"] = hours["date"].isin(set(work_suspension_days))

    settings = config.weather
    precipitation = hours["precipitation_mm"]
    wet = (precipitation > 0) | hours["is_trace"] | hours["is_missing"]
    # Dry: no precipitation in this hour or in the preceding `dry_buffer_hours` hours.
    recently_wet = wet.rolling(settings.dry_buffer_hours + 1, min_periods=1).max().astype(bool)
    hours["is_rainy"] = precipitation >= settings.rain_threshold_mm
    hours["is_dry"] = ~recently_wet
    hours["rain_intensity"] = rain_intensity_label(precipitation, config.rain.intensity_bins_mm)

    period_bounds = config.periods
    hour = hours["hour_of_day"]
    hours["period"] = np.select(
        [
            hour.between(period_bounds.am_peak[0], period_bounds.am_peak[1] - 1),
            hour.between(period_bounds.pm_peak[0], period_bounds.pm_peak[1] - 1),
        ],
        ["am_peak", "pm_peak"],
        default="off_peak",
    )
    hours["date"] = pd.to_datetime(hours["date"]).astype("datetime64[us]")
    return hours
