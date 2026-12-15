"""Sanity checks on the CODiS precipitation: resolution, clock offset, stuck gauges."""

import sys
from pathlib import Path

import pandas as pd

sys.dont_write_bytecode = True
from importlib import import_module

raw = import_module("03_analyse").hourly_table()
raw["mm"] = raw["precip_raw"].where(raw["precip_raw"] >= 0).mask(raw["precip_raw"] == -9.8, 0.0)
wide = raw.pivot_table(index="hour_start", columns="station_id", values="mm", dropna=False)

print("smallest non-zero reading and share of readings that are multiples of 0.5 mm")
for station in wide:
    wet = wide[station][wide[station] > 0]
    print(f"  {station}: {wet.min():.1f} mm, {100 * ((wet * 2) % 1 == 0).mean():.1f}%")

lowland = [g for g in wide if g not in {"466910", "466930", "C0AC40", "C0AH40"}]
median_others = {g: wide[[x for x in lowland if x != g]].median(axis=1) for g in lowland}
print("correlation with the median of the other lowland gauges at lag -1, 0, +1 h")
for g in lowland:
    print(f"  {g}:", [round(wide[g].corr(median_others[g].shift(k)), 2) for k in (-1, 0, 1)])

print("days with < 0.5 mm while the median of the other lowland gauges had >= 10 mm")
for g in lowland:
    daily = wide[g].resample("D").sum(min_count=20)
    other = wide[[x for x in lowland if x != g]].resample("D").sum(min_count=20).median(axis=1)
    bad = daily[(daily < 0.5) & (other >= 10)]
    print(f"  {g}: {len(bad)}", [str(d.date()) for d in bad.index][:8])

print("monthly totals (mm)")
print(wide.resample("MS").sum().round(0).astype(int).rename(index=lambda d: d.strftime("%m")).T.to_string())
trace = raw[(raw["station_id"] == "466920") & (raw["precip_raw"] == -9.8)]
print("466920 trace hours Oct-Dec:", int((trace["hour_start"] >= "2023-10-01").sum()))
