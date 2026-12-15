"""EXPLORATORY: H3 with each station's nearest rain gauge.

Rules: ``research/rain_gauges/analysis_plan_nearest_gauge.md`` as committed in 8e7d574 and
the decisions in ``research/rain_gauges/results/run_log.txt``. The logic is ported unchanged
from ``research/rain_gauges/06_run_nearest_gauge_h3.py``, which produced the committed
results; ``tests/test_reproduction.py`` checks that this module reproduces them exactly.

The citywide H3 (``rain``, version A) stays the main result. This analysis has no pass or
fail; every output is labelled EXPLORATORY.

* An **area** is the set of typed stations that share a nearest gauge.
* Rainy, dry and missing hours follow ``organize.local_context.rain_flags``.
* Each rainy area-hour is matched to dry hours of the same area, hour of day, day type
  and split within +/- 14 days (at least 3 matches), as in the main H3.
* Pooled change: exp(mean over areas, weighted by Jan-Jun departures, of the area mean
  log ratio) - 1. Interval: whole calendar dates resampled for the whole city.
* Version B uses 466920 for every area; version C uses the nearest gauge. C minus B is
  the effect of changing the gauge.
"""

from __future__ import annotations

import logging

import numpy as np
import pandas as pd

from youbike_patterns.config import Config
from youbike_patterns.io import read_json, write_json
from youbike_patterns.layout import DataLayout
from youbike_patterns.organize.local_context import (
    rain_flags,
    read_gauge_readings,
    read_station_gauges,
)

logger = logging.getLogger(__name__)

PLAN_COMMIT = "8e7d574"
OUTAGE_DATE = pd.Timestamp("2023-08-03")  # validate is also reported without it (H3-3)
SPLITS = ("learn", "validate", "test")


def match(
    frame: pd.DataFrame, treated: pd.Series, control: pd.Series, window_days: int, min_controls: int
) -> pd.DataFrame:
    keys = ["hour_of_day", "day_type", "split"]
    cols = [*keys, "hour_start", "date", "rentals"]
    t, c = frame.loc[treated, cols], frame.loc[control, cols]
    pairs = t.merge(c, on=keys, suffixes=("", "_control"))
    gap = (pairs["date_control"] - pairs["date"]).abs()
    pairs = pairs[
        (gap <= pd.Timedelta(days=window_days))
        & (pairs["hour_start"] != pairs["hour_start_control"])
    ]
    summary = pairs.groupby("hour_start").agg(
        control_rentals=("rentals_control", "mean"), controls=("rentals_control", "size")
    )
    out = t.join(summary, on="hour_start", how="inner")
    out = out[out["controls"] >= min_controls].reset_index(drop=True)
    out["log_ratio"] = np.log((out["rentals"] + 1.0) / (out["control_rentals"] + 1.0))
    return out


def pooled(rows: pd.DataFrame, weights: pd.Series) -> float:
    if rows.empty:
        return float("nan")
    means = rows.groupby("area")["log_ratio"].mean()
    w = weights.loc[means.index]
    return float(np.expm1((means * w).sum() / w.sum()))  # weights rescaled over areas present


def bootstrap(
    rows: pd.DataFrame, weights: pd.Series, resamples: int, level: float, seed: int
) -> list[float] | None:
    if rows.empty:
        return None
    rng = np.random.default_rng(seed)
    dates = np.sort(rows["date"].unique())
    codes = pd.Categorical(rows["date"], categories=dates).codes
    area_codes, areas = pd.factorize(rows["area"])
    lr = rows["log_ratio"].to_numpy()
    w = weights.loc[areas].to_numpy()
    # Per (date, area) sums and counts, so each resample is a weighted count of dates.
    n_d, n_a = len(dates), len(areas)
    s = np.zeros((n_d, n_a))
    n = np.zeros((n_d, n_a))
    np.add.at(s, (codes, area_codes), lr)
    np.add.at(n, (codes, area_codes), 1)
    out = np.empty(resamples)
    for b in range(resamples):
        mult = np.bincount(rng.integers(0, n_d, size=n_d), minlength=n_d)
        tot_s, tot_n = mult @ s, mult @ n
        present = tot_n > 0
        means = tot_s[present] / tot_n[present]
        out[b] = np.expm1((means * w[present]).sum() / w[present].sum())
    if level != 0.95:  # the plan fixes a 95% interval; keep the exact quantiles it used
        raise ValueError(f"nearest-gauge H3 is planned with a 95% interval, not {level}")
    low, high = np.quantile(out, [0.025, 0.975])
    return [float(low), float(high)]


def build(layout: DataLayout) -> dict:
    hours = pd.read_parquet(
        layout.hours, columns=["hour_start", "date", "hour_of_day", "day_type", "split"]
    )
    hours["hour_start"] = hours["hour_start"].astype("datetime64[us]")
    gauges = read_gauge_readings(layout.gauge_precipitation, hours["hour_start"])
    if gauges.isna().all(axis=1).any():
        raise ValueError("some hours of hours.parquet have no CODiS row")

    area_of = read_station_gauges(layout.station_gauges)
    counts = pd.read_parquet(
        layout.counts("station_hour"), columns=["station_id", "hour_start", "departures"]
    )
    counts["station_id"] = counts["station_id"].astype(str)
    counts = counts[counts["station_id"].isin(area_of.index)]
    counts["area"] = counts["station_id"].map(area_of)
    counts["hour_start"] = counts["hour_start"].astype("datetime64[us]")
    by_area = counts.groupby(["area", "hour_start"])["departures"].sum()

    areas = sorted(area_of.unique())
    stations = area_of.value_counts()
    frames = {}
    for area in areas:
        f = hours.copy()
        f["rentals"] = (
            by_area.get(area, pd.Series(dtype=float))
            .reindex(f["hour_start"], fill_value=0)
            .to_numpy(dtype=float)
        )
        frames[area] = f
    learn = hours["split"].to_numpy() == "learn"
    learn_dep = pd.Series({a: frames[a]["rentals"].to_numpy()[learn].sum() for a in areas})
    weights = learn_dep / learn_dep.sum()
    return {
        "hours": hours,
        "gauges": gauges,
        "frames": frames,
        "areas": areas,
        "stations": stations,
        "weights": weights,
    }


def run_version(
    data: dict, version: str, config: Config, drop_date: pd.Timestamp | None = None
) -> dict:
    hours, gauges = data["hours"], data["gauges"]
    reference = config.weather_source.station_id
    start, end = config.periods.service_hours
    window, minimum = config.rain.matching_window_days, config.rain.min_matched_dry_hours
    in_service = hours["hour_of_day"].between(start, end - 1) & (hours["split"] != "unassigned")
    keep = pd.Series(True, index=hours.index) if drop_date is None else hours["date"] != drop_date
    matched, placebo, check = [], [], {}
    for area in data["areas"]:
        gauge = area if version == "C" else reference
        fl = rain_flags(
            gauges[gauge].reset_index(drop=True),
            gauges[reference].reset_index(drop=True),
            config.weather.rain_threshold_mm,
            config.weather.dry_buffer_hours,
        )
        f = data["frames"][area]
        rainy = in_service & keep & fl["rainy"]
        dry = in_service & keep & fl["dry"]
        m = match(f, rainy, dry, window, minimum)
        m["area"] = area
        matched.append(m)
        pl = match(f, dry, dry, window, minimum)
        pl["area"] = area
        placebo.append(pl)
        check[area] = {
            s: {
                "rainy_hours_in_service": int((rainy & (hours["split"] == s)).sum()),
                "with_3_dry_matches": int((m["split"] == s).sum()),
            }
            for s in SPLITS
        }
        for s in SPLITS:
            check[area][s]["lost"] = (
                check[area][s]["rainy_hours_in_service"] - check[area][s]["with_3_dry_matches"]
            )
    return {
        "matched": pd.concat(matched, ignore_index=True),
        "placebo": pd.concat(placebo, ignore_index=True),
        "check": check,
    }


def summarise(run: dict, data: dict, split: str, config: Config) -> dict:
    rows = run["matched"][run["matched"]["split"] == split]
    pl = run["placebo"][run["placebo"]["split"] == split]
    per_area = {}
    for area in data["areas"]:
        a = rows[rows["area"] == area]
        per_area[area] = {
            "stations": int(data["stations"][area]),
            "weight_jan_jun": float(data["weights"][area]),
            "rainy_hours_matched": len(a),
            "rainy_days": int(a["date"].nunique()),
            "effect": float(np.expm1(a["log_ratio"].mean())) if len(a) else None,
        }
    settings = config.rain
    return {
        "label": "EXPLORATORY",
        "pooled_change": pooled(rows, data["weights"]),
        "ci_95": bootstrap(
            rows,
            data["weights"],
            settings.bootstrap_resamples,
            settings.confidence_level,
            config.random_seed,
        ),
        "rainy_hours_matched": len(rows),
        "rainy_days": int(rows["date"].nunique()),
        "areas_with_rainy_hours": int(rows["area"].nunique()),
        "placebo_dry_vs_dry": {"hours": len(pl), "pooled_change": pooled(pl, data["weights"])},
        "per_area_descriptive": per_area,
    }


def compute_nearest_gauge(config: Config) -> dict:
    layout = DataLayout(config.paths)
    data = build(layout)
    out: dict = {
        "label": "EXPLORATORY",
        "version_A_published": read_json(layout.metrics("h3_rain"))["splits"],
        "weights_jan_jun": data["weights"].to_dict(),
        "versions": {},
        "pre_run_check": {},
    }
    for version in ("B", "C"):
        run = run_version(data, version, config)
        out["pre_run_check"][version] = run["check"]
        out["versions"][version] = {s: summarise(run, data, s, config) for s in SPLITS}
    out["validate_without_2023_08_03"] = {
        v: summarise(run_version(data, v, config, OUTAGE_DATE), data, "validate", config)
        for v in ("B", "C")
    }
    return out


def run_rain_local(config: Config) -> dict:
    layout = DataLayout(config.paths)
    metrics = {
        "hypothesis": "H3 (EXPLORATORY): riding drops in rainy hours, measured at each "
        "station's nearest rain gauge.",
        "plan": {
            "document": "research/rain_gauges/analysis_plan_nearest_gauge.md",
            "commit": PLAN_COMMIT,
        },
        "main_result_not_replaced": "Citywide H3 (reports/metrics/h3_rain.json)",
        **compute_nearest_gauge(config),
    }
    write_json(metrics, layout.metrics("h3_nearest_gauge"))
    test = metrics["versions"]["C"]["test"]
    logger.info(
        "H3 nearest gauge (EXPLORATORY), test: %+.1f%% [%+.1f%%, %+.1f%%]",
        100 * test["pooled_change"],
        100 * test["ci_95"][0],
        100 * test["ci_95"][1],
    )
    return metrics
