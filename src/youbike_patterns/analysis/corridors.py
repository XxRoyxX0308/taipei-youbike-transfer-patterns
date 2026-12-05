"""H4 - A few station-to-station trips carry a large share of all trips.

Method
------
Station pairs (origin != destination) are counted per split by the MapReduce job.
Concentration is summarised by the share of trips carried by the top x% of observed
pairs, the Gini coefficient and the Lorenz curve.

Concentration alone could simply reflect that some stations are busy, or that most
transfer trips are short. Two null models therefore redistribute the same number of
trips over origin-destination cells (same-station cells excluded), and the same
statistics are computed on ``null_replicates`` multinomial samples of each:

* **independent** (pre-registered): ``P(o, d)`` proportional to
  ``departures(o) x arrivals(d)``.
* **gravity** (robustness check, added after the first test-split evaluation): a
  doubly constrained gravity model ``T(o, d) = a(o) b(d) f(band(o, d))``. The factors
  ``a`` and ``b`` reproduce every station's departures and arrivals; ``f`` is a step
  function of straight-line distance in ``distance_band_km`` bands, fitted on the
  learn split so that the model reproduces its trip-length distribution, and then held
  fixed. This null already knows station sizes and how far people ride, so
  concentration beyond it points at specific corridors.

H4 holds on the test split if the top ``top_pair_fraction`` of pairs carries at least
``min_top_share`` of trips *and* more than every independent-null sample. The gravity
null is reported next to the verdict without changing it. Corridor stability across
splits is reported as the overlap of the top-N corridor sets and the rank correlation
of pair counts.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy.stats import spearmanr

from youbike_patterns.analysis.stats import gini, lorenz_curve, top_share
from youbike_patterns.config import Config
from youbike_patterns.io import read_parquet, write_csv, write_json
from youbike_patterns.layout import DataLayout

logger = logging.getLogger(__name__)

EARTH_RADIUS_KM = 6371.0088
NULL_MODELS = ("independent", "gravity")


def pair_counts(od: pd.DataFrame, split: str, include_round_trips: bool = False) -> pd.Series:
    frame = od[od["split"] == split]
    if not include_round_trips:
        frame = frame[frame["origin_id"] != frame["dest_id"]]
    return frame.groupby(["origin_id", "dest_id"])["trips"].sum().sort_values(ascending=False)


def haversine_km(
    lat1: np.ndarray, lon1: np.ndarray, lat2: np.ndarray, lon2: np.ndarray
) -> np.ndarray:
    """Great-circle distance in kilometres; inputs in degrees, broadcast like numpy."""
    lat1, lon1, lat2, lon2 = (np.radians(v) for v in (lat1, lon1, lat2, lon2))
    h = (
        np.sin((lat2 - lat1) / 2) ** 2
        + np.cos(lat1) * np.cos(lat2) * np.sin((lon2 - lon1) / 2) ** 2
    )
    return 2 * EARTH_RADIUS_KM * np.arcsin(np.sqrt(h))


def distance_band_edges(band_km: float, max_km: float) -> np.ndarray:
    """Band edges ``0, band, 2 x band, ..., max, inf`` in kilometres."""
    count = round(max_km / band_km)
    if count < 1 or not np.isclose(count * band_km, max_km):
        raise ValueError(f"max_band_km {max_km} is not a multiple of distance_band_km {band_km}")
    return np.append(np.linspace(0.0, max_km, count + 1).round(9), np.inf)


@dataclass(frozen=True)
class TripTable:
    """One split's trips as dense station x station arrays.

    Same-station cells are excluded everywhere: their band index is -1.
    """

    stations: pd.Index
    observed: np.ndarray
    distance_km: np.ndarray
    band: np.ndarray
    n_bands: int

    @property
    def cells(self) -> np.ndarray:
        return self.band >= 0

    @property
    def departures(self) -> np.ndarray:
        return self.observed.sum(axis=1)

    @property
    def arrivals(self) -> np.ndarray:
        return self.observed.sum(axis=0)

    @property
    def trips(self) -> int:
        return round(self.observed.sum())

    def band_totals(self, flows: np.ndarray) -> np.ndarray:
        cells = self.cells
        return np.bincount(self.band[cells], weights=flows[cells], minlength=self.n_bands)

    def mean_distance_km(self, flows: np.ndarray) -> float:
        return float((flows * self.distance_km).sum() / flows.sum())


def trip_table(counts: pd.Series, coordinates: pd.DataFrame, edges: np.ndarray) -> TripTable:
    """Arrange pair counts on the grid of all stations that appear in them.

    Args:
        counts: Trips indexed by (``origin_id``, ``dest_id``), origin != destination.
        coordinates: ``latitude`` and ``longitude`` indexed by station ID.
        edges: Distance band edges from :func:`distance_band_edges`.
    """
    origins = counts.index.get_level_values("origin_id")
    dests = counts.index.get_level_values("dest_id")
    if (origins == dests).any():
        raise ValueError("Same-station trips must be removed before building a trip table")
    stations = origins.unique().union(dests.unique())
    missing = stations.difference(coordinates.index)
    if len(missing):
        raise ValueError(f"{len(missing)} stations lack coordinates, e.g. {list(missing[:3])}")
    lat = coordinates.loc[stations, "latitude"].to_numpy(dtype=float)
    lon = coordinates.loc[stations, "longitude"].to_numpy(dtype=float)
    distance = haversine_km(lat[:, None], lon[:, None], lat[None, :], lon[None, :])
    band = np.digitize(distance, edges[1:-1]).astype(np.int16)
    np.fill_diagonal(band, -1)
    observed = np.zeros((len(stations), len(stations)))
    observed[stations.get_indexer(origins), stations.get_indexer(dests)] = counts.to_numpy(
        dtype=float
    )
    return TripTable(stations, observed, distance, band, len(edges) - 1)


def independent_null(table: TripTable) -> np.ndarray:
    """Expected trips when origin and destination are chosen independently."""
    # Float margins: an int32 outer product overflows for busy stations.
    expected = np.outer(table.departures, table.arrivals)
    expected[~table.cells] = 0.0
    return expected * (table.trips / expected.sum())


@dataclass(frozen=True)
class GravityFit:
    expected: np.ndarray
    deterrence: np.ndarray
    iterations: int
    misallocated_share: float


def _ratio(target: np.ndarray, fitted: np.ndarray) -> np.ndarray:
    return np.divide(target, fitted, out=np.zeros_like(fitted), where=fitted > 0)


def _misallocated(fitted: np.ndarray, target: np.ndarray) -> float:
    """Share of trips that would have to move for ``fitted`` to match ``target``."""
    return float(0.5 * np.abs(fitted - target).sum() / target.sum())


def fit_gravity(
    table: TripTable,
    deterrence: np.ndarray | None = None,
    *,
    max_iterations: int = 2000,
    tolerance: float = 1e-6,
) -> GravityFit:
    """Doubly constrained gravity model, fitted by iterative proportional fitting.

    Args:
        table: Observed trips of one split.
        deterrence: Weight per distance band. ``None`` fits the weights as well, so the
            model also reproduces the table's trip-length distribution
            (tri-proportional fitting); given weights are held fixed and only the
            origin and destination factors are fitted.
        max_iterations: Upper bound on fitting sweeps.
        tolerance: Stop once at most this share of trips is misallocated across the
            fitted margins.
    """
    fit_bands = deterrence is None
    weights = np.ones(table.n_bands) if fit_bands else np.asarray(deterrence, dtype=float)
    cells = table.cells
    band = np.where(cells, table.band, 0)
    departures, arrivals = table.departures, table.arrivals
    target_bands = table.band_totals(table.observed)

    a = np.ones(len(table.stations))
    b = np.ones(len(table.stations))
    base = np.where(cells, weights[band], 0.0)
    error = np.inf
    iteration = 0
    for iteration in range(1, max_iterations + 1):  # noqa: B007 - reported after the loop
        if fit_bands:
            base = np.where(cells, weights[band], 0.0)
        a = _ratio(departures, base @ b)
        b = _ratio(arrivals, a @ base)
        expected = a[:, None] * base * b[None, :]
        # Columns match exactly after the last step; rows (and bands) may not yet.
        error = _misallocated(expected.sum(axis=1), departures)
        if fit_bands:
            fitted_bands = table.band_totals(expected)
            error += _misallocated(fitted_bands, target_bands)
        if error < tolerance:
            break
        if fit_bands:
            weights = weights * _ratio(target_bands, fitted_bands)
    else:
        logger.warning("Gravity model stopped after %d sweeps (error %.2g)", iteration, error)
    scale = weights.max() if weights.max() > 0 else 1.0
    return GravityFit(expected, weights / scale, iteration, error)


def null_samples(
    expected: np.ndarray, trips: int, replicates: int, rng: np.random.Generator
) -> list[np.ndarray]:
    """Multinomial samples of ``trips`` over cells; each keeps its non-empty cells."""
    probabilities = (expected / expected.sum()).ravel()
    samples = []
    for _ in range(replicates):
        sample = rng.multinomial(trips, probabilities)
        samples.append(sample[sample > 0])
    return samples


def concentration(values: np.ndarray, fractions: tuple[float, ...]) -> dict:
    return {
        "pairs": len(values),
        "trips": int(np.sum(values)),
        "gini": gini(values),
        "top_shares": {f"{f:g}": top_share(values, f) for f in fractions},
    }


def summarise_null(samples: list[np.ndarray], fractions: tuple[float, ...]) -> dict:
    """Mean statistics over null samples, with the range of each top share."""
    each = [concentration(sample, fractions) for sample in samples]
    shares = {key: [s["top_shares"][key] for s in each] for key in each[0]["top_shares"]}
    return {
        "replicates": len(samples),
        "pairs": float(np.mean([s["pairs"] for s in each])),
        "trips": each[0]["trips"],
        "gini": float(np.mean([s["gini"] for s in each])),
        "top_shares": {key: float(np.mean(values)) for key, values in shares.items()},
        "top_share_range": {key: [min(values), max(values)] for key, values in shares.items()},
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
    coordinates = stations.set_index("station_id")[["latitude", "longitude"]]
    edges = distance_band_edges(settings.distance_band_km, settings.max_band_km)
    fractions = tuple(sorted({*settings.reported_top_fractions, settings.top_pair_fraction}))
    key = f"{settings.top_pair_fraction:g}"
    rng = np.random.default_rng(config.random_seed)

    counts_by_split = {split.name: pair_counts(od, split.name) for split in config.splits}
    learn_fit = fit_gravity(trip_table(counts_by_split["learn"], coordinates, edges))
    logger.info(
        "Gravity null fitted on learn in %d sweeps (misallocated %.1g)",
        learn_fit.iterations,
        learn_fit.misallocated_share,
    )

    results: dict[str, dict] = {}
    lorenz_frames = []
    band_frames = []
    for split in config.splits:
        counts = counts_by_split[split.name]
        table = trip_table(counts, coordinates, edges)
        gravity = learn_fit if split.name == "learn" else fit_gravity(table, learn_fit.deterrence)
        expected = {"independent": independent_null(table), "gravity": gravity.expected}
        samples = {
            model: null_samples(expected[model], table.trips, settings.null_replicates, rng)
            for model in NULL_MODELS
        }
        all_counts = pair_counts(od, split.name, include_round_trips=True)
        results[split.name] = {
            "observed": {
                **concentration(counts.to_numpy(), fractions),
                "mean_trip_km": table.mean_distance_km(table.observed),
            },
            "null_models": {
                model: {
                    **summarise_null(samples[model], fractions),
                    "mean_trip_km": table.mean_distance_km(expected[model]),
                }
                for model in NULL_MODELS
            },
            "gravity_fit": {
                "sweeps": gravity.iterations,
                "misallocated_share": gravity.misallocated_share,
            },
            "round_trip_share": float(1 - counts.sum() / all_counts.sum()),
        }
        lorenz_frames.append(
            lorenz_curve(counts.to_numpy()).assign(split=split.name, model="observed")
        )
        for model in NULL_MODELS:
            lorenz_frames.append(
                lorenz_curve(samples[model][0]).assign(split=split.name, model=f"{model}_null")
            )
        band_frames.append(_band_table(table, expected, learn_fit.deterrence, edges, split.name))
        nulls = results[split.name]["null_models"]
        logger.info(
            "H4 %s: %d pairs, top %g%% carry %.1f%% (independent null %.1f%%, gravity null %.1f%%)",
            split.name,
            len(counts),
            100 * settings.top_pair_fraction,
            100 * results[split.name]["observed"]["top_shares"][key],
            100 * nulls["independent"]["top_shares"][key],
            100 * nulls["gravity"]["top_shares"][key],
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
    write_csv(pd.concat(lorenz_frames, ignore_index=True), layout.table("h4_lorenz"))
    write_csv(pd.concat(band_frames, ignore_index=True), layout.table("h4_distance_bands"))

    test = results["test"]
    observed_share = test["observed"]["top_shares"][key]

    def beats(model: str) -> bool:
        return observed_share > test["null_models"][model]["top_share_range"][key][1]

    supported = observed_share >= settings.min_top_share and beats("independent")
    metrics = {
        "hypothesis": "H4: A few station-to-station trips carry a large share of all trips.",
        "definition": {
            "pairs": "ordered (origin, destination) station pairs with origin != destination",
            "criterion": (
                f"top {settings.top_pair_fraction:.0%} of observed pairs carry >= "
                f"{settings.min_top_share:.0%} of trips and more than every "
                "independent-null sample"
            ),
            "null_models": {
                "independent": (
                    "multinomial trips with P(o,d) proportional to departures(o) x arrivals(d)"
                ),
                "gravity": (
                    "multinomial trips from a doubly constrained gravity model: station "
                    "departures and arrivals reproduced, distance decay as a step function "
                    f"over {settings.distance_band_km:g} km bands up to "
                    f"{settings.max_band_km:g} km, fitted on the learn split"
                ),
            },
            "null_replicates": settings.null_replicates,
        },
        "splits": results,
        "stability": stability,
        "robustness": {
            "gravity_null": {
                "note": (
                    "added after the first test-split evaluation; reported next to the "
                    "pre-registered verdict, which it does not change"
                ),
                "observed_exceeds_every_sample": beats("gravity"),
                "excess_top_share": observed_share
                - test["null_models"]["gravity"]["top_shares"][key],
            }
        },
        "verdict": "supported" if supported else "not supported",
    }
    write_json(metrics, layout.metrics("h4_corridors"))
    logger.info(
        "H4 %s; observed above every gravity-null sample: %s",
        metrics["verdict"],
        beats("gravity"),
    )
    return metrics


def _band_table(
    table: TripTable,
    expected: dict[str, np.ndarray],
    deterrence: np.ndarray,
    edges: np.ndarray,
    split: str,
) -> pd.DataFrame:
    """Trip-length distribution of the observed trips and of each null model."""
    frame = pd.DataFrame(
        {
            "split": split,
            "band_start_km": edges[:-1],
            "band_end_km": edges[1:],
            "learn_deterrence": deterrence,
            "observed_share": table.band_totals(table.observed) / table.trips,
        }
    )
    for model, flows in expected.items():
        frame[f"{model}_null_share"] = table.band_totals(flows) / flows.sum()
    return frame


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
