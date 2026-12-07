"""H1 null reference on synthetic profiles with three planted usage types."""

from __future__ import annotations

from dataclasses import replace

import numpy as np
import pandas as pd
import pytest

from youbike_patterns.analysis.station_types import (
    feature_columns,
    hour_shuffle_null,
    multinomial_null,
    null_reference,
    profiles_from_counts,
)
from youbike_patterns.config import Config

COLUMNS = feature_columns(range(6, 24))  # 72 features
DAYS = pd.Series({"workday": 20, "day_off": 8})


def _counts(rng: np.random.Generator, stations: list[str]) -> pd.DataFrame:
    """Three planted types: AM-heavy, PM-heavy and flat; 15 stations each."""
    hour = COLUMNS.get_level_values("hour").to_numpy()
    shapes = [
        1 + 20 * np.exp(-0.5 * (hour - 8) ** 2),
        1 + 20 * np.exp(-0.5 * (hour - 18) ** 2),
        np.full(len(hour), 4.0),
    ]
    rows = [rng.poisson(shapes[i // 15] * rng.uniform(5, 15)) for i in range(len(stations))]
    return pd.DataFrame(rows, index=stations, columns=COLUMNS)


@pytest.fixture
def splits() -> tuple:
    rng = np.random.default_rng(0)
    learn_ids = [f"S{i:02d}" for i in range(45)]
    learn = profiles_from_counts(_counts(rng, learn_ids), DAYS)
    rng = np.random.default_rng(1)
    test = profiles_from_counts(_counts(rng, learn_ids), DAYS)
    return learn, test


@pytest.fixture
def small(config: Config) -> Config:
    settings = replace(config.station_types, null_replicates=10, null_n_init=3)
    return replace(config, station_types=settings)


def test_profiles_from_counts_divides_by_days_and_normalises() -> None:
    counts = pd.DataFrame([[0] * 72], columns=COLUMNS)
    counts.iloc[0, 0] = 20  # workday column
    counts.iloc[0, 36] = 8  # day_off column
    shares = profiles_from_counts(counts, DAYS).shares
    assert shares.iloc[0, 0] == pytest.approx(0.5)  # 20/20 and 8/8 trips per day
    assert shares.iloc[0, 36] == pytest.approx(0.5)
    assert shares.sum(axis=1).iloc[0] == pytest.approx(1.0)


def test_multinomial_null_keeps_volume_and_stations(splits: tuple) -> None:
    learn, _ = splits
    null = multinomial_null(learn, np.random.default_rng(3))
    assert null.shares.index.equals(learn.shares.index)
    np.testing.assert_array_equal(null.counts.sum(axis=1), learn.counts.sum(axis=1))
    np.testing.assert_allclose(null.shares.sum(axis=1), 1.0)


def test_hour_shuffle_keeps_values_and_uses_one_permutation_per_station(splits: tuple) -> None:
    learn, _ = splits
    null_learn, null_same = hour_shuffle_null(learn, learn, np.random.default_rng(4))
    np.testing.assert_array_equal(
        np.sort(null_learn.shares.to_numpy(), axis=1), np.sort(learn.shares.to_numpy(), axis=1)
    )
    # Identical input in both splits -> identical output: the permutation is per station.
    np.testing.assert_array_equal(null_learn.shares.to_numpy(), null_same.shares.to_numpy())
    assert not np.array_equal(null_learn.shares.to_numpy(), learn.shares.to_numpy())


def test_planted_types_beat_both_nulls(splits: tuple, small: Config) -> None:
    from youbike_patterns.analysis.station_types import evaluate_k

    learn, test = splits
    real = evaluate_k({"learn": learn, "validate": test, "test": test}, 3, small)
    nulls = null_reference(learn, test, 3, small, np.random.default_rng(5))
    for stats in nulls.values():
        assert stats["ari"]["n"] == 10
        assert real.test["ari"] > stats["ari"]["max"]
        assert real.learn_silhouette > stats["learn_silhouette"]["p95"]


def test_null_reference_is_deterministic(splits: tuple, small: Config) -> None:
    learn, test = splits
    a = null_reference(learn, test, 3, small, np.random.default_rng(6))
    b = null_reference(learn, test, 3, small, np.random.default_rng(6))
    assert a == b
