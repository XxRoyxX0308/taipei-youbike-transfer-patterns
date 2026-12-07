"""H2 - Morning riders head to offices and campuses; evening riders to homes.

Method
------
Station types come from the learn split (H1), so they are fixed before validate and
test trips are examined. On workdays, for trips whose destination has a type:

* ``work effect`` = share of AM-peak trips ending at office/campus stations minus the
  same share for PM-peak trips (expected > 0);
* ``home effect`` = share of PM-peak trips ending at residential stations minus the
  same share for AM-peak trips (expected > 0).

Confidence intervals come from a day-level bootstrap (whole workdays are resampled,
because trips on the same day are not independent). As a check that does not depend
on the clustering at all, the same AM-minus-PM contrast is computed for stations
whose *name* marks them as a school or university.

H2 holds if both effects have a lower confidence bound above zero on the test split.

Status: this test is **withdrawn** (``[analysis.commute] withdrawn``). The station types
are named from their AM and PM arrival shares, so the effects above measure the quantity
that defined the labels. The numbers are still computed and shown as a description, and
the verdict is ``withdrawn``. The replacement test labels destinations from land-use
zoning only; it is pre-registered in the file named by ``[analysis.commute] replacement``.
"""

from __future__ import annotations

import logging

import numpy as np
import pandas as pd

from youbike_patterns.analysis.station_types import (
    ROLE_GROUP_HOME,
    ROLE_GROUP_WORK,
)
from youbike_patterns.analysis.stats import bootstrap_ci
from youbike_patterns.config import Config
from youbike_patterns.io import read_parquet, write_csv, write_json
from youbike_patterns.layout import DataLayout

logger = logging.getLogger(__name__)

AM, PM = "am_peak", "pm_peak"

VERDICT_WITHDRAWN = "withdrawn"
WITHDRAWN_REASON = (
    "circular: the station types are named from their AM and PM arrival shares, so the "
    "AM-PM contrast in trips ending at those types is built into the labels"
)


def daily_group_counts(
    daily: pd.DataFrame, groups: pd.Series, hours: pd.DataFrame, split: str
) -> pd.DataFrame:
    """Workday trips per date, period and destination group for one split.

    Returns a frame indexed by date with columns ``(period, group)``.
    """
    days = hours.drop_duplicates("date").set_index("date")[["split", "day_type"]]
    frame = daily.join(days, on="date")
    frame = frame[(frame["split"] == split) & (frame["day_type"] == "workday")]
    frame = frame[frame["period"].isin([AM, PM])]
    frame = frame.assign(group=frame["dest_id"].map(groups)).dropna(subset=["group"])
    return frame.pivot_table(
        index="date", columns=["period", "group"], values="trips", aggfunc="sum", fill_value=0
    )


def share_difference(table: pd.DataFrame, group: str, first: str, second: str) -> float:
    """share(group | first period) - share(group | second period), pooled over days."""

    def share(period: str) -> float:
        block = table[period] if period in table.columns.get_level_values(0) else None
        if block is None or block.to_numpy().sum() == 0:
            return float("nan")
        group_total = block[group].sum() if group in block.columns else 0
        return float(group_total / block.to_numpy().sum())

    return share(first) - share(second)


def contrast(
    table: pd.DataFrame,
    group: str,
    first: str,
    second: str,
    resamples: int,
    level: float,
    seed: int,
) -> dict:
    point = share_difference(table, group, first, second)
    low, high = bootstrap_ci(
        table,
        lambda sample: share_difference(sample, group, first, second),
        resamples=resamples,
        level=level,
        seed=seed,
    )
    return {"estimate": point, "ci_low": low, "ci_high": high, "workdays": len(table)}


def period_shares(table: pd.DataFrame) -> pd.DataFrame:
    totals = table.T.groupby(level=["period", "group"]).sum().sum(axis=1)
    shares = totals / totals.groupby(level="period").transform("sum")
    return shares.rename("share").reset_index()


def run_commute(config: Config) -> dict:
    layout = DataLayout(config.paths)
    settings = config.commute
    daily = read_parquet(layout.counts("daily_destinations"))
    hours = read_parquet(layout.hours, columns=["date", "split", "day_type"])
    types = read_parquet(layout.station_types)
    stations = read_parquet(layout.stations, columns=["station_id", "tag_campus"])

    role_groups = types.set_index("station_id")["role_group"]
    campus = stations.set_index("station_id")["tag_campus"].map(
        {True: "campus_name", False: "other_name"}
    )

    results: dict[str, dict] = {}
    share_tables = []
    for split in config.splits:
        table = daily_group_counts(daily, role_groups, hours, split.name)
        name_table = daily_group_counts(daily, campus, hours, split.name)
        kwargs = {
            "resamples": settings.bootstrap_resamples,
            "level": settings.confidence_level,
            "seed": config.random_seed,
        }
        results[split.name] = {
            "work_effect": contrast(table, ROLE_GROUP_WORK, AM, PM, **kwargs),
            "home_effect": contrast(table, ROLE_GROUP_HOME, PM, AM, **kwargs),
            "campus_name_effect": contrast(name_table, "campus_name", AM, PM, **kwargs),
            "typed_trip_coverage": _coverage(daily, role_groups, hours, split.name),
        }
        share_tables.append(period_shares(table).assign(split=split.name))
        logger.info(
            "H2 %s: work effect %+.3f, home effect %+.3f",
            split.name,
            results[split.name]["work_effect"]["estimate"],
            results[split.name]["home_effect"]["estimate"],
        )

    shares = pd.concat(share_tables, ignore_index=True)
    layout.paths.tables.mkdir(parents=True, exist_ok=True)
    write_csv(shares, layout.table("h2_destination_shares"))

    test = results["test"]
    supported = test["work_effect"]["ci_low"] > 0 and test["home_effect"]["ci_low"] > 0
    if settings.withdrawn:
        verdict = VERDICT_WITHDRAWN
    else:
        verdict = "supported" if supported else "not supported"
    metrics = {
        "hypothesis": "H2: Morning riders head to offices and campuses; evening riders to homes.",
        "definition": {
            "work_effect": "share(AM trips -> office/campus) - share(PM trips -> office/campus)",
            "home_effect": "share(PM trips -> residential) - share(AM trips -> residential)",
            "campus_name_effect": "share(AM -> school-named) - share(PM -> school-named)",
            "periods": {"am_peak": config.periods.am_peak, "pm_peak": config.periods.pm_peak},
            "confidence_level": settings.confidence_level,
            "bootstrap": f"{settings.bootstrap_resamples} workday-level resamples",
        },
        "splits": results,
        "verdict": verdict,
    }
    if settings.withdrawn:
        metrics["withdrawn"] = {"reason": WITHDRAWN_REASON, "replacement": settings.replacement}
    write_json(metrics, layout.metrics("h2_commute"))
    logger.info("H2 %s", metrics["verdict"])
    return metrics


def _coverage(daily: pd.DataFrame, groups: pd.Series, hours: pd.DataFrame, split: str) -> float:
    days = hours.drop_duplicates("date").set_index("date")[["split", "day_type"]]
    frame = daily.join(days, on="date")
    frame = frame[(frame["split"] == split) & (frame["day_type"] == "workday")]
    frame = frame[frame["period"].isin([AM, PM])]
    typed = frame["dest_id"].isin(groups.index)
    total = frame["trips"].sum()
    return float(frame.loc[typed, "trips"].sum() / total) if total else float(np.nan)
