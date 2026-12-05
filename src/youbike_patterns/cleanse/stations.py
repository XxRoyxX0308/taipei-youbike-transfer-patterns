"""Parse the Taipei and New Taipei YouBike 2.0 station snapshots into one table."""

from __future__ import annotations

import json
import unicodedata
from pathlib import Path

import pandas as pd

from youbike_patterns.cleanse.station_names import STATION_PREFIX, display_name

STATION_COLUMNS = [
    "station_id",
    "name",
    "name_en",
    "city",
    "district",
    "district_en",
    "address",
    "latitude",
    "longitude",
    "capacity",
    "active",
]


def _english_name(raw: str) -> str:
    name = unicodedata.normalize("NFKC", raw).strip()
    name = name[len(STATION_PREFIX) :] if name.startswith(STATION_PREFIX) else name
    return " ".join(name.split())


def parse_taipei(path: Path) -> pd.DataFrame:
    records = json.loads(path.read_text(encoding="utf-8"))
    return pd.DataFrame(
        {
            "station_id": [r["sno"] for r in records],
            "name": [display_name(r["sna"]) for r in records],
            "name_en": [_english_name(r["snaen"]) for r in records],
            "city": "Taipei City",
            "district": [r["sarea"] for r in records],
            "district_en": [r["sareaen"] for r in records],
            "address": [r["ar"] for r in records],
            "latitude": [float(r["latitude"]) for r in records],
            "longitude": [float(r["longitude"]) for r in records],
            "capacity": [int(r["Quantity"]) for r in records],
            "active": [str(r["act"]) == "1" for r in records],
        }
    )


def parse_new_taipei(path: Path) -> pd.DataFrame:
    records = json.loads(path.read_text(encoding="utf-8"))
    return pd.DataFrame(
        {
            "station_id": [r["sno"] for r in records],
            "name": [display_name(r["sna"]) for r in records],
            "name_en": [_english_name(r["snaen"]) for r in records],
            "city": "New Taipei City",
            "district": [r["sarea"] for r in records],
            "district_en": [r["sareaen"] for r in records],
            "address": [r["ar"] for r in records],
            "latitude": [float(r["lat"]) for r in records],
            "longitude": [float(r["lng"]) for r in records],
            "capacity": [int(r["tot_quantity"]) for r in records],
            "active": [str(r["act"]) == "1" for r in records],
        }
    )


def build_station_table(taipei_path: Path, new_taipei_path: Path) -> pd.DataFrame:
    stations = pd.concat(
        [parse_taipei(taipei_path), parse_new_taipei(new_taipei_path)], ignore_index=True
    )
    duplicated = stations["station_id"].duplicated()
    if duplicated.any():
        examples = stations.loc[duplicated, "station_id"].tolist()[:10]
        raise ValueError(f"Duplicate station IDs across feeds: {examples}")
    in_bounds = stations["latitude"].between(24.6, 25.4) & stations["longitude"].between(
        121.2, 122.1
    )
    stations.loc[~in_bounds, ["latitude", "longitude"]] = float("nan")
    return stations[STATION_COLUMNS].sort_values("station_id").reset_index(drop=True)
