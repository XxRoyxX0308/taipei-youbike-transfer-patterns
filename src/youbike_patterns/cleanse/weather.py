"""Parse CODiS hourly observations into an hour-indexed table.

CODiS timestamps mark the *end* of the observation hour: the record labelled
``2023-01-01T01:00`` covers 00:00-01:00, and the last hour of a day is labelled
``23:59`` instead of ``24:00``. Here every record is re-keyed by the hour it covers
(``hour_start``), which is what rentals are joined on.

Precipitation uses CWA special values: ``-9.8`` is a trace (< 0.1 mm); any other
negative value means the reading is unavailable.
"""

from __future__ import annotations

import json
from collections.abc import Iterable
from pathlib import Path

import numpy as np
import pandas as pd

TRACE_CODE = -9.8


def _value(record: dict, field: str, key: str) -> float | None:
    entry = record.get(field) or {}
    value = entry.get(key)
    return None if value is None else float(value)


def parse_codis_records(records: Iterable[dict]) -> pd.DataFrame:
    rows = []
    for record in records:
        rows.append(
            {
                "observed_at": record["DataTime"],
                "precipitation_raw": _value(record, "Precipitation", "Accumulation"),
                "precipitation_hours": _value(record, "PrecipitationDuration", "Total"),
                "temperature_c": _value(record, "AirTemperature", "Instantaneous"),
                "relative_humidity": _value(record, "RelativeHumidity", "Instantaneous"),
                "wind_speed_ms": _value(record, "WindSpeed", "Mean"),
            }
        )
    frame = pd.DataFrame(rows)
    observed = pd.to_datetime(frame.pop("observed_at"), format="%Y-%m-%dT%H:%M:%S")
    # "23:59" stands for 24:00 of the same day.
    observed = observed.where(observed.dt.minute != 59, observed + pd.Timedelta(minutes=1))
    frame.insert(0, "hour_start", observed - pd.Timedelta(hours=1))

    raw = frame.pop("precipitation_raw")
    frame.insert(1, "is_trace", raw == TRACE_CODE)
    precipitation = raw.where(raw >= 0)
    precipitation[frame["is_trace"]] = 0.0
    frame.insert(1, "precipitation_mm", precipitation)
    for column in ("temperature_c", "relative_humidity", "wind_speed_ms", "precipitation_hours"):
        frame[column] = frame[column].where(frame[column] > -9.0)
    return frame


def parse_weather_files(paths: Iterable[Path], year: int) -> pd.DataFrame:
    frames = []
    for path in sorted(paths):
        payload = json.loads(path.read_text(encoding="utf-8"))
        if payload.get("code") != 200 or not payload.get("data"):
            raise ValueError(f"Unexpected CODiS payload in {path}: code={payload.get('code')}")
        frames.append(parse_codis_records(payload["data"][0]["dts"]))
    weather = (
        pd.concat(frames, ignore_index=True)
        .drop_duplicates("hour_start", keep="last")
        .sort_values("hour_start")
    )
    full_year = pd.date_range(f"{year}-01-01", f"{year + 1}-01-01", freq="h", inclusive="left")
    weather = weather.set_index("hour_start").reindex(full_year)
    weather.index.name = "hour_start"
    weather["is_trace"] = weather["is_trace"].fillna(False).astype(bool)
    weather["is_missing"] = weather["precipitation_mm"].isna()
    return weather.reset_index().astype({"hour_start": "datetime64[us]"}).pipe(_float32)


def _float32(frame: pd.DataFrame) -> pd.DataFrame:
    floats = frame.select_dtypes(include=[np.floating]).columns
    return frame.astype(dict.fromkeys(floats, "float32"))
