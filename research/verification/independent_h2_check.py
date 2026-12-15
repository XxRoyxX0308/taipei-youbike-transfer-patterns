"""Independent recomputation of the H2 v2 test effects.

Written separately from research/h2_landuse/07_run_h2.py, without reading its logic,
from the definitions in research/h2_landuse/preregistration_v2_DRAFT.md (8e7d574).
It checks the observed effects, trip counts and null population, and gives a rough
shuffled-label null with its own seed (so its percentile differs slightly from the run).

Usage, from the repo root:  python research/verification/independent_h2_check.py
"""
import numpy as np
import pandas as pd

MONTHS = ["10", "11", "12"]  # test split, Oct-Dec 2023
trips = pd.concat(pd.read_parquet(f"data/processed/trips/month=2023-{m}/part-0.parquet") for m in MONTHS)
labels = pd.read_csv("research/h2_landuse/station_landuse_labels.csv")
labels["sid"] = labels["station_id"].astype(str)


def norm(s):
    return s.astype(str).str.replace(r"\.0$", "", regex=True)


trips["o"], trips["d"] = norm(trips["origin_id"]), norm(trips["dest_id"])
label_of = dict(zip(labels["sid"], labels["label"]))

# Measure population: test-split workday trips, both ends matched, Taipei City destination.
w = trips[(trips["split"] == "test") & (trips["day_type"] == "workday")
          & trips["origin_id"].notna() & trips["dest_id"].notna() & trips["d"].isin(label_of)]
am, pm = w[w["period"] == "am_peak"], w[w["period"] == "pm_peak"]


def share(df, group):
    return 100 * (df["d"].map(label_of) == group).mean()


d_w = share(am, "work_school") - share(pm, "work_school")
d_r = share(pm, "residential") - share(am, "residential")
print(f"AM trips {len(am)}, PM trips {len(pm)}, workdays {w['rent_hour'].dt.date.nunique()}")
print(f"AM hours {sorted(am['hour_of_day'].unique().tolist())}, PM hours {sorted(pm['hour_of_day'].unique().tolist())}")
print(f"Delta_W {d_w:+.2f} pts, Delta_R {d_r:+.2f} pts")

# Null population: stations with at least one trip end in the test split.
ends = set(trips.loc[trips["origin_id"].notna(), "o"]) | set(trips.loc[trips["dest_id"].notna(), "d"])
pop = labels[labels["sid"].isin(ends)]
print(f"Null population {len(pop)} stations: {pop['label'].value_counts().to_dict()}")

a = am["d"].value_counts().reindex(pop["sid"]).fillna(0).to_numpy()
p = pm["d"].value_counts().reindex(pop["sid"]).fillna(0).to_numpy()
lab = pop["label"].to_numpy()


def effects(lb):
    ws, rs = lb == "work_school", lb == "residential"
    return 100 * (a[ws].sum() / len(am) - p[ws].sum() / len(pm)), 100 * (p[rs].sum() / len(pm) - a[rs].sum() / len(am))


rng = np.random.default_rng(1)
null = np.array([effects(rng.permutation(lab)) for _ in range(1000)])
print(f"Shuffled-label null, 95th percentile (seed 1): W {np.percentile(null[:, 0], 95):+.2f}, R {np.percentile(null[:, 1], 95):+.2f}")
