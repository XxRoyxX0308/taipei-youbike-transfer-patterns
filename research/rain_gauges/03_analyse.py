"""Completeness, nearest-gauge assignment and rainy-hour counts. Reads no rental data.

Usage: python 03_analyse.py <repo_root>
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd

from importlib import import_module

sys.dont_write_bytecode = True
haversine = import_module("02_build_gauge_list").haversine

HERE = Path(__file__).parent
TRACE = -9.8
MIN_VALID = 0.95  # "good coverage": valid share over the year AND over Oct-Dec
RAIN_MM, BUFFER_H, WINDOW_DAYS, MIN_CONTROLS = 0.5, 2, 14, 3  # configs/pipeline.toml
MIN_HOURS, MIN_DAYS = 30, 10  # below either: "too few rainy hours"


def hourly_table() -> pd.DataFrame:
    raw = pd.read_csv(HERE / "codis_hourly_precip_2023.csv", dtype={"station_id": str})
    observed = pd.to_datetime(raw["observed_at"])
    observed = observed.where(observed.dt.minute != 59, observed + pd.Timedelta(minutes=1))
    raw["hour_start"] = observed - pd.Timedelta(hours=1)
    return raw


def matched_rainy(frame: pd.DataFrame) -> pd.DataFrame:
    """Rainy service hours with enough dry controls: H3's matching, without rentals."""
    service = frame["hour_of_day"].between(6, 23) & (frame["split"] == "test")
    keys = ["hour_of_day", "day_type"]
    rainy = frame.loc[service & frame["rainy"], [*keys, "hour_start", "date"]]
    dry = frame.loc[service & frame["dry"], [*keys, "date"]]
    pairs = rainy.merge(dry, on=keys, suffixes=("", "_c"))
    pairs = pairs[(pairs["date_c"] - pairs["date"]).abs() <= pd.Timedelta(days=WINDOW_DAYS)]
    controls = pairs.groupby("hour_start").size()
    return rainy[rainy["hour_start"].map(controls).fillna(0) >= MIN_CONTROLS]


def main() -> None:
    repo = Path(sys.argv[1])
    gauges = pd.read_csv(HERE / "gauges.csv", dtype={"station_id": str}).set_index("station_id")
    raw = hourly_table()
    hours = pd.read_parquet(
        repo / "data/processed/hours.parquet",
        columns=["hour_start", "date", "hour_of_day", "day_type", "split", "precipitation_mm", "is_trace", "is_rainy"],
    )
    print("raw negative codes / nulls:")
    special = raw[(raw["precip_raw"] < 0) | raw["precip_raw"].isna()]
    print(special.groupby(["station_id", special["precip_raw"].astype(str)]).size().unstack(fill_value=0).to_string())

    frames, rows = {}, []
    for station, group in raw.groupby("station_id"):
        series = group.drop_duplicates("hour_start", keep="last").set_index("hour_start")["precip_raw"]
        frame = hours.merge(series.rename("raw"), left_on="hour_start", right_index=True, how="left")
        frame["trace"] = frame["raw"] == TRACE
        frame["mm"] = frame["raw"].where(frame["raw"] >= 0).mask(frame["trace"], 0.0)
        frame["missing"] = frame["mm"].isna()
        wet = (frame["mm"] > 0) | frame["trace"] | frame["missing"]
        frame["dry"] = ~wet.rolling(BUFFER_H + 1, min_periods=1).max().astype(bool)
        frame["rainy"] = frame["mm"] >= RAIN_MM
        frames[station] = frame
        test = frame["split"] == "test"
        matched = matched_rainy(frame)
        rows.append({
            "station_id": station, "name": gauges.at[station, "name"],
            "altitude_m": gauges.at[station, "altitude_m"],
            "missing_hours_2023": int(frame["missing"].sum()),
            "missing_pct_2023": 100 * frame["missing"].mean(),
            "missing_hours_q4": int(frame.loc[test, "missing"].sum()),
            "missing_pct_q4": 100 * frame.loc[test, "missing"].mean(),
            "trace_hours_2023": int(frame["trace"].sum()),
            "annual_mm": frame["mm"].sum(),
            "rainy_hours_q4_all": int((test & frame["rainy"]).sum()),
            "rainy_hours_q4_service": int((test & frame["rainy"] & frame["hour_of_day"].between(6, 23)).sum()),
            "rainy_hours_q4_matched": len(matched),
            "rainy_days_q4_matched": matched["date"].nunique(),
        })  # fmt: skip
    summary = pd.DataFrame(rows).set_index("station_id")
    summary["good_coverage"] = (summary["missing_pct_2023"] <= 100 * (1 - MIN_VALID)) & (
        summary["missing_pct_q4"] <= 100 * (1 - MIN_VALID)
    )

    ref = frames["466920"]
    same = (ref["mm"].fillna(-1).round(1) == ref["precipitation_mm"].astype(float).fillna(-1).round(1)) & (
        ref["trace"] == ref["is_trace"]
    )
    print(f"\n466920 vs repo hours.parquet: {int(same.sum())}/{len(same)} hours identical")

    # How often does the citywide gauge describe each local gauge correctly (Q4 service hours)?
    for station, frame in frames.items():
        use = (frame["split"] == "test") & frame["hour_of_day"].between(6, 23) & ~frame["missing"] & ~ref["missing"]
        local, city = frame.loc[use, "rainy"], ref.loc[use, "rainy"]
        summary.loc[station, "local_rainy_also_rainy_at_466920_pct"] = 100 * (local & city).sum() / max(local.sum(), 1)
        summary.loc[station, "city_rainy_but_local_not_hours"] = int((city & ~local).sum())

    types = pd.read_parquet(
        repo / "data/processed/station_types.parquet", columns=["station_id", "latitude", "longitude"]
    )
    good = summary.index[summary["good_coverage"]]
    distance = np.column_stack([
        haversine(types["latitude"].to_numpy(), types["longitude"].to_numpy(), gauges.at[g, "latitude"], gauges.at[g, "longitude"])
        for g in good
    ])  # fmt: skip
    types["nearest_gauge_id"] = good.to_numpy()[distance.argmin(axis=1)]
    types["distance_km"] = distance.min(axis=1).round(3)
    types["distance_to_466920_km"] = haversine(
        types["latitude"], types["longitude"], gauges.at["466920", "latitude"], gauges.at["466920", "longitude"]
    ).round(3)
    types[["station_id", "nearest_gauge_id", "distance_km"]].to_csv(HERE / "station_to_gauge.csv", index=False)

    by_gauge = types.groupby("nearest_gauge_id")["distance_km"]
    summary["youbike_stations"] = by_gauge.size().reindex(summary.index).fillna(0).astype(int)
    summary["median_km"] = by_gauge.median()
    summary["max_km"] = by_gauge.max()
    summary["too_few_rainy_hours"] = (summary["rainy_hours_q4_matched"] < MIN_HOURS) | (
        summary["rainy_days_q4_matched"] < MIN_DAYS
    )
    summary.round(2).to_csv(HERE / "gauge_summary.csv", encoding="utf-8-sig")
    print(summary.round(2).T.to_string())
    for label, column in (("nearest gauge", "distance_km"), ("466920 only", "distance_to_466920_km")):
        d = types[column]
        print(f"{label}: median {d.median():.2f}, p90 {d.quantile(0.9):.2f}, max {d.max():.2f} km")
    print("gauges used:", types["nearest_gauge_id"].nunique(), "stations:", len(types))


if __name__ == "__main__":
    main()
