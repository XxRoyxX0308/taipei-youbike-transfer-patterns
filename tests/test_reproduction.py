"""The pipeline reproduces the committed H2 v2 and nearest-gauge H3 results exactly.

The committed results in ``research/*/results/*.json`` come from one run of the research
scripts by an independent runner. These tests recompute them with the pipeline modules on
the real processed data and compare every stored number at the stored precision (floats
compare equal after the same JSON round trip). They are skipped when the processed data is
not present, for example on a fresh clone before ``ybp run``.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from youbike_patterns.config import load_config
from youbike_patterns.layout import DataLayout

pytestmark = pytest.mark.data

CONFIG = load_config()
LAYOUT = DataLayout(CONFIG.paths)
ROOT = CONFIG.paths.root
H2_RESULTS = ROOT / "research" / "h2_landuse" / "results" / "h2_results.json"
H3_RESULTS = ROOT / "research" / "rain_gauges" / "results" / "h3_nearest_gauge.json"

needs_data = pytest.mark.skipif(
    not (
        LAYOUT.trips.exists() and LAYOUT.counts("station_hour").exists() and LAYOUT.hours.exists()
    ),
    reason="processed data not present (run `ybp run` first)",
)


def _roundtrip(value: object) -> object:
    return json.loads(json.dumps(value, ensure_ascii=False, default=str))


def _differences(expected: object, actual: object, path: str = "") -> list[str]:
    """Every leaf where the two trees differ, as 'path: expected != actual'."""
    if isinstance(expected, dict) and isinstance(actual, dict):
        out = [f"{path}/{k}: missing" for k in expected.keys() - actual.keys()]
        out += [f"{path}/{k}: unexpected" for k in actual.keys() - expected.keys()]
        for key in expected.keys() & actual.keys():
            out += _differences(expected[key], actual[key], f"{path}/{key}")
        return out
    if isinstance(expected, list) and isinstance(actual, list) and len(expected) == len(actual):
        out = []
        for i, (e, a) in enumerate(zip(expected, actual, strict=True)):
            out += _differences(e, a, f"{path}[{i}]")
        return out
    return [] if expected == actual else [f"{path}: {expected!r} != {actual!r}"]


def _load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def h2() -> dict:
    from youbike_patterns.analysis.landuse import compute_h2

    return _roundtrip(compute_h2(CONFIG))


@pytest.fixture(scope="module")
def h3() -> dict:
    from youbike_patterns.analysis.rain_local import compute_nearest_gauge

    return _roundtrip(compute_nearest_gauge(CONFIG))


@needs_data
def test_h2_v2_headline_numbers(h2: dict) -> None:
    test = h2["splits"]["test"]["primary"]
    assert round(100 * test["measures"]["work_school"]["delta"], 2) == 14.03
    assert round(100 * test["measures"]["residential"]["delta"], 2) == 16.12
    assert test["trips"] == {"am": 255861, "pm": 311175}
    assert test["population_stations"] == 1305
    assert test["verdict"]["row"] == 2


@needs_data
def test_h2_v2_reproduces_every_committed_number(h2: dict) -> None:
    committed = _load(H2_RESULTS)["splits"]
    differences = _differences(committed, h2["splits"])
    assert not differences, "\n".join(differences[:50])


@needs_data
def test_nearest_gauge_h3_headline_numbers(h3: dict) -> None:
    c = h3["versions"]["C"]["test"]
    assert round(100 * c["pooled_change"], 1) == -64.0
    assert [round(100 * v, 1) for v in c["ci_95"]] == [-70.6, -55.2]


@needs_data
def test_nearest_gauge_h3_reproduces_every_committed_number(h3: dict) -> None:
    committed = _load(H3_RESULTS)
    for key in (
        "version_A_published",
        "weights_jan_jun",
        "versions",
        "pre_run_check",
        "validate_without_2023_08_03",
    ):
        differences = _differences(committed[key], h3[key], key)
        assert not differences, "\n".join(differences[:50])


@needs_data
@pytest.mark.skipif(
    not (LAYOUT.metrics("h2_landuse_v2").exists() and LAYOUT.metrics("h3_nearest_gauge").exists()),
    reason="run `ybp analyze --task landuse --task rain-local` first",
)
def test_written_metrics_equal_the_committed_results() -> None:
    """The metrics `ybp analyze` wrote match the committed research results."""
    h2 = _load(LAYOUT.metrics("h2_landuse_v2"))
    differences = _differences(_load(H2_RESULTS)["splits"], h2["splits"])
    h3, committed = _load(LAYOUT.metrics("h3_nearest_gauge")), _load(H3_RESULTS)
    for key in ("versions", "pre_run_check", "validate_without_2023_08_03", "weights_jan_jun"):
        differences += _differences(committed[key], h3[key], key)
    assert not differences, "\n".join(differences[:50])
    assert h2["verdict"] == "supported"
