"""Audit tests: independent recomputation from the raw files.

These tests read data/raw/ (12 trip CSVs, weather, calendar, station lists) and
recompute values without importing the pipeline's cleansing or analysis code. They
compare the result with what the pipeline wrote (data/processed/, reports/).

Run them with:   pytest -m audit
They are skipped in a plain `pytest` run and whenever data/raw/ is missing, so the
team's normal unit tests and CI are unaffected.

Recompute scripts live in tests/audit/recompute/ and cache their results as JSON in
audit/recomputed/ (delete a JSON file to force a recomputation).
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "raw"
sys.path.insert(0, str(Path(__file__).parent / "recompute"))


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line("markers", "audit: recomputation from raw data (needs data/raw)")


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    selected = "audit" in (config.getoption("-m") or "")
    have_data = (RAW / "trips").is_dir() and any((RAW / "trips").glob("*.csv"))
    for item in items:
        if "audit" not in item.keywords:
            continue
        if not selected:
            item.add_marker(pytest.mark.skip(reason="audit test: run with `pytest -m audit`"))
        elif not have_data:
            item.add_marker(pytest.mark.skip(reason="data/raw is missing; run `ybp collect`"))
