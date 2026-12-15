"""Label every Taipei City station from zoning only. Reads no trip data.

Usage: python 03_label_stations.py <repo_root> <main.zip> <detail.zip>

Rules: preregistration_v2_DRAFT.md section 5. From stations.parquet only the ID, names,
city, district and coordinates are read; its trip-count columns are never loaded.
"""

import sys
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import pyogrio
import shapely

HERE = Path(__file__).parent
RADII = (150, 200, 300, 500)  # 150 m is primary; the others are sensitivity only
THRESHOLD = 0.40
CRS = 3826  # amendment A5
NTU_ZONE = "台灣大學用地"  # amendment A9: its largest polygon in the main plan


def load(path: str, shape: str, categories: dict) -> gpd.GeoDataFrame:
    zones = pyogrio.read_dataframe(f"/vsizip/{path}/{shape}.shp", encoding="cp950")
    keys = zip(zones["分區簡稱"].fillna("").str.strip(), zones["使用分區"].fillna("").str.strip(), strict=True)
    zones["category"] = [categories[k] for k in keys]
    zones = zones[zones["category"] != "X"][["category", "分區簡稱", "使用分區", "geometry"]]
    return gpd.GeoDataFrame(zones, geometry=shapely.make_valid(zones.geometry.values), crs=CRS)


def shares(points: gpd.GeoSeries, zones: gpd.GeoDataFrame, radius: int) -> pd.DataFrame:
    buffers = points.buffer(radius, quad_segs=32)
    tree = zones.sindex
    geometry, category = zones.geometry.to_numpy(), zones["category"].to_numpy()
    rows = []
    for buffer in buffers:
        hit = tree.query(buffer, predicate="intersects")
        pieces = shapely.intersection(geometry[hit], buffer)
        row = {}
        for c in "CEIRO":
            row[c] = shapely.union_all(pieces[category[hit] == c]).area / buffer.area
        row["zoned"] = shapely.union_all(pieces).area / buffer.area
        row["touches"] = len(hit) > 0
        rows.append(row)
    return pd.DataFrame(rows, index=points.index)


def label(table: pd.DataFrame) -> np.ndarray:
    work, home = table["C"] + table["E"] + table["I"], table["R"]
    return np.select(
        [(work >= THRESHOLD) & (work > home), (home >= THRESHOLD) & (home > work)],
        ["work_school", "residential"], "mixed",
    )  # fmt: skip


def main() -> None:
    repo, main_zip, detail_zip = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
    codes = pd.read_csv(HERE / "zoning_code_table.csv", keep_default_na=False)
    categories = {(c, n): k for c, n, k in zip(codes["code"], codes["name"], codes["category"], strict=True)}
    detail, plan = load(detail_zip, "細計-面", categories), load(main_zip, "主計圖-面", categories)

    flagged = codes[codes["government_land"] == "yes"]
    government = set(zip(flagged["code"], flagged["name"], strict=True))

    stations = pd.read_parquet(
        repo / "data/processed/stations.parquet",
        columns=["station_id", "name", "name_en", "city", "district", "latitude", "longitude"],
    )
    stations = stations[stations["city"] == "Taipei City"].drop(columns="city").reset_index(drop=True)
    points = gpd.GeoSeries(
        gpd.points_from_xy(stations["longitude"], stations["latitude"]), crs=4326
    ).to_crs(CRS)

    for radius in RADII:
        table = shares(points, detail, radius)
        untouched = ~table["touches"]
        if untouched.any():
            table.loc[untouched] = shares(points[untouched], plan, radius)
        if radius == 150:
            print(f"buffers touching no detailed zone: {int(untouched.sum())} (check A6: at most 5%)")
            print("median zoned share of buffer:", round(table["zoned"].median(), 3),
                  "| max overlap between categories:", round((table[list('CEIRO')].sum(axis=1) - table["zoned"]).max(), 4))  # fmt: skip
            stations["label"] = label(table)
            old = table.assign(I=0.0)
            stations["label_without_industrial"] = label(old)
            # Sensitivity only (A8): government land counted as work/school.
            keys = zip(detail["分區簡稱"].fillna("").str.strip(), detail["使用分區"].fillna("").str.strip(), strict=True)
            as_work = detail.assign(category=["I" if k in government else c for k, c in zip(keys, detail["category"], strict=True)])
            moved = shares(points, as_work, radius)
            stations["label_government_as_work"] = label(moved)
            stations["government_150m"] = (table["O"] - moved["O"]).round(4)
        else:
            stations[f"label_{radius}m"] = label(table)
        names = {"C": "commercial", "E": "school", "I": "industrial", "R": "residential", "O": "other"}
        for c, n in names.items():
            stations[f"{n}_{radius}m"] = table[c].round(4)
        stations[f"unzoned_{radius}m"] = (1 - table["zoned"]).round(4)

    # Sensitivity only (A9): stations inside the NTU main campus zone.
    campus = plan[plan["使用分區"].fillna("").str.strip() == NTU_ZONE]
    campus = campus.geometry.loc[campus.geometry.area.idxmax()]
    stations["in_ntu_main_campus"] = points.within(campus).to_numpy()
    print(f"NTU main campus zone: {campus.area / 1e4:.1f} ha, {int(stations['in_ntu_main_campus'].sum())} stations:",
          stations.loc[stations["in_ntu_main_campus"], "label"].value_counts().to_dict())  # fmt: skip

    first = ["station_id", "name", "name_en", "district", "latitude", "longitude", "label",
             "label_200m", "label_300m", "label_500m", "label_without_industrial",
             "label_government_as_work", "in_ntu_main_campus"]  # fmt: skip
    stations = stations[first + [c for c in stations if c not in first]]
    stations.to_csv(HERE / "station_landuse_labels.csv", index=False, encoding="utf-8-sig")

    counts = pd.DataFrame({
        c: stations[c].value_counts() for c in ("label", "label_200m", "label_300m", "label_500m", "label_without_industrial", "label_government_as_work")
    }).fillna(0).astype(int)  # fmt: skip
    print(counts.to_string())
    print(pd.crosstab(stations["district"], stations["label"]).to_string())
    for r in (200, 300, 500):
        print(f"{r} m gives the same label as 150 m: {100 * (stations[f'label_{r}m'] == stations['label']).mean():.1f}%")
    print("changed by adding industrial land:", int((stations["label"] != stations["label_without_industrial"]).sum()))


if __name__ == "__main__":
    main()
