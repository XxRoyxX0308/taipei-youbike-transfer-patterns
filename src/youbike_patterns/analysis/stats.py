"""Statistical helpers shared by the hypothesis analyses."""

from __future__ import annotations

from collections.abc import Callable

import numpy as np
import pandas as pd


def bootstrap_ci(
    data: pd.DataFrame,
    statistic: Callable[[pd.DataFrame], float],
    *,
    resamples: int,
    level: float,
    seed: int,
    groups: pd.Series | None = None,
) -> tuple[float, float]:
    """Percentile bootstrap confidence interval.

    Rows of ``data`` are resampled with replacement. When ``groups`` is given, whole
    groups (e.g. all rainy hours of one day) are resampled together - a cluster
    bootstrap - which keeps within-group dependence intact.
    """
    rng = np.random.default_rng(seed)
    if groups is None:
        index = np.arange(len(data))
        blocks = [np.array([i]) for i in index]
    else:
        codes, _ = pd.factorize(groups)
        blocks = [np.flatnonzero(codes == c) for c in range(codes.max() + 1)]
    n_blocks = len(blocks)
    if n_blocks < 2:
        return float("nan"), float("nan")

    estimates = np.empty(resamples)
    for b in range(resamples):
        picked = rng.integers(0, n_blocks, size=n_blocks)
        rows = np.concatenate([blocks[i] for i in picked])
        estimates[b] = statistic(data.iloc[rows])
    estimates = estimates[np.isfinite(estimates)]
    if len(estimates) == 0:
        return float("nan"), float("nan")
    alpha = (1 - level) / 2
    low, high = np.quantile(estimates, [alpha, 1 - alpha])
    return float(low), float(high)


def gini(values: np.ndarray) -> float:
    """Gini coefficient of non-negative values (0 = equal, ~1 = concentrated)."""
    x = np.sort(np.asarray(values, dtype=float))
    if len(x) == 0 or x.sum() == 0:
        return float("nan")
    n = len(x)
    cumulative = np.cumsum(x)
    return float((n + 1 - 2 * (cumulative / cumulative[-1]).sum()) / n)


def top_share(values: np.ndarray, fraction: float) -> float:
    """Share of the total carried by the largest ``fraction`` of items."""
    x = np.sort(np.asarray(values, dtype=float))[::-1]
    if len(x) == 0 or x.sum() == 0:
        return float("nan")
    k = max(1, int(np.ceil(fraction * len(x))))
    return float(x[:k].sum() / x.sum())


def lorenz_curve(values: np.ndarray, points: int = 400) -> pd.DataFrame:
    """Cumulative share of trips vs. cumulative share of pairs (largest first).

    Positions are spaced both linearly and geometrically, so the curve can be drawn on
    a linear or a logarithmic pair axis.
    """
    x = np.sort(np.asarray(values, dtype=float))[::-1]
    cumulative = np.concatenate([[0.0], np.cumsum(x) / x.sum()])
    positions = np.unique(
        np.concatenate([np.linspace(0, len(x), points), np.geomspace(1, len(x), points)])
        .round()
        .astype(int)
    )
    return pd.DataFrame({"pair_share": positions / len(x), "trip_share": cumulative[positions]})
