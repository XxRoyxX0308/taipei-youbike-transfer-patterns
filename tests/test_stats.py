from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from youbike_patterns.analysis.stats import bootstrap_ci, gini, lorenz_curve, top_share


def test_gini_extremes() -> None:
    assert gini(np.ones(100)) == pytest.approx(0.0, abs=1e-12)
    assert gini(np.r_[np.zeros(99), 1.0]) == pytest.approx(0.99)


def test_top_share() -> None:
    values = np.array([50, 30, 10, 5, 5])
    assert top_share(values, 0.2) == pytest.approx(0.5)
    assert top_share(values, 0.4) == pytest.approx(0.8)
    assert top_share(values, 0.01) == pytest.approx(0.5)  # at least one item


def test_lorenz_curve_is_monotone_and_ends_at_one() -> None:
    curve = lorenz_curve(np.array([5, 1, 3, 1]), points=5)
    assert curve["trip_share"].iloc[0] == 0
    assert curve["trip_share"].iloc[-1] == pytest.approx(1.0)
    assert curve["trip_share"].is_monotonic_increasing


def test_bootstrap_ci_is_reproducible_and_brackets_the_mean() -> None:
    data = pd.DataFrame({"x": np.random.default_rng(0).normal(10, 2, 400)})
    kwargs = {"resamples": 500, "level": 0.95, "seed": 7}
    low, high = bootstrap_ci(data, lambda d: d["x"].mean(), **kwargs)
    assert low < data["x"].mean() < high
    assert (low, high) == bootstrap_ci(data, lambda d: d["x"].mean(), **kwargs)


def test_cluster_bootstrap_resamples_whole_groups() -> None:
    data = pd.DataFrame({"x": [1.0, 1.0, 5.0, 5.0], "group": ["a", "a", "b", "b"]})
    sizes = []

    def statistic(sample: pd.DataFrame) -> float:
        sizes.append(len(sample))
        return sample["x"].mean()

    bootstrap_ci(data, statistic, resamples=50, level=0.9, seed=1, groups=data["group"])
    assert set(sizes) == {4}  # two groups of two rows, always
