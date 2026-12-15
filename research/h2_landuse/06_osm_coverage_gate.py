"""STATUS: NOT RUN. Part A was stopped on 2026-12-15 and recorded as NOT_DETERMINABLE in
external_checks_report.md. Kept for future work only.

Part A, step 2: OSM coverage gate, run before any OSM labelling. Reads no trip data.

Usage: python 06_osm_coverage_gate.py <overpass_dir> <town_boundaries.zip>

Station inputs: coordinates (station_landuse_labels.csv) and official district
(station_official_district.csv, from 04_telecom_district_check.py). Nothing else.

Usable feature (fixed before the gate was run):
  landuse in {commercial, retail, industrial, residential, education}, or
  building in {office, commercial, retail, industrial, school, university, college,
               apartments, residential, house, dormitory}, or
  amenity in {school, university, college}, or any office=* tag.
Gate, per official district (12 districts):
  (a) share of 150 m station buffers that intersect at least one usable feature >= 0.80;
  (b) share of building footprint area (all building=* polygons, by centroid district) whose
      own tags make it usable (building value above, or amenity/office on the building) >= 0.50.
  The gate passes only if both hold in every district.
"""

import json
import sys
from pathlib import Path

import geopandas as gpd
import pandas as pd
import shapely
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import polygonize, unary_union

HERE = Path(__file__).parent
CRS = 3826
RADIUS = 150
GATE_A, GATE_B = 0.80, 0.50
LANDUSE = {"commercial", "retail", "industrial", "residential", "education"}
BUILDING = {"office", "commercial", "retail", "industrial", "school", "university", "college",
            "apartments", "residential", "house", "dormitory"}  # fmt: skip
AMENITY = {"school", "university", "college"}


def usable(tags: dict) -> bool:
    return (tags.get("landuse") in LANDUSE or tags.get("building") in BUILDING
            or tags.get("amenity") in AMENITY or "office" in tags)  # fmt: skip


def line(coords: list) -> LineString | None:
    pts = [(p["lon"], p["lat"]) for p in coords if p]
    return LineString(pts) if len(pts) >= 2 else None


def geometry(e: dict):
    if e["type"] == "node":
        return Point(e["lon"], e["lat"])
    if e["type"] == "way":
        pts = [(p["lon"], p["lat"]) for p in e.get("geometry", []) if p]
        if len(pts) >= 4 and pts[0] == pts[-1]:
            return shapely.make_valid(Polygon(pts))
        return LineString(pts) if len(pts) >= 2 else None
    outer = [line(m["geometry"]) for m in e.get("members", []) if m.get("type") == "way" and m.get("role") != "inner" and "geometry" in m]
    inner = [line(m["geometry"]) for m in e.get("members", []) if m.get("type") == "way" and m.get("role") == "inner" and "geometry" in m]
    shell = unary_union(list(polygonize([g for g in outer if g is not None])))
    if shell.is_empty:
        return None
    hole = unary_union(list(polygonize([g for g in inner if g is not None])))
    return shapely.make_valid(shell.difference(hole) if not hole.is_empty else shell)


def load(folder: Path) -> tuple[gpd.GeoDataFrame, list[str]]:
    seen, rows, stamps = set(), [], []
    for path in sorted(folder.glob("tile*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        stamps.append(data["osm3s"]["timestamp_osm_base"])
        for e in data["elements"]:
            key = (e["type"], e["id"])
            if key in seen:
                continue
            seen.add(key)
            g = geometry(e)
            if g is None or g.is_empty:
                continue
            tags = e.get("tags", {})
            rows.append({"osm_type": e["type"], "osm_id": e["id"], "building": tags.get("building"),
                         "landuse": tags.get("landuse"), "amenity": tags.get("amenity"),
                         "office": tags.get("office"), "usable": usable(tags), "geometry": g})  # fmt: skip
    return gpd.GeoDataFrame(rows, geometry="geometry", crs=4326), sorted(set(stamps))


def main() -> None:
    folder, town_zip = Path(sys.argv[1]), sys.argv[2]
    towns = gpd.read_file(f"/vsizip/{town_zip}/TOWN_MOI_1140318.shp")
    towns = towns[towns["COUNTYNAME"] == "臺北市"][["TOWNNAME", "geometry"]].to_crs(CRS)
    city = shapely.union_all(towns.geometry.values)

    features, stamps = load(folder)
    print("Overpass timestamp_osm_base of the tile replies:", stamps, "| query date: 2023-07-01T00:00:00Z")
    features = features.to_crs(CRS)
    features = features[features.intersects(city)].copy()
    features.to_file(folder / "osm_taipei_2023-07-01.gpkg", driver="GPKG")  # kept outside the repo
    print("features in Taipei City:", len(features))
    print(features.assign(polygon=features.geom_type.str.contains("Polygon")).groupby(["osm_type", "polygon", "usable"]).size().to_string())

    is_poly = features.geom_type.str.contains("Polygon")
    buildings = features[features["building"].notna() & is_poly].copy()
    buildings["area_m2"] = buildings.geometry.area
    cent = gpd.GeoDataFrame(geometry=buildings.geometry.representative_point(), crs=CRS)
    buildings["district"] = gpd.sjoin(cent, towns, how="left", predicate="within")["TOWNNAME"].to_numpy()
    buildings = buildings[buildings["district"].notna()]
    grouped = buildings.groupby("district")
    by_area = pd.DataFrame({
        "buildings": grouped.size(),
        "building_area_ha": grouped["area_m2"].sum() / 1e4,
        "share_building_area_usable": buildings[buildings["usable"]].groupby("district")["area_m2"].sum() / grouped["area_m2"].sum(),
    }).fillna(0)  # fmt: skip

    labels = pd.read_csv(HERE / "station_landuse_labels.csv", encoding="utf-8-sig", usecols=["station_id", "latitude", "longitude"])
    official = pd.read_csv(HERE / "station_official_district.csv", encoding="utf-8-sig")
    stations = labels.merge(official[["station_id", "official_district"]], on="station_id", validate="1:1")
    points = gpd.GeoSeries(gpd.points_from_xy(stations["longitude"], stations["latitude"]), crs=4326).to_crs(CRS)
    good = features[features["usable"]].reset_index(drop=True)
    hit = good.sindex.query(points.buffer(RADIUS, quad_segs=32).values, predicate="intersects")
    stations["touches_usable"] = False
    stations.loc[sorted(set(hit[0])), "touches_usable"] = True
    by_buffer = stations.groupby("official_district").agg(stations=("station_id", "size"), share_buffers_with_usable=("touches_usable", "mean"))

    table = by_buffer.join(by_area, how="outer")
    table.index.name = "district"
    table["gate_a_pass"] = table["share_buffers_with_usable"] >= GATE_A
    table["gate_b_pass"] = table["share_building_area_usable"] >= GATE_B
    table["district_pass"] = table["gate_a_pass"] & table["gate_b_pass"]
    passed = bool(table["district_pass"].all()) and len(table) == 12
    total = pd.DataFrame({
        "stations": [len(stations)], "share_buffers_with_usable": [stations["touches_usable"].mean()],
        "buildings": [len(buildings)], "building_area_ha": [buildings["area_m2"].sum() / 1e4],
        "share_building_area_usable": [buildings.loc[buildings["usable"], "area_m2"].sum() / buildings["area_m2"].sum()],
        "district_pass": [passed],
    }, index=pd.Index(["Taipei City (all)"], name="district"))  # fmt: skip
    table = pd.concat([table, total]).round({"share_buffers_with_usable": 4, "share_building_area_usable": 4, "building_area_ha": 1})
    table.to_csv(HERE / "osm_coverage_by_district.csv", encoding="utf-8-sig")
    print(table.to_string())
    print("GATE", "PASSES" if passed else "FAILS")

    tags = (buildings.groupby(buildings["building"].where(buildings["building"].isin(BUILDING | {"yes"}), "other"))["area_m2"].sum()
            / buildings["area_m2"].sum()).sort_values(ascending=False).round(4)  # fmt: skip
    tags.rename("share_of_building_area").to_csv(HERE / "osm_building_tag_shares.csv", encoding="utf-8-sig")
    print(tags.to_string())


if __name__ == "__main__":
    main()
