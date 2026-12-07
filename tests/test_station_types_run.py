"""End-to-end run of H1 on a small synthetic year, and the report sections it feeds."""

from __future__ import annotations

from dataclasses import replace

import numpy as np
import pandas as pd

from youbike_patterns.analysis.station_types import run_station_types
from youbike_patterns.config import Config
from youbike_patterns.io import write_parquet
from youbike_patterns.layout import DataLayout
from youbike_patterns.organize.hours import assign_split
from youbike_patterns.reporting import _section_h1

# Four usage patterns: hour of the departure peak and of the arrival peak.
PATTERNS = ((8, 18), (18, 8), (8, 8), (13, 21))
STATIONS_PER_PATTERN = 8


def _write_inputs(config: Config) -> None:
    rng = np.random.default_rng(0)
    stamps = pd.date_range("2023-01-01", "2023-12-31 23:00", freq="h")
    hours = pd.DataFrame(
        {
            "hour_start": stamps.astype("datetime64[us]"),
            "date": stamps.normalize().astype("datetime64[us]"),
            "hour_of_day": stamps.hour,
            "day_type": np.where(stamps.dayofweek >= 5, "day_off", "workday"),
        }
    )
    hours["split"] = assign_split(hours["date"], config)

    hour_of_day = stamps.hour.to_numpy()
    rows = []
    stations = []
    for p, (dep_peak, arr_peak) in enumerate(PATTERNS):
        departure_rate = 0.3 + 4 * np.exp(-0.5 * (hour_of_day - dep_peak) ** 2)
        arrival_rate = 0.3 + 4 * np.exp(-0.5 * (hour_of_day - arr_peak) ** 2)
        for i in range(STATIONS_PER_PATTERN):
            station_id = f"S{p}{i}"
            stations.append(
                {
                    "station_id": station_id,
                    "name": station_id,
                    "name_en": station_id,
                    "district": "D",
                    "latitude": 25.0,
                    "longitude": 121.5,
                    "tag_campus": i == 0,
                }
            )
            rows.append(
                pd.DataFrame(
                    {
                        "station_id": station_id,
                        "hour_start": hours["hour_start"],
                        "departures": rng.poisson(departure_rate),
                        "arrivals": rng.poisson(arrival_rate),
                    }
                )
            )
    layout = DataLayout(config.paths)
    write_parquet(hours, layout.hours)
    write_parquet(pd.DataFrame(stations), layout.stations)
    write_parquet(pd.concat(rows, ignore_index=True), layout.counts("station_hour"))


def test_h1_reports_main_k_alternatives_sweep_and_day_split(config: Config) -> None:
    config = replace(config, station_types=replace(config.station_types, n_init=3))
    _write_inputs(config)

    metrics = run_station_types(config)

    assert metrics["chosen_k"] == 4
    assert len(metrics["types"]) == 4
    assert all({"type_name", "type_label"} <= set(t) for t in metrics["types"])
    assert [alt["k"] for alt in metrics["alternatives"]] == [2]
    assert metrics["test"]["ari"] > 0.9  # four clean synthetic patterns

    sweep = metrics["min_activity_sweep"]["rows"]
    assert [row["min_trip_ends_per_month"] for row in sweep] == [0, 50, 100, 200, 500]
    assert [row["is_main"] for row in sweep] == [False, False, True, False, False]
    main_null = metrics["null_reference"]["nulls"]["multinomial"]["ari"]
    for row in sweep:
        assert row["null_test_ari_p95"] <= row["null_test_ari_max"] < row["test_ari"]
        assert row["test_ari_above_null_max"]
        if row["is_main"]:  # one null value per threshold: N = 100 reuses null_reference
            assert row["null_test_ari_p95"] == main_null["p95"]
            assert row["null_test_ari_max"] == main_null["max"]

    check = metrics["day_split_check"]
    assert [row["k"] for row in check["rows"]] == [4, 2]
    assert sum(check["days"].values()) == 365
    assert check["days"]["learn"] > 8 * check["days"]["test"] - 20

    layout = DataLayout(config.paths)
    selection = pd.read_csv(layout.table("h1_model_selection"))
    assert selection["k"].tolist() == [2, 3, 4, 5, 6, 7, 8]
    assert {"gap", "gap_s"} <= set(selection.columns)
    assert selection["gap"].notna().all()
    assert len(metrics["model_selection"]) == 7
    assert metrics["gap_tibshirani_k"] in (None, *range(2, 9))

    ref = metrics["null_reference"]
    assert set(ref["nulls"]) == {"hour_shuffle", "multinomial"}
    for stats in ref["nulls"].values():
        assert stats["ari"]["n"] == 20
        assert ref["real"]["ari"] > stats["ari"]["max"]
    assert layout.table("h1_min_activity_sweep").exists()
    assert layout.table("h1_day_split_check").exists()

    text = "\n".join(_section_h1(metrics))
    assert "modelling choice" in text
    assert "| 4 (main) |" in text
    assert "| 100 (main) |" in text
    assert "### Model selection, k = 2..8" in text
    assert "Gap s.e." in text
    assert "### Real vs null" in text
    assert "Null test ARI p95" in text and "Test ARI > null max" in text
    assert "not by themselves evidence of types" in text
    assert "null_reference" not in text
    assert "Verdict on the test split: **Supported**: test ARI" in text
    assert "multinomial null max" in text
    assert "Code labels" in text and "describe the usage profile only" in text
    assert "Hour-shuffle null" in text and "Multinomial null" in text
    assert "whole-day split" in text


def test_criteria_caveat_states_n_and_survives_missing_nulls() -> None:
    from youbike_patterns.reporting import _criteria_caveat, _null_margin

    rows = [
        {"min_trip_ends_per_month": 0, "is_main": False, "null_test_ari_max": 0.9},
        {"min_trip_ends_per_month": 100, "is_main": True, "null_test_ari_max": 0.4},
    ]
    hour_shuffle = {"persistence": {"p95": 0.889}}
    m = {
        "criteria": {"min_test_ari": 0.5, "min_test_persistence": 0.7},
        "min_activity_sweep": {"rows": rows, "null": "multinomial null"},
        "null_reference": {"nulls": {"hour_shuffle": hour_shuffle}},
        "test": {"ari": 0.93},
    }
    text = _criteria_caveat(m)[0]
    assert "0.900 at N = 0" in text and "88.9% of stations in their type at N = 100" in text
    # Hour-shuffle null off: no KeyError, no persistence clause.
    m["null_reference"]["nulls"] = {}
    assert "hour-shuffle" not in _criteria_caveat(m)[0]
    assert _null_margin(m) == ""
    # No null at all: no caveat.
    m["min_activity_sweep"]["rows"] = [
        {k: v for k, v in r.items() if k != "null_test_ari_max"} for r in rows
    ]
    assert _criteria_caveat(m) == []
