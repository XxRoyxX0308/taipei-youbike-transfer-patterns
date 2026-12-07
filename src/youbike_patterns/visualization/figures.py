"""Static figures (PNG) for the report and README.

Each function reads the tables and metrics written by the analysis stage, so figures
can be re-rendered without re-running any analysis.
"""

from __future__ import annotations

import logging

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.ticker import PercentFormatter

from youbike_patterns.config import Config
from youbike_patterns.io import read_json, read_parquet
from youbike_patterns.layout import DataLayout
from youbike_patterns.visualization.style import INK, INK_SECONDARY, MUTED, SERIES, save, titled

logger = logging.getLogger(__name__)

SPLIT_ORDER = ("learn", "validate", "test")
SPLIT_LABELS = {
    "learn": "Learn (Jan-Jun)",
    "validate": "Validate (Jul-Sep)",
    "test": "Test (Oct-Dec)",
}


def type_profiles(layout: DataLayout, profiles: pd.DataFrame) -> None:
    """Small multiples: one row per type, workday / day-off columns, departures vs arrivals."""
    types = profiles[["type_id", "type_label"]].drop_duplicates().sort_values("type_id")
    fig, axes = plt.subplots(
        len(types),
        2,
        figsize=(8.0, 1.75 * len(types) + 0.8),
        sharex=True,
        sharey=True,
        squeeze=False,
    )
    peak = profiles["share"].max()
    for row, (type_id, label) in enumerate(types.itertuples(index=False)):
        for col, day_type in enumerate(("workday", "day_off")):
            ax = axes[row, col]
            for color, role in zip(SERIES, ("departures", "arrivals"), strict=False):
                part = profiles[
                    (profiles["type_id"] == type_id)
                    & (profiles["day_type"] == day_type)
                    & (profiles["role"] == role)
                ].sort_values("hour")
                ax.plot(part["hour"], part["share"], color=color, label=role.capitalize())
            ax.set_ylim(0, peak * 1.1)
            ax.yaxis.set_major_formatter(PercentFormatter(1.0, decimals=0))
            if row == 0:
                ax.set_title("Workdays" if day_type == "workday" else "Days off", fontsize=9)
            if col == 0:
                ax.set_ylabel(
                    f"T{type_id}: {label}",
                    rotation=0,
                    ha="right",
                    va="center",
                    color=INK,
                    fontsize=9,
                )
    for ax in axes[-1]:
        ax.set_xlabel("Hour of day")
        ax.set_xticks(range(6, 25, 3))
    handles, labels = axes[0, 0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper right", ncol=2, bbox_to_anchor=(0.98, 1.0))
    fig.suptitle(
        "Station types: share of a station's trips by hour",
        x=0.02,
        ha="left",
        fontweight="semibold",
        fontsize=10,
        color=INK,
    )
    fig.tight_layout(rect=(0, 0, 1, 0.97))
    save(fig, layout.figure("h1_type_profiles"))


def type_map_small_multiples(
    layout: DataLayout, types: pd.DataFrame, all_stations: pd.DataFrame
) -> None:
    """One panel per station type: that type's stations highlighted over all others."""
    labels = types[["type_id", "type_label"]].drop_duplicates().sort_values("type_id")
    n = len(labels)
    cols = 2 if n in (2, 4) else min(3, n)
    rows = int(np.ceil(n / cols))
    fig, axes = plt.subplots(rows, cols, figsize=(3.3 * cols, 3.5 * rows), squeeze=False)
    context = all_stations.dropna(subset=["latitude", "longitude"])
    for ax, (type_id, label) in zip(axes.ravel(), labels.itertuples(index=False), strict=False):
        ax.scatter(context["longitude"], context["latitude"], s=2, color=MUTED, linewidths=0)
        members = types[types["type_id"] == type_id]
        ax.scatter(
            members["longitude"],
            members["latitude"],
            s=9,
            color=SERIES[0],
            edgecolors="white",
            linewidths=0.4,
        )
        ax.set_title(f"T{type_id}: {label} ({len(members)} stations)", fontsize=9)
        ax.set_aspect(1 / np.cos(np.radians(25.05)))
        ax.set_xticks([])
        ax.set_yticks([])
        ax.grid(False)
        for spine in ax.spines.values():
            spine.set_visible(False)
        ax.set_xlim(121.45, 121.67)
        ax.set_ylim(24.96, 25.16)
    for ax in axes.ravel()[n:]:
        ax.set_visible(False)
    fig.suptitle(
        "Where each station type is (learn split, Jan-Jun 2023)",
        x=0.02,
        ha="left",
        fontweight="semibold",
        fontsize=10,
        color=INK,
    )
    fig.tight_layout(rect=(0, 0, 1, 0.94))
    save(fig, layout.figure("h1_station_type_map"))


def rain_effect(layout: DataLayout, metrics: dict) -> None:
    """H3 change per split with its interval, next to the dry-vs-dry placebo."""
    fig, ax = plt.subplots(figsize=(6.4, 3.4))
    x = np.arange(len(SPLIT_ORDER))
    effects = [metrics["splits"][split]["overall"] for split in SPLIT_ORDER]
    change = np.array([e["change"] for e in effects])
    ax.errorbar(
        x - 0.1,
        change,
        yerr=[change - [e["ci_low"] for e in effects], [e["ci_high"] for e in effects] - change],
        fmt="o",
        color=SERIES[0],
        elinewidth=2,
        markeredgecolor="white",
        markeredgewidth=2,
        label="Rainy vs matched dry hours (95% CI)",
    )
    placebo = [metrics["splits"][split]["placebo_dry_vs_dry"]["change"] for split in SPLIT_ORDER]
    ax.plot(x + 0.1, placebo, "o", color=MUTED, label="Placebo: dry vs dry hours")
    ax.axhline(0, color=INK_SECONDARY, linewidth=1)
    ax.set_xticks(x, [SPLIT_LABELS[split] for split in SPLIT_ORDER])
    ax.yaxis.set_major_formatter(PercentFormatter(1.0, decimals=0))
    ax.set_ylabel("Change in rentals")
    ax.legend(loc="lower right")
    titled(
        ax,
        "H3: rentals fall in rainy hours",
        "Rainy hours vs dry hours with the same hour of day and day type, within two weeks",
    )
    save(fig, layout.figure("h3_rain_effect"))


def concentration(layout: DataLayout, metrics: dict) -> None:
    """H4: share of trips carried by the busiest pairs, observed vs both null models."""
    test = metrics["splits"]["test"]
    fractions = sorted(test["observed"]["top_shares"], key=float)
    series = (
        ("Observed", test["observed"]),
        ("Null: gravity (sizes + distance)", test["null_models"]["gravity"]),
        ("Null: independent ends", test["null_models"]["independent"]),
    )
    fig, ax = plt.subplots(figsize=(7.2, 3.6))
    x = np.arange(len(fractions))
    width = 0.27
    for i, (color, (label, values)) in enumerate(zip(SERIES, series, strict=False)):
        ax.bar(
            x + (i - 1) * width,
            [values["top_shares"][f] for f in fractions],
            width,
            color=color,
            label=label,
        )
    ax.set_xticks(x, [f"Top {float(f):.1%}" for f in fractions])
    ax.yaxis.set_major_formatter(PercentFormatter(1.0, decimals=0))
    ax.set_ylabel("Share of trips")
    ax.legend(loc="upper left")
    titled(
        ax,
        "H4: busy pairs carry more than size and distance predict",
        "Test split (Oct-Dec 2023); null models carry the same number of trips",
    )
    save(fig, layout.figure("h4_concentration"))


def corridor_map(
    layout: DataLayout, corridors: pd.DataFrame, all_stations: pd.DataFrame, top_n: int
) -> None:
    top = corridors.dropna(subset=["origin_latitude", "dest_latitude"]).head(top_n)
    fig, ax = plt.subplots(figsize=(6.4, 6.4))
    context = all_stations.dropna(subset=["latitude", "longitude"])
    ax.scatter(context["longitude"], context["latitude"], s=2, color=MUTED, linewidths=0)
    widths = 0.6 + 3.4 * (top["trips"] / top["trips"].max())
    for row, width in zip(top.itertuples(index=False), widths, strict=False):
        ax.plot(
            [row.origin_longitude, row.dest_longitude],
            [row.origin_latitude, row.dest_latitude],
            color=SERIES[0],
            linewidth=width,
            alpha=0.75,
        )
    ax.set_aspect(1 / np.cos(np.radians(25.05)))
    ax.set_xlim(121.45, 121.67)
    ax.set_ylim(24.96, 25.16)
    ax.set_xticks([])
    ax.set_yticks([])
    ax.grid(False)
    for spine in ax.spines.values():
        spine.set_visible(False)
    share = top["share_of_trips"].sum()
    titled(
        ax,
        f"The {top_n} busiest station-to-station corridors",
        f"Line width proportional to trips; together {share:.1%} of all 2023 "
        "station-to-station trips",
    )
    save(fig, layout.figure("h4_corridor_map"))


def render_figures(config: Config) -> None:
    layout = DataLayout(config.paths)
    type_profiles(layout, pd.read_csv(layout.table("h1_type_profiles")))
    stations = read_parquet(layout.stations)
    used = stations[stations["used_in_2023"]]
    type_map_small_multiples(layout, read_parquet(layout.station_types), used)
    rain_effect(layout, read_json(layout.metrics("h3_rain")))
    concentration(layout, read_json(layout.metrics("h4_corridors")))
    corridors = pd.read_csv(layout.table("h4_top_corridors"))
    corridor_map(layout, corridors, used, config.corridors.corridor_map_top_n)
    logger.info("Figures written to %s", layout.paths.figures)
