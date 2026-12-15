"""Part B: district-level check of the zoning labels against MOI telecom day/night population.

Reads no trip data. Station inputs are only the coordinates and zoning labels in
station_landuse_labels.csv. Validation only: nothing here labels a station.
Correlations are reported for the primary labels (label) and, as reporting only, for the
pre-registered A8 sensitivity labels (label_government_as_work). Neither changes a label rule.

Usage: python 04_telecom_district_check.py <town_boundaries.zip>
  town_boundaries.zip: NLSC 鄉(鎮、市、區)界線1140318.zip from data.gov.tw 7441.

Inputs in external_data/:
  moi_162907_day_2020-11.csv    data.gov.tw 162907, resource 2 (the one that matches MOI's published total)
  moi_162908_night_2020-11.csv  data.gov.tw 162908
  taipei_weekly_1308_telecom_2023-11.csv  typed from 市政統計週報 No. 1308 (Taipei DBAS, 2024-11-13),
                                          values in units of 10,000 people, one decimal
"""

import sys
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd

HERE = Path(__file__).parent
EXT = HERE / "external_data"
SEED = 20261206  # same seed as the H2 pre-registration draws
PERMUTATIONS = 100_000


def spearman(x: pd.Series, y: pd.Series, rng: np.random.Generator) -> tuple[float, float]:
    """Spearman rho and a two-sided permutation p-value (exact enough for n = 12)."""
    rx, ry = x.rank().to_numpy(), y.rank().to_numpy()
    rho = np.corrcoef(rx, ry)[0, 1]
    draws = np.array([np.corrcoef(rx, rng.permutation(ry))[0, 1] for _ in range(PERMUTATIONS)])
    p = (1 + np.sum(np.abs(draws) >= abs(rho) - 1e-12)) / (PERMUTATIONS + 1)
    return float(rho), float(p)


def main() -> None:
    towns = gpd.read_file(f"/vsizip/{sys.argv[1]}/TOWN_MOI_1140318.shp")
    towns = towns[towns["COUNTYNAME"] == "臺北市"][["TOWNNAME", "geometry"]]
    assert len(towns) == 12, len(towns)

    labels = pd.read_csv(HERE / "station_landuse_labels.csv", encoding="utf-8-sig",
                         usecols=["station_id", "district", "latitude", "longitude", "label", "label_government_as_work"])  # fmt: skip
    points = gpd.GeoDataFrame(labels, geometry=gpd.points_from_xy(labels["longitude"], labels["latitude"]), crs=4326)
    joined = gpd.sjoin(points, towns.to_crs(4326), how="left", predicate="within")
    labels["official_district"] = joined["TOWNNAME"].to_numpy()
    print("stations with no official district:", int(labels["official_district"].isna().sum()))
    moved = labels[labels["district"] != labels["official_district"]]
    print("stations whose listed district differs from the official polygon:")
    print(pd.crosstab(moved["district"], moved["official_district"]).to_string())
    labels[["station_id", "district", "official_district"]].to_csv(
        HERE / "station_official_district.csv", index=False, encoding="utf-8-sig")  # fmt: skip

    shares = pd.crosstab(labels["official_district"], labels["label"], normalize="index")
    gov = pd.crosstab(labels["official_district"], labels["label_government_as_work"], normalize="index")
    counts = labels["official_district"].value_counts()

    day = pd.read_csv(EXT / "moi_162907_day_2020-11.csv", encoding="utf-8-sig", skiprows=[1], dtype={"TOWN_ID": str})
    night = pd.read_csv(EXT / "moi_162908_night_2020-11.csv", encoding="utf-8-sig")
    day = day[day["COUNTY"] == "臺北市"].set_index("TOWN")
    night = night[night["縣市名稱"] == "臺北市"].set_index("鄉鎮市區名稱")
    print("2020-11 Taipei totals: weekday day", int(day["DAY_WORK"].sum()), "| weekday night", int(night["平日夜間停留人數_統計"].sum()))

    y2023 = pd.read_csv(EXT / "taipei_weekly_1308_telecom_2023-11.csv").set_index("district")

    table = pd.DataFrame({
        "stations": counts,
        "share_work_school_150m": shares["work_school"],
        "share_residential_150m": shares["residential"],
        "share_mixed_150m": shares["mixed"],
        "gov_as_work_share_work_school_150m": gov["work_school"],
        "gov_as_work_share_residential_150m": gov["residential"],
        "weekday_day_2023_11": (y2023["weekday_day_10k"] * 10_000).astype(int),
        "weekday_night_2023_11": (y2023["weekday_night_10k"] * 10_000).astype(int),
        "weekday_day_2020_11": day["DAY_WORK"].astype(int),
        "weekday_night_2020_11": night["平日夜間停留人數_統計"].astype(int),
    })  # fmt: skip
    table.index.name = "district"
    table["day_night_ratio_2023_11"] = table["weekday_day_2023_11"] / table["weekday_night_2023_11"]
    table["day_night_ratio_2020_11"] = table["weekday_day_2020_11"] / table["weekday_night_2020_11"]
    table = table.sort_values("day_night_ratio_2023_11", ascending=False)

    rng = np.random.default_rng(SEED)
    rows = []
    # Primary rows first, in the original order, so their permutation draws are unchanged.
    for label_set, prefix in (("primary (label)", ""), ("A8 sensitivity (label_government_as_work)", "gov_as_work_")):
      for month in ("2023_11", "2020_11"):
        for share in ("share_work_school_150m", "share_residential_150m"):
            rho, p = spearman(table[f"day_night_ratio_{month}"], table[prefix + share], rng)
            rows.append({"label_set": label_set, "telecom_month": month.replace("_", "-"), "station_share": share, "n_districts": len(table),
                         "spearman_rho": round(rho, 3), "permutation_p_two_sided": round(p, 4)})  # fmt: skip
    corr = pd.DataFrame(rows)

    out = table.round({c: 4 for c in table.columns if c.startswith(("share", "gov_as_work", "day_night"))})
    out.to_csv(HERE / "telecom_district_check.csv", encoding="utf-8-sig")
    corr.to_csv(HERE / "telecom_district_correlations.csv", index=False, encoding="utf-8-sig")
    print(out.to_string())
    print(corr.to_string(index=False))


if __name__ == "__main__":
    main()
