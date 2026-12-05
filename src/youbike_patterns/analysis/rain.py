"""H3 - Riding drops in rainy hours compared with similar dry hours.

Method
------
Each rainy hour (>= ``weather.rain_threshold_mm``) inside service hours is matched to
dry hours (no rain or trace in that hour or the preceding buffer hours) that share
its hour of day and day type, fall within +/- ``matching_window_days`` and belong to
the same split. Matching on hour of day and day type removes the daily and weekly
cycles; the window keeps seasonal and school-term effects comparable.

For each rainy hour the effect is ``log((rentals + 1) / (mean matched dry rentals + 1))``.
The reported change is ``exp(mean log ratio) - 1`` (a geometric-mean percentage).
Confidence intervals resample whole rainy *days*, since rainy hours cluster in time.

A placebo run treats each dry hour as if it were rainy and matches it to *other* dry
hours; it should show no effect and checks that the matching itself is unbiased.

H3 holds if the upper confidence bound of the change is below zero on the test split.
"""

from __future__ import annotations

import logging

import numpy as np
import pandas as pd

from youbike_patterns.analysis.stats import bootstrap_ci
from youbike_patterns.config import Config
from youbike_patterns.io import read_parquet, write_csv, write_json
from youbike_patterns.layout import DataLayout

logger = logging.getLogger(__name__)


def match_controls(
    hours: pd.DataFrame,
    treated_mask: pd.Series,
    control_mask: pd.Series,
    window_days: int,
    min_controls: int,
) -> pd.DataFrame:
    """Attach the mean rentals of matched control hours to every treated hour.

    Args:
        hours: Hour table with ``hour_start``, ``date``, ``hour_of_day``, ``day_type``,
            ``split`` and ``rentals``.
        treated_mask: Hours to evaluate (e.g. rainy hours).
        control_mask: Hours eligible as controls (e.g. dry hours).
        window_days: Controls must lie within this many days of the treated hour.
        min_controls: Treated hours with fewer controls are dropped.

    Returns:
        Treated hours with ``control_rentals`` and ``controls`` columns.
    """
    keys = ["hour_of_day", "day_type", "split"]
    treated = hours.loc[treated_mask, [*keys, "hour_start", "date", "rentals"]]
    controls = hours.loc[control_mask, [*keys, "hour_start", "date", "rentals"]]
    pairs = treated.merge(controls, on=keys, suffixes=("", "_control"))
    gap = (pairs["date_control"] - pairs["date"]).abs()
    pairs = pairs[
        (gap <= pd.Timedelta(days=window_days))
        & (pairs["hour_start"] != pairs["hour_start_control"])
    ]
    summary = pairs.groupby("hour_start").agg(
        control_rentals=("rentals_control", "mean"), controls=("rentals_control", "size")
    )
    matched = treated.join(summary, on="hour_start", how="inner")
    return matched[matched["controls"] >= min_controls].reset_index(drop=True)


def log_ratio(matched: pd.DataFrame) -> pd.Series:
    return np.log((matched["rentals"] + 1.0) / (matched["control_rentals"] + 1.0))


def percent_change(matched: pd.DataFrame) -> float:
    if matched.empty:
        return float("nan")
    return float(np.expm1(log_ratio(matched).mean()))


def summarise_effect(matched: pd.DataFrame, resamples: int, level: float, seed: int) -> dict:
    if matched.empty:
        return {"rainy_hours": 0, "rainy_days": 0, "change": None, "ci_low": None, "ci_high": None}
    low, high = bootstrap_ci(
        matched, percent_change, resamples=resamples, level=level, seed=seed, groups=matched["date"]
    )
    return {
        "rainy_hours": len(matched),
        "rainy_days": int(matched["date"].nunique()),
        "mean_rentals_rainy": float(matched["rentals"].mean()),
        "mean_rentals_matched_dry": float(matched["control_rentals"].mean()),
        "change": percent_change(matched),
        "ci_low": low,
        "ci_high": high,
    }


def run_rain(config: Config) -> dict:
    layout = DataLayout(config.paths)
    settings = config.rain
    hourly = read_parquet(layout.counts("hourly_rentals"))
    hours = read_parquet(layout.hours)
    frame = hours.merge(hourly[["hour_start", "rentals"]], on="hour_start", how="left")
    start, end = config.periods.service_hours
    in_service = frame["hour_of_day"].between(start, end - 1) & (frame["split"] != "unassigned")

    rainy = in_service & frame["is_rainy"]
    dry = in_service & frame["is_dry"]
    matched = match_controls(
        frame, rainy, dry, settings.matching_window_days, settings.min_matched_dry_hours
    )
    matched = matched.merge(
        frame[["hour_start", "precipitation_mm", "rain_intensity", "period"]], on="hour_start"
    )
    placebo = match_controls(
        frame, dry, dry, settings.matching_window_days, settings.min_matched_dry_hours
    )
    kwargs = {
        "resamples": settings.bootstrap_resamples,
        "level": settings.confidence_level,
        "seed": config.random_seed,
    }

    results: dict[str, dict] = {}
    breakdown_rows = []
    for split in config.splits:
        in_split = matched[matched["split"] == split.name]
        results[split.name] = {
            "overall": summarise_effect(in_split, **kwargs),
            "placebo_dry_vs_dry": {
                "hours": int((placebo["split"] == split.name).sum()),
                "change": percent_change(placebo[placebo["split"] == split.name]),
            },
        }
        for dimension in ("rain_intensity", "period", "day_type"):
            for value, group in in_split.groupby(dimension):
                effect = summarise_effect(group, **kwargs)
                breakdown_rows.append(
                    {"split": split.name, "dimension": dimension, "value": value, **effect}
                )
        logger.info(
            "H3 %s: %d rainy hours, change %+.1f%%",
            split.name,
            results[split.name]["overall"]["rainy_hours"],
            100 * (results[split.name]["overall"]["change"] or float("nan")),
        )

    layout.paths.tables.mkdir(parents=True, exist_ok=True)
    write_csv(pd.DataFrame(breakdown_rows), layout.table("h3_rain_breakdown"))
    write_csv(matched.assign(log_ratio=log_ratio(matched)), layout.table("h3_matched_hours"))

    test = results["test"]["overall"]
    supported = test["ci_high"] is not None and test["ci_high"] < 0
    metrics = {
        "hypothesis": "H3: Riding drops in rainy hours compared with similar dry hours.",
        "definition": {
            "rainy_hour": f"precipitation >= {config.weather.rain_threshold_mm} mm in the hour",
            "dry_hour": (
                "no rain or trace in the hour and the "
                f"{config.weather.dry_buffer_hours} hours before"
            ),
            "matching": (
                "same hour of day, day type and split; "
                f"within +/- {settings.matching_window_days} days; "
                f">= {settings.min_matched_dry_hours} dry matches"
            ),
            "effect": "exp(mean log((rentals+1)/(matched dry mean+1))) - 1",
            "confidence_level": settings.confidence_level,
            "bootstrap": f"{settings.bootstrap_resamples} rainy-day cluster resamples",
        },
        "splits": results,
        "verdict": "supported" if supported else "not supported",
    }
    write_json(metrics, layout.metrics("h3_rain"))
    logger.info("H3 %s", metrics["verdict"])
    return metrics
