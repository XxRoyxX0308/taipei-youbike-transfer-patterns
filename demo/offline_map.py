"""Offline map demo: station types and top corridors in one self-contained HTML file.

The folium maps in ``reports/maps/`` fetch Leaflet, its plugins and the basemap tiles
from the internet, so they show a blank page without Wi-Fi. This script draws the
same data as plain SVG with a little inline JavaScript. The file has no external
references at all, so it opens from a USB stick on any browser.

Usage (after ``ybp run``)::

    python demo/offline_map.py                 # writes demo/out/offline_map.html
    python demo/offline_map.py --out my.html

Inputs: ``data/processed/station_types.parquet``, ``data/processed/stations.parquet``
and ``reports/tables/h4_top_corridors.csv``. Projection: equirectangular, with
longitude scaled by cos(latitude). That is accurate enough at city scale.
"""

from __future__ import annotations

import argparse
import json
import math
import time
from pathlib import Path

import pandas as pd

from youbike_patterns.config import load_config
from youbike_patterns.layout import DataLayout
from youbike_patterns.visualization.style import SERIES

# Descriptive names for the H1 types: they say when bikes arrive, not who rides.
# The repo's own label is shown next to them.
DESCRIPTIVE = {
    "office": "AM-arrival",
    "residential": "PM-arrival",
    "residential (two-way)": "balanced",
    "transit hub": "rental-heavy (mostly MRT exits)",
}
WIDTH, HEIGHT = 1000, 1000


def _projector(lat: pd.Series, lon: pd.Series):
    lat0 = math.radians(float(lat.mean()))
    xs, ys = lon * math.cos(lat0), lat
    x_min, x_max, y_min, y_max = xs.min(), xs.max(), ys.min(), ys.max()
    scale = 0.94 * min(WIDTH / (x_max - x_min), HEIGHT / (y_max - y_min))

    def project(la: float, lo: float) -> tuple[float, float]:
        x = (lo * math.cos(lat0) - x_min) * scale + 0.03 * WIDTH
        y = (y_max - la) * scale + 0.03 * HEIGHT
        return round(x, 1), round(y, 1)

    return project


def build_payload(layout: DataLayout, layout_reports: Path, top_n: int) -> dict:
    types = pd.read_parquet(layout.station_types).dropna(subset=["latitude", "longitude"])
    stations = pd.read_parquet(layout.stations).dropna(subset=["latitude", "longitude"])
    corridors = pd.read_csv(layout_reports / "tables" / "h4_top_corridors.csv").dropna(
        subset=["origin_latitude", "dest_latitude"]
    )
    project = _projector(stations["latitude"], stations["longitude"])

    legend = []
    for type_id, label in (
        types[["type_id", "type_label"]]
        .drop_duplicates()
        .sort_values("type_id")
        .itertuples(index=False)
    ):
        legend.append(
            {
                "id": int(type_id),
                "label": f"T{type_id}: {DESCRIPTIVE.get(label, label)} (repo: {label})",
                "color": SERIES[int(type_id) % len(SERIES)],
                "count": int((types["type_id"] == type_id).sum()),
            }
        )
    points = []
    for row in types.itertuples(index=False):
        x, y = project(row.latitude, row.longitude)
        keeps = (
            "n/a"
            if pd.isna(row.keeps_type_in_test)
            else ("yes" if row.keeps_type_in_test else "no")
        )
        points.append(
            {
                "x": x,
                "y": y,
                "t": int(row.type_id),
                "tip": f"{row.name_en} | {row.name} | T{row.type_id} | "
                f"trip ends Jan-Jun {int(row.learn_trip_ends):,} | same type Oct-Dec: {keeps}",
            }
        )
    background = [
        list(project(la, lo))
        for la, lo in stations[["latitude", "longitude"]].itertuples(index=False)
    ]
    top = corridors.head(top_n)
    peak = float(top["trips"].max())
    lines = []
    for row in top.itertuples(index=False):
        x1, y1 = project(row.origin_latitude, row.origin_longitude)
        x2, y2 = project(row.dest_latitude, row.dest_longitude)
        lines.append(
            {
                "c": [x1, y1, x2, y2],
                "w": round(1 + 7 * row.trips / peak, 2),
                "tip": f"#{row.rank}: {row.origin_name_en} -> {row.dest_name_en} | "
                f"{row.origin_name} -> {row.dest_name} | {int(row.trips):,} trips in 2023",
            }
        )
    return {"legend": legend, "points": points, "background": background, "lines": lines}


TEMPLATE = Path(__file__).with_name("offline_map_template.html")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--config", default=None)
    parser.add_argument("--out", default="demo/out/offline_map.html")
    parser.add_argument("--top", type=int, default=50, help="number of corridors to draw")
    args = parser.parse_args()
    started = time.perf_counter()
    config = load_config(args.config)
    layout = DataLayout(config.paths)
    payload = build_payload(layout, config.paths.reports, args.top)
    data = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")
    html = (
        TEMPLATE.read_text(encoding="utf-8")
        .replace("__DATA__", data)
        .replace("__W__", str(WIDTH))
        .replace("__H__", str(HEIGHT))
    )
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html, encoding="utf-8", newline="\n")
    print(
        f"wrote {out} ({out.stat().st_size / 1024:.0f} KiB): "
        f"{len(payload['points'])} typed stations, "
        f"{len(payload['lines'])} corridors, {time.perf_counter() - started:.1f} s"
    )


if __name__ == "__main__":
    main()
