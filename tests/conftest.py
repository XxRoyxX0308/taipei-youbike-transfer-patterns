"""Shared fixtures. Tests never touch the network or the real ``data/`` directory."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from youbike_patterns.config import DEFAULT_CONFIG_PATH, Config, load_config


@pytest.fixture
def config(tmp_path: Path) -> Config:
    """The project configuration with every path redirected into ``tmp_path``."""
    (tmp_path / "configs").mkdir()
    shutil.copy(DEFAULT_CONFIG_PATH, tmp_path / "configs" / "pipeline.toml")
    return load_config(tmp_path / "configs" / "pipeline.toml", root=tmp_path)


@pytest.fixture(scope="session")
def spark():
    """A small local Spark session; skipped when Spark cannot start."""
    pyspark = pytest.importorskip("pyspark")
    del pyspark
    from youbike_patterns.analysis.spark import spark_session
    from youbike_patterns.config import SparkSettings

    settings = SparkSettings(
        master="local[2]", driver_memory="1g", shuffle_partitions=2, log_level="ERROR"
    )
    try:
        context = spark_session(settings, app_name="youbike-patterns-tests")
        session = context.__enter__()
    except Exception as error:  # pragma: no cover - depends on the local Java setup
        pytest.skip(f"Spark unavailable: {error}")
    yield session
    context.__exit__(None, None, None)
