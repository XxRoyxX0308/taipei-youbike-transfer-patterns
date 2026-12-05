from __future__ import annotations

from datetime import date

import pytest

from youbike_patterns.config import SPLIT_NAMES, Split, _validate_splits, load_config


def test_default_config_loads() -> None:
    config = load_config()
    assert config.year == 2023
    assert [split.name for split in config.splits] == list(SPLIT_NAMES)
    assert len(config.trips.months) == 12


def test_splits_follow_the_proposal() -> None:
    config = load_config()
    assert config.split("learn") == Split("learn", date(2023, 1, 1), date(2023, 6, 30))
    assert config.split("validate") == Split("validate", date(2023, 7, 1), date(2023, 9, 30))
    assert config.split("test") == Split("test", date(2023, 10, 1), date(2023, 12, 31))


def test_trip_download_urls_are_pinned() -> None:
    config = load_config()
    url = config.trips.download_url("2023-01")
    assert url.startswith("https://data.taipei/api/dataset/")
    assert url.endswith("/resource/d49d31c6-f53c-448d-a782-f5d82d18669f/download")


def test_overlapping_splits_are_rejected() -> None:
    splits = (
        Split("learn", date(2023, 1, 1), date(2023, 6, 30)),
        Split("validate", date(2023, 6, 30), date(2023, 9, 30)),
    )
    with pytest.raises(ValueError, match="overlap"):
        _validate_splits(splits)


def test_unknown_split_raises() -> None:
    with pytest.raises(KeyError):
        load_config().split("holdout")
