"""Static figures (PNG) for the report and README.

Each function reads the tables and metrics written by the analysis stage, so figures
can be re-rendered without re-running any analysis.
"""

from __future__ import annotations

import logging

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.ticker import FuncFormatter, PercentFormatter

from youbike_patterns.config import Config
from youbike_patterns.io import read_json, read_parquet, write_csv
from youbike_patterns.layout import DataLayout
from youbike_patterns.visualization.style import (
    INK,
    INK_SECONDARY,
    MUTED,
    SERIES,
    save,
    titled,
)

logger = logging.getLogger(__name__)

SPLIT_ORDER = ("learn", "validate", "test")
SPLIT_LABELS = {
    "learn": "Learn (Jan-Jun)",
    "validate": "Validate (Jul-Sep)",
    "test": "Test (Oct-Dec)",
}


def _percentage_points(value: float, _pos: int) -> str:
    return f"{100 * value:+.0f} pp" if value else "0"


def _thousands(value: float, _pos: int) -> str:
    return f"{value / 1000:.0f}K" if abs(value) >= 10_000 else f"{value:,.0f}"


def hourly_overview(layout: DataLayout, table: pd.DataFrame) -> None:
    """Average rentals per hour of day, workdays vs days off."""
    fig, ax = plt.subplots(figsize=(7.2, 3.6))
    for color, (day_type, label) in zip(
        SERIES, (("workday", "Workdays"), ("day_off", "Days off")), strict=False
    ):
        series = table[table["day_type"] == day_type]
        ax.plot(series["hour_of_day"], series["rentals_per_day"], color=color, label=label)
    ax.set_xticks(range(0, 24, 3))
    ax.set_xlim(-0.3, 23.3)
    ax.set_xlabel("Rent hour of day")
    ax.set_ylabel("Rentals per day")
    ax.yaxis.set_major_formatter(FuncFormatter(_thousands))
    ax.legend(loc="upper left")
    titled(
        ax,
        "When transfer riders rent",
        "Average YouBike rentals right after an MRT or bus ride, 2023",
    )
    save(fig, layout.figure("overview_hourly_rentals"))


def model_selection(layout: DataLayout, selection: pd.DataFrame, chosen_k: int) -> None:
    fig, ax = plt.subplots(figsize=(6.4, 3.4))
    for color, (column, label) in zip(
        SERIES,
        (
            ("learn_silhouette", "Silhouette (learn)"),
            ("validate_ari", "Stability ARI (learn vs validate)"),
        ),
        strict=False,
    ):
        ax.plot(
            selection["k"],
            selection[column],
            color=color,
            marker="o",
            label=label,
            markeredgecolor="white",
            markeredgewidth=2,
        )
    ax.axvline(chosen_k, color=MUTED, linewidth=1)
    ax.annotate(
        f"main k = {chosen_k}",
        (chosen_k, 0.55),
        xycoords=("data", "axes fraction"),
        xytext=(5, 0),
        textcoords="offset points",
        va="center",
        color=INK_SECONDARY,
        fontsize=8.5,
    )
    ax.set_xticks(selection["k"])
    ax.set_xlabel("Number of station types (k)")
    ax.set_ylabel("Score")
    ax.legend(loc="center right")
    titled(
        ax,
        "Choosing the number of station types",
        "k is a modelling choice; silhouette and stability are shown for every k",
    )
    save(fig, layout.figure("h1_model_selection"))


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


def commute_effects(layout: DataLayout, metrics: dict) -> None:
    rows = []
    for split in SPLIT_ORDER:
        for key, label in (
            ("work_effect", "AM - PM share to office/campus"),
            ("home_effect", "PM - AM share to residential"),
            ("campus_name_effect", "AM - PM share to school-named stations"),
        ):
            effect = metrics["splits"][split][key]
            rows.append({"split": split, "measure": label, **effect})
    frame = pd.DataFrame(rows)
    measures = frame["measure"].unique()
    fig, ax = plt.subplots(figsize=(7.4, 3.6))
    offsets = np.linspace(-0.22, 0.22, len(SPLIT_ORDER))
    for color, offset, split in zip(SERIES, offsets, SPLIT_ORDER, strict=False):
        part = frame[frame["split"] == split].set_index("measure").loc[measures]
        y = np.arange(len(measures)) + offset
        ax.errorbar(
            part["estimate"],
            y,
            xerr=[part["estimate"] - part["ci_low"], part["ci_high"] - part["estimate"]],
            fmt="o",
            color=color,
            ecolor=color,
            elinewidth=2,
            capsize=0,
            markeredgecolor="white",
            markeredgewidth=2,
            label=SPLIT_LABELS[split],
        )
    ax.axvline(0, color=INK_SECONDARY, linewidth=1)
    ax.set_yticks(range(len(measures)), measures)
    ax.invert_yaxis()
    ax.grid(axis="x")
    ax.grid(axis="y", visible=False)
    ax.xaxis.set_major_formatter(FuncFormatter(_percentage_points))
    ax.set_xlabel("Difference in share of workday peak-hour trips")
    ax.legend(loc="lower right")
    withdrawn = metrics["verdict"] == "withdrawn"
    subtitle = (
        f"Point estimates with {int(100 * metrics['definition']['confidence_level'])}% "
        "workday-bootstrap intervals"
        + ("; circular test, withdrawn: not evidence for H2" if withdrawn else "; > 0 supports H2")
    )
    if (frame["ci_high"] - frame["ci_low"]).max() < 0.01:
        subtitle += " (intervals are narrower than the dots)"
    title = (
        "H2 (withdrawn): destination-type shares by peak"
        if withdrawn
        else "H2: morning trips end at work, evening trips at home"
    )
    titled(ax, title, subtitle)
    save(fig, layout.figure("h2_commute_effects"))


def rain_effects(layout: DataLayout, breakdown: pd.DataFrame, metrics: dict) -> None:
    rows = []
    for split in SPLIT_ORDER:
        overall = metrics["splits"][split]["overall"]
        rows.append({"split": split, "dimension": "overall", "value": "All rainy hours", **overall})
    frame = pd.concat([pd.DataFrame(rows), breakdown[breakdown["dimension"] == "rain_intensity"]])
    categories = [
        "All rainy hours",
        *sorted(
            breakdown.loc[breakdown["dimension"] == "rain_intensity", "value"].unique(),
            key=lambda v: float(v.replace(">=", "").split("-")[0].split(" ")[0]),
        ),
    ]
    fig, ax = plt.subplots(figsize=(7.2, 3.6))
    offsets = np.linspace(-0.22, 0.22, len(SPLIT_ORDER))
    for color, offset, split in zip(SERIES, offsets, SPLIT_ORDER, strict=False):
        part = frame[frame["split"] == split].set_index("value").reindex(categories)
        x = np.arange(len(categories)) + offset
        ax.errorbar(
            x,
            part["change"],
            yerr=[part["change"] - part["ci_low"], part["ci_high"] - part["change"]],
            fmt="o",
            color=color,
            ecolor=color,
            elinewidth=2,
            capsize=0,
            markeredgecolor="white",
            markeredgewidth=2,
            label=SPLIT_LABELS[split],
        )
    ax.axhline(0, color=INK_SECONDARY, linewidth=1)
    ax.set_xticks(range(len(categories)), categories)
    ax.yaxis.set_major_formatter(PercentFormatter(1.0, decimals=0))
    ax.set_xlabel("Precipitation in the rent hour")
    ax.set_ylabel("Change vs matched dry hours")
    ax.legend(loc="upper right", ncol=3, bbox_to_anchor=(1.0, 0.93))
    titled(
        ax,
        "H3: rentals fall as rain gets heavier",
        "Rainy hours vs dry hours with the same hour of day and day type, within two weeks",
    )
    save(fig, layout.figure("h3_rain_effect"))


# Colour follows the entity: observed trips first, then the null models in the order
# they were introduced. Null models are dashed so the encoding never relies on hue alone.
H4_MODELS = (
    ("observed", "Observed station pairs", SERIES[0], "-"),
    ("independent_null", "Null: independent ends", SERIES[1], "--"),
    ("gravity_null", "Null: gravity (sizes + distance)", SERIES[2], "--"),
)


def _log_percent(value: float, _pos: int) -> str:
    return f"{100 * value:g}%"


def lorenz(
    layout: DataLayout,
    curves: pd.DataFrame,
    bands: pd.DataFrame,
    metrics: dict,
    fraction: float,
) -> None:
    """Concentration over station pairs (left) and trip length (right), test split."""
    test = curves[(curves["split"] == "test") & (curves["pair_share"] > 0)]
    fig, (ax, ax_length) = plt.subplots(1, 2, figsize=(10.2, 4.2), gridspec_kw={"wspace": 0.3})
    for model, label, color, style in H4_MODELS:
        part = test[test["model"] == model]
        ax.plot(part["pair_share"], part["trip_share"], color=color, linestyle=style, label=label)
    key = f"{fraction:g}"
    test_metrics = metrics["splits"]["test"]
    observed = test_metrics["observed"]["top_shares"][key]
    nulls = {
        model: values["top_shares"][key] for model, values in test_metrics["null_models"].items()
    }
    ax.axvline(fraction, color=MUTED, linewidth=1, zorder=0)
    ax.scatter(
        [fraction], [observed], s=40, color=SERIES[0], edgecolors="white", linewidths=2, zorder=3
    )
    ax.set_xscale("log")
    ax.set_xlim(1e-4, 1)
    ax.set_ylim(0, 1)
    ax.xaxis.set_major_formatter(FuncFormatter(_log_percent))
    ax.yaxis.set_major_formatter(PercentFormatter(1.0, decimals=0))
    ax.set_xlabel("Busiest share of station pairs (log scale)")
    ax.set_ylabel("Share of trips")
    ax.legend(loc="upper left")
    titled(
        ax,
        "H4: busy pairs carry more than size and distance predict",
        f"Test split; top {fraction:.0%} of pairs carry {observed:.0%} of trips "
        f"(gravity null {nulls['gravity']:.0%}, independent {nulls['independent']:.0%})",
    )

    part = bands[(bands["split"] == "test") & np.isfinite(bands["band_end_km"])]
    beyond = 1 - part["observed_share"].sum()
    middle = (part["band_start_km"] + part["band_end_km"]) / 2
    for model, label, color, style in H4_MODELS:
        ax_length.plot(middle, part[f"{model}_share"], color=color, linestyle=style, label=label)
    ax_length.set_xlim(0, part["band_end_km"].max())
    ax_length.set_ylim(0, None)
    ax_length.yaxis.set_major_formatter(PercentFormatter(1.0, decimals=0))
    ax_length.set_xlabel("Straight-line distance between stations (km)")
    ax_length.set_ylabel(f"Share of trips per {middle.diff().iloc[1]:g} km band")
    titled(
        ax_length,
        "Only the gravity null rides as far as people do",
        f"Distance decay fitted on learn, applied to test; {beyond:.1%} of trips are longer "
        f"than {part['band_end_km'].max():g} km",
    )
    save(fig, layout.figure("h4_lorenz"))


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


def hourly_overview_table(config: Config, layout: DataLayout) -> pd.DataFrame:
    hourly = read_parquet(layout.counts("hourly_rentals"))
    hours = read_parquet(layout.hours, columns=["hour_start", "date", "day_type", "hour_of_day"])
    frame = hourly.drop(
        columns=[c for c in hourly.columns if c not in {"hour_start", "rentals"}]
    ).merge(hours, on="hour_start")
    days = frame.groupby("day_type")["date"].nunique()
    table = frame.groupby(["day_type", "hour_of_day"], as_index=False)["rentals"].sum()
    table["rentals_per_day"] = table["rentals"] / table["day_type"].map(days)
    write_csv(table, layout.table("overview_hourly_rentals"))
    return table


def render_figures(config: Config) -> None:
    layout = DataLayout(config.paths)
    hourly_overview(layout, hourly_overview_table(config, layout))

    h1 = read_json(layout.metrics("h1_station_types"))
    model_selection(layout, pd.read_csv(layout.table("h1_model_selection")), h1["chosen_k"])
    type_profiles(layout, pd.read_csv(layout.table("h1_type_profiles")))
    stations = read_parquet(layout.stations)
    used = stations[stations["used_in_2023"]]
    type_map_small_multiples(layout, read_parquet(layout.station_types), used)

    commute_effects(layout, read_json(layout.metrics("h2_commute")))
    rain_effects(
        layout, pd.read_csv(layout.table("h3_rain_breakdown")), read_json(layout.metrics("h3_rain"))
    )
    lorenz(
        layout,
        pd.read_csv(layout.table("h4_lorenz")),
        pd.read_csv(layout.table("h4_distance_bands")),
        read_json(layout.metrics("h4_corridors")),
        config.corridors.top_pair_fraction,
    )
    corridor_map(
        layout,
        pd.read_csv(layout.table("h4_top_corridors")),
        used,
        min(100, config.visualization.corridor_map_top_n),
    )
    logger.info("Figures written to %s", layout.paths.figures)
