"""Which coordinate system are the zoning files in? (They ship without a .prj.)

Usage: python 02_check_crs.py <detail.zip> <city_gauge_locations.csv>

City rain gauges sit inside named schools, with published WGS84 coordinates. Convert them to
TWD97 / TM2 (EPSG:3826), shift them by a range of offsets, and count how many land in a school
zone. If the files are TWD97 the best offset is (0, 0). If they are TWD67, the best offset is
about (-828, +207) m. Reads no trip data and no YouBike data.
"""

import sys

import geopandas as gpd
import pandas as pd
import pyogrio
from shapely.ops import unary_union

zones = pyogrio.read_dataframe(f"/vsizip/{sys.argv[1]}/細計-面.shp", encoding="cp950")
names = zones["使用分區"].fillna("")
school = unary_union(zones[names.str.contains("國小用地|國中用地|高中用地|高職用地|學校|大學|文教區")].geometry.buffer(0))

places = pd.read_csv(sys.argv[2], encoding="utf-8-sig")
places.columns = ["town", "id", "name", "lon", "lat"]
places = places[places["name"].str.contains("國小|國中|高中|高工|大學")]
points = gpd.GeoSeries(gpd.points_from_xy(places["lon"], places["lat"]), crs=4326).to_crs(3826)

print(f"{len(points)} gauges sited in schools; number landing in a school zone, by offset (m)")
for label, dx, dy in [("TWD97 (no shift)", 0, 0), ("TWD67", -828, 207), ("100 m E", 100, 0), ("100 m W", -100, 0),
                      ("100 m N", 0, 100), ("100 m S", 0, -100), ("400 m E", 400, 0), ("400 m W", -400, 0)]:  # fmt: skip
    moved = points.translate(dx, dy)
    print(f"  {label:18s} ({dx:5d},{dy:4d}): inside {int(moved.within(school).sum())}, "
          f"median distance {moved.distance(school).median():.0f} m")  # fmt: skip
missed = places.loc[~points.within(school).to_numpy(), "name"].tolist()
print("not inside at zero shift:", missed)
