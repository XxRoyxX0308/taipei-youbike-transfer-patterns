"""H4 - A few station-to-station trips carry a large share of all trips.

Method
------
Station pairs (origin != destination) are counted per split by the MapReduce job.
Concentration is summarised by the share of trips carried by the top x% of observed
pairs, the Gini coefficient and the Lorenz curve.

Concentration alone could simply reflect that some stations are busy. A null model
therefore redistributes the same number of trips over origin-destination cells in
proportion to ``departures(origin) x arrivals(destination)`` (independent choice of
origin and destination), and the same top-x% share is computed on that sample.

H4 holds on the test split if the top ``top_pair_fraction`` of pairs carries at least
``min_top_share`` of trips *and* more than under the null model. Corridor stability
across splits is reported as the overlap of the top-N corridor sets and the rank
correlation of pair counts.
"""

from __future__ import annotations

import logging

import numpy as np
import pandas as pd
from scipy.stats import spearmanr

from youbike_patterns.analysis.stats import gini, lorenz_curve, top_share
from youbike_patterns.config import Config
from youbike_patterns.io import read_parquet, write_csv, write_json
from youbike_patterns.layout import DataLayout

logger = logging.getLogger(__name__)


def pair_counts(od: pd.DataFrame, split: str, include_round_trips: bool = False) -> pd.Series:
    frame = od[od["split"] == split]
    if not include_round_trips:
        frame = frame[frame["origin_id"] != frame["dest_id"]]
    return frame.groupby(["origin_id", "dest_id"])["trips"].sum().sort_values(ascending=False)


def null_model_sample(counts: pd.Series, seed: int) -> np.ndarray:
    """Trips redistributed with origin and destination chosen independently.

    Same-station cells are excluded so the null is comparable with the observed pairs.
    """
    departures = counts.groupby(level="origin_id").sum()
    arrivals = counts.groupby(level="dest_id").sum()
    # Float before the product: int32 counts overflow for busy station pairs.
    weights = np.outer(departures.to_numpy(dtype=float), arrivals.to_numpy(dtype=float))
    same = departures.index.to_numpy()[:, None] == arrivals.index.to_numpy()[None, :]
    weights[same] = 0.0
    probabilities = (weights / weights.sum()).ravel()
    rng = np.random.default_rng(seed)
    sample = rng.multinomial(int(counts.sum()), probabilities)
    return sample[sample > 0]


def concentration(values: np.ndarray, fractions: tuple[float, ...]) -> dict:
    return {
        "pairs": len(values),
        "trips": int(np.sum(values)),
        "gini": gini(values),
        "top_shares": {f"{f:g}": top_share(values, f) for f in fractions},
    }


def jaccard(a: set, b: set) -> float:
    return len(a & b) / len(a | b) if a | b else float("nan")


def run_corridors(config: Config) -> dict:
    layout = DataLayout(config.paths)
    settings = config.corridors
    od = read_parquet(layout.counts("od_pairs"))
    stations = read_parquet(
        layout.stations, columns=["station_id", "name", "name_en", "latitude", "longitude"]
    )

    fractions = tuple(sorted({*settings.reported_top_fractions, settings.top_pair_fraction}))
    results: dict[str, dict] = {}
    counts_by_split: dict[str, pd.Series] = {}
    lorenz_frames = []
    for split in config.splits:
        counts = pair_counts(od, split.name)
        counts_by_split[split.name] = counts
        null = null_model_sample(counts, config.random_seed)
        all_counts = pair_counts(od, split.name, include_round_trips=True)
        results[split.name] = {
            "observed": concentration(counts.to_numpy(), fractions),
            "null_model": concentration(null, fractions),
            "round_trip_share": float(1 - counts.sum() / all_counts.sum()),
        }
        lorenz_frames.append(
            lorenz_curve(counts.to_numpy()).assign(split=split.name, model="observed")
        )
        lorenz_frames.append(lorenz_curve(null).assign(split=split.name, model="null_model"))
        logger.info(
            "H4 %s: %d pairs, top %g%% carry %.1f%% (null %.1f%%)",
            split.name,
            len(counts),
            100 * settings.top_pair_fraction,
            100 * results[split.name]["observed"]["top_shares"][f"{settings.top_pair_fraction:g}"],
            100
            * results[split.name]["null_model"]["top_shares"][f"{settings.top_pair_fraction:g}"],
        )

    top_n = settings.stability_top_n
    top_sets = {name: set(counts.index[:top_n]) for name, counts in counts_by_split.items()}
    learn = counts_by_split["learn"]
    stability = {}
    for other in ("validate", "test"):
        union = learn.index.union(counts_by_split[other].index)
        rho = spearmanr(
            learn.reindex(union, fill_value=0), counts_by_split[other].reindex(union, fill_value=0)
        ).statistic
        stability[f"learn_vs_{other}"] = {
            f"top_{top_n}_jaccard": jaccard(top_sets["learn"], top_sets[other]),
            "spearman_all_pairs": float(rho),
        }

    _write_corridor_table(counts_by_split, stations, layout, config)
    layout.paths.tables.mkdir(parents=True, exist_ok=True)
    write_csv(pd.concat(lorenz_frames, ignore_index=True), layout.table("h4_lorenz"))

    key = f"{settings.top_pair_fraction:g}"
    test = results["test"]
    supported = (
        test["observed"]["top_shares"][key] >= settings.min_top_share
        and test["observed"]["top_shares"][key] > test["null_model"]["top_shares"][key]
    )
    metrics = {
        "hypothesis": "H4: A few station-to-station trips carry a large share of all trips.",
        "definition": {
            "pairs": "ordered (origin, destination) station pairs with origin != destination",
            "criterion": (
                f"top {settings.top_pair_fraction:.0%} of observed pairs carry >= "
                f"{settings.min_top_share:.0%} of trips and more than the null model"
            ),
            "null_model": (
                "multinomial trips with P(o,d) proportional to departures(o) x arrivals(d)"
            ),
        },
        "splits": results,
        "stability": stability,
        "verdict": "supported" if supported else "not supported",
    }
    write_json(metrics, layout.metrics("h4_corridors"))
    logger.info("H4 %s", metrics["verdict"])
    return metrics


def _write_corridor_table(
    counts_by_split: dict[str, pd.Series],
    stations: pd.DataFrame,
    layout: DataLayout,
    config: Config,
) -> None:
    """Top corridors of the full year (all splits) with names and coordinates."""
    combined = pd.concat(counts_by_split.values()).groupby(level=[0, 1]).sum()
    top = combined.sort_values(ascending=False).head(
        max(500, config.visualization.corridor_map_top_n)
    )
    table = top.rename("trips").reset_index()
    table["share_of_trips"] = table["trips"] / combined.sum()
    info = stations.set_index("station_id")
    for end, column in (("origin", "origin_id"), ("dest", "dest_id")):
        table = table.join(info.add_prefix(f"{end}_"), on=column)
    table.insert(0, "rank", np.arange(1, len(table) + 1))
    write_csv(table, layout.table("h4_top_corridors"))
