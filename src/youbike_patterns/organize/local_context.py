"""Per-station context from the committed research files: zoning labels and local rain.

Nothing here recomputes a label or a gauge assignment. Both are read from the files
frozen before the H2 v2 and nearest-gauge H3 runs:

* ``research/h2_landuse/station_landuse_labels.csv``: primary 150 m zoning label of each
  Taipei City station (``work_school``, ``residential`` or ``mixed``).
* ``research/rain_gauges/station_to_gauge.csv``: nearest CWA gauge of each typed station.
* ``research/rain_gauges/codis_hourly_precip_2023.csv``: hourly gauge readings.

The rain flags follow ``research/rain_gauges/analysis_plan_nearest_gauge.md`` section 3:

* **missing**: the station's gauge or the reference gauge (466920) is blank or negative
  other than the trace code -9.8 in that hour;
* **rainy**: not missing and the station's gauge reads at least 0.5 mm;
* **dry**: in that hour and each of the 2 hours before, both gauges read exactly 0.0 mm
  (present, no rain and no trace). A missing hour before means "not dry".
"""

from __future__ import annotations

import numpy as np
import pandas as pd

TRACE_CODE = -9.8
LANDUSE_LABELS = ("work_school", "residential", "mixed")


def read_landuse_labels(path) -> pd.DataFrame:
    """The committed label table, indexed by station ID (as text)."""
    return pd.read_csv(path, dtype={"station_id": str}).set_index("station_id")


def read_station_gauges(path) -> pd.Series:
    """Nearest gauge ID of each typed station, indexed by station ID (as text)."""
    table = pd.read_csv(path, dtype={"station_id": str, "nearest_gauge_id": str})
    return table.set_index("station_id")["nearest_gauge_id"]


def read_gauge_readings(path, hour_starts: pd.Series) -> pd.DataFrame:
    """Raw hourly readings, one column per gauge, on the given ``hour_start`` grid.

    CODiS stamps each reading with the end of its hour; ``23:59`` means ``24:00``.
    """
    raw = pd.read_csv(path, dtype={"station_id": str, "precip_flag": str})
    observed = pd.to_datetime(raw["observed_at"])
    observed = observed.where(observed.dt.minute != 59, observed + pd.Timedelta(minutes=1))
    raw["hour_start"] = (observed - pd.Timedelta(hours=1)).astype("datetime64[us]")
    wide = raw.pivot(index="hour_start", columns="station_id", values="precip_raw")
    return wide.reindex(pd.to_datetime(hour_starts).astype("datetime64[us]"))


def is_missing(values: pd.Series) -> pd.Series:
    return values.isna() | ((values < 0) & (values != TRACE_CODE))


def rain_flags(
    value: pd.Series, reference: pd.Series, rain_threshold_mm: float, dry_buffer_hours: int
) -> pd.DataFrame:
    """Missing, rainy and dry flags for one gauge, given the reference gauge (plan section 3).

    Both series must be consecutive hours in time order with the same index.
    """
    missing = is_missing(value) | is_missing(reference)
    rainy = ~missing & (value >= rain_threshold_mm)
    clear = (value == 0.0) & (reference == 0.0)  # present, no rain, no trace, at both gauges
    dry = clear.copy()
    for lag in range(1, dry_buffer_hours + 1):
        dry &= clear.shift(lag, fill_value=False)
    return pd.DataFrame(
        {"missing": missing.to_numpy(), "rainy": rainy.to_numpy(), "dry": dry.to_numpy()}
    )


def local_rain_table(
    readings: pd.DataFrame,
    gauges: list[str],
    reference: str,
    rain_threshold_mm: float,
    dry_buffer_hours: int,
) -> pd.DataFrame:
    """Long table: one row per (gauge, hour) with local rain in mm and the two flags.

    ``rain_local_mm`` is the gauge reading in mm; a trace counts as 0.0 and a missing
    reading is null. ``is_rainy_local`` and ``is_dry_local`` are False in missing hours.
    """
    hour_start = readings.index.to_numpy()
    ref = readings[reference].reset_index(drop=True)
    frames = []
    for gauge in gauges:
        value = readings[gauge].reset_index(drop=True)
        flags = rain_flags(value, ref, rain_threshold_mm, dry_buffer_hours)
        mm = value.where(~is_missing(value)).mask(value == TRACE_CODE, 0.0)
        frames.append(
            pd.DataFrame(
                {
                    "gauge_id": gauge,
                    "hour_start": hour_start,
                    "rain_local_mm": mm.astype("float32").to_numpy(),
                    "is_rainy_local": flags["rainy"].to_numpy(),
                    "is_dry_local": flags["dry"].to_numpy(),
                }
            )
        )
    return pd.concat(frames, ignore_index=True)


def add_local_context(
    trips: pd.DataFrame, labels: pd.Series, gauges: pd.Series, rain: pd.DataFrame
) -> pd.DataFrame:
    """Add land use of both ends and local rain at the origin's gauge to every trip.

    Args:
        trips: Trips with ``origin_id``, ``dest_id`` and ``rent_hour``.
        labels: Primary zoning label by station ID (Taipei City stations only).
        gauges: Nearest gauge by station ID (typed stations only).
        rain: Output of :func:`local_rain_table`.

    Returns:
        ``trips`` with ``origin_landuse``, ``dest_landuse``, ``origin_gauge_id``,
        ``rain_local_mm``, ``is_rainy_local`` and ``is_dry_local``. They are null when the
        station has no label (outside Taipei City) or no assigned gauge.
    """
    out = trips.copy()
    label_type = pd.CategoricalDtype(list(LANDUSE_LABELS))
    out["origin_landuse"] = out["origin_id"].map(labels).astype(label_type)
    out["dest_landuse"] = out["dest_id"].map(labels).astype(label_type)
    out["origin_gauge_id"] = out["origin_id"].map(gauges).astype("string")
    local = rain.rename(columns={"gauge_id": "origin_gauge_id", "hour_start": "rent_hour"})
    local = local.astype({"origin_gauge_id": "string", "rent_hour": out["rent_hour"].dtype})
    local = local.astype({"is_rainy_local": "boolean", "is_dry_local": "boolean"})
    merged = out.merge(
        local, on=["origin_gauge_id", "rent_hour"], how="left", validate="many_to_one"
    )
    if len(merged) != len(out):  # pragma: no cover - guarded by validate
        raise ValueError("local rain join changed the number of trips")
    has_gauge = merged["origin_gauge_id"].notna()
    if merged.loc[has_gauge, "is_rainy_local"].isna().any():
        raise ValueError("some origin gauges have no reading for a rent hour")
    merged.index = out.index
    return merged


def landuse_series(labels: pd.DataFrame) -> pd.Series:
    """Primary 150 m label by station ID."""
    series = labels["label"]
    unknown = set(series.unique()) - set(LANDUSE_LABELS)
    if unknown:
        raise ValueError(f"Unexpected land-use labels: {sorted(unknown)}")
    return series


def used_gauges(gauges: pd.Series) -> list[str]:
    return sorted(np.unique(gauges.to_numpy()).tolist())
