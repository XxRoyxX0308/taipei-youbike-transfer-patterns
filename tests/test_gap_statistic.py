"""Gap statistic and the Tibshirani rule on synthetic data with a known answer."""

from __future__ import annotations

import numpy as np
import pandas as pd

from youbike_patterns.analysis.station_types import gap_statistic, tibshirani_k


def _blobs(rng: np.random.Generator) -> np.ndarray:
    centres = np.array([[0.0, 0.0, 0.0], [10.0, 0.0, 10.0], [0.0, 10.0, 5.0]])
    return np.vstack([c + rng.normal(scale=0.5, size=(60, 3)) for c in centres])


def test_three_separated_blobs_give_k3() -> None:
    rng = np.random.default_rng(0)
    table = gap_statistic(_blobs(rng), (1, 2, 3, 4, 5), n_refs=10, n_init=5, seed=0, rng=rng)
    assert tibshirani_k(table) == 3
    assert table.loc[table["k"] == 3, "gap"].item() > table.loc[table["k"] == 2, "gap"].item()


def test_independent_noise_has_no_gap() -> None:
    rng = np.random.default_rng(1)
    noise = rng.uniform(size=(300, 4))
    table = gap_statistic(noise, (2, 3, 4), n_refs=10, n_init=5, seed=0, rng=rng)
    assert table["gap"].abs().max() < 0.05


def test_same_seed_same_result() -> None:
    data = _blobs(np.random.default_rng(2))
    a = gap_statistic(data, (2, 3), 5, 3, 0, np.random.default_rng(7))
    b = gap_statistic(data, (2, 3), 5, 3, 0, np.random.default_rng(7))
    pd.testing.assert_frame_equal(a, b)


def test_rule_returns_none_when_gap_keeps_rising() -> None:
    rising = pd.DataFrame({"k": [2, 3, 4], "gap": [0.4, 0.6, 0.8], "gap_s": [0.001] * 3})
    assert tibshirani_k(rising) is None
