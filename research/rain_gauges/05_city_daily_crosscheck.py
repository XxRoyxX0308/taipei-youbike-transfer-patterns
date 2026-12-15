"""Cross-check CODiS daily totals against Taipei City's own daily rain archive (dataset 160487).

Usage: python 05_city_daily_crosscheck.py <daily.csv> <locations.csv> <repo_root>
Also shows how many 466920 "dry" hours depend on trace reports. Reads no rental data.
"""

import sys
from importlib import import_module
from pathlib import Path

import numpy as np
import pandas as pd

sys.dont_write_bytecode = True
HERE = Path(__file__).parent
haversine = import_module("02_build_gauge_list").haversine
raw = import_module("03_analyse").hourly_table()

city = pd.read_csv(sys.argv[1], encoding="utf-8-sig", dtype=str)
city = city.loc[:, ~city.columns.str.startswith("Unnamed")]
city = city[city["年月"].str.startswith("2023")].melt(["站名", "年月"], var_name="day", value_name="mm")
city["day"] = city["day"].str.extract(r"^(\d+)日")[0]
city["date"] = pd.to_datetime(city["年月"] + city["day"].str.zfill(2), format="%Y%m%d", errors="coerce")
city["mm"] = pd.to_numeric(city["mm"], errors="coerce")
city = city.dropna(subset=["date"])
print("city stations with 2023 rows:", city["站名"].nunique(), "| days with a value:", city["mm"].notna().mean().round(3))
daily_city = city.pivot_table(index="date", columns="站名", values="mm")

places = pd.read_csv(sys.argv[2], encoding="utf-8-sig")
places = places.rename(columns={"NAME（站名）": "name", "經度": "lon", "緯度": "lat"}).set_index("name")
gauges = pd.read_csv(HERE / "gauges.csv").set_index("station_id")
raw["mm"] = raw["precip_raw"].where(raw["precip_raw"] >= 0).mask(raw["precip_raw"] == -9.8, 0.0)
daily = raw.assign(date=raw["hour_start"].dt.normalize()).groupby(["date", "station_id"])["mm"].sum(min_count=24).unstack()
common = [n for n in places.index if n in daily_city]
for g in daily:
    d = haversine(gauges.at[g, "latitude"], gauges.at[g, "longitude"], places.loc[common, "lat"].to_numpy(), places.loc[common, "lon"].to_numpy())
    near = common[int(np.argmin(d))]
    both = pd.concat([daily[g], daily_city[near]], axis=1).dropna()
    print(f"{g} {gauges.at[g, 'name']}: {near} {d.min():.2f} km, r={both.corr().iloc[0, 1]:.2f}, "
          f"total {both.iloc[:, 0].sum():.0f} vs {both.iloc[:, 1].sum():.0f} mm over {len(both)} days")  # fmt: skip

hours = pd.read_parquet(Path(sys.argv[3]) / "data/processed/hours.parquet", columns=["hour_of_day", "split", "precipitation_mm", "is_trace", "is_dry"])
use = (hours["split"] == "test") & hours["hour_of_day"].between(6, 23)
no_trace = ~(hours["precipitation_mm"] > 0).rolling(3, min_periods=1).max().astype(bool)
print("466920 dry service hours Oct-Dec: with trace rule", int((use & hours["is_dry"]).sum()), "| if trace were invisible", int((use & no_trace).sum()))
