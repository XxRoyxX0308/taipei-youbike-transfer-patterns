"""Interactive HTML maps (folium / Leaflet).

* ``station_types.html`` - stations coloured by type; each type is its own toggleable
  layer, and every marker has a tooltip with its name, type and volume, so identity
  never depends on colour alone.
* ``corridors.html`` - the busiest station-to-station corridors; line width follows
  trip volume, tooltips give both station names and the count.
"""

from __future__ import annotations

import logging

import folium
import pandas as pd

from youbike_patterns.config import Config
from youbike_patterns.io import read_parquet
from youbike_patterns.layout import DataLayout
from youbike_patterns.visualization.style import SERIES

logger = logging.getLogger(__name__)

# A light, keyless basemap that keeps the data marks in front.
TILES = "Esri.WorldGrayCanvas"


def _base_map(config: Config) -> folium.Map:
    return folium.Map(
        location=list(config.visualization.map_center),
        zoom_start=config.visualization.map_zoom,
        tiles=TILES,
        control_scale=True,
    )


def _legend(entries: list[tuple[str, str]], title: str) -> folium.Element:
    rows = "".join(
        f'<div style="display:flex;align-items:center;gap:6px;margin:2px 0">'
        f'<span style="width:10px;height:10px;border-radius:50%;background:{color};'
        f'display:inline-block"></span><span>{label}</span></div>'
        for label, color in entries
    )
    html = (
        '<div style="position:fixed;bottom:24px;left:24px;z-index:9999;background:#ffffff;'
        "padding:8px 10px;border-radius:6px;box-shadow:0 0 0 1px rgba(11,11,11,0.10);"
        'font:12px system-ui,-apple-system,Segoe UI,sans-serif;color:#191919">'
        f'<div style="font-weight:600;margin-bottom:4px">{title}</div>{rows}</div>'
    )
    return folium.Element(html)


def station_type_map(config: Config, layout: DataLayout) -> None:
    types = read_parquet(layout.station_types).dropna(subset=["latitude", "longitude"])
    fmap = _base_map(config)
    labels = types[["type_id", "type_label"]].drop_duplicates().sort_values("type_id")
    entries = []
    for type_id, label in labels.itertuples(index=False):
        color = SERIES[int(type_id) % len(SERIES)]
        entries.append((f"T{type_id}: {label}", color))
        layer = folium.FeatureGroup(name=f"T{type_id}: {label}", show=True)
        for row in types[types["type_id"] == type_id].itertuples(index=False):
            if pd.isna(row.keeps_type_in_test):
                keeps = "too few trips to tell"
            else:
                keeps = "yes" if row.keeps_type_in_test else "no"
            tooltip = (
                f"<b>{row.name_en}</b><br>{row.name}<br>Type T{type_id}: {label}<br>"
                f"Trip ends Jan-Jun: {row.learn_trip_ends:,}<br>Same type in Oct-Dec: {keeps}"
            )
            folium.CircleMarker(
                location=[row.latitude, row.longitude],
                radius=5,
                color="#ffffff",
                weight=1.5,
                fill=True,
                fill_color=color,
                fill_opacity=0.9,
                tooltip=tooltip,
            ).add_to(layer)
        layer.add_to(fmap)
    folium.LayerControl(collapsed=False).add_to(fmap)
    fmap.get_root().html.add_child(_legend(entries, "Station type (learn split)"))
    path = layout.map("station_types")
    path.parent.mkdir(parents=True, exist_ok=True)
    fmap.save(str(path))


def corridor_map(config: Config, layout: DataLayout) -> None:
    corridors = pd.read_csv(layout.table("h4_top_corridors")).dropna(
        subset=["origin_latitude", "dest_latitude"]
    )
    top = corridors.head(config.visualization.corridor_map_top_n)
    fmap = _base_map(config)
    peak = top["trips"].max()
    for row in top.itertuples(index=False):
        tooltip = (
            f"#{row.rank}: <b>{row.origin_name_en}</b> &rarr; <b>{row.dest_name_en}</b><br>"
            f"{row.origin_name} &rarr; {row.dest_name}<br>{row.trips:,} trips in 2023"
        )
        folium.PolyLine(
            locations=[
                [row.origin_latitude, row.origin_longitude],
                [row.dest_latitude, row.dest_longitude],
            ],
            color=SERIES[0],
            weight=1 + 7 * row.trips / peak,
            opacity=0.7,
            tooltip=tooltip,
        ).add_to(fmap)
    path = layout.map("corridors")
    path.parent.mkdir(parents=True, exist_ok=True)
    fmap.save(str(path))


def render_maps(config: Config) -> None:
    layout = DataLayout(config.paths)
    station_type_map(config, layout)
    corridor_map(config, layout)
    logger.info("Maps written to %s", layout.paths.maps)
