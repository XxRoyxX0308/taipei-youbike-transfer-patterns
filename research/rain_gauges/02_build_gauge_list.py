"""Build gauges.csv from the CODiS station list, the CWA station table and CWA open data.

Usage: python 02_build_gauge_list.py <repo_root> <source_dir>

<source_dir> must hold these downloaded files:
  station_list.json  POST https://codis.cwa.gov.tw/api/station_list
  state.html         https://hdps.cwa.gov.tw/static/state.html
  O-A0002-001.json, O-A0001-001.json, O-A0003-001.json
                     https://cwaopendata.s3.ap-northeast-1.amazonaws.com/Observation/<id>.json
"""

import html
import json
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

TAIPEI = {"臺北市", "台北市"}
MAX_KM = 2.0
DISTRICT = re.compile(r"(中正|大同|中山|松山|大安|萬華|信義|士林|北投|內湖|南港|文山|永和|三重|汐止)區")


def haversine(lat1, lon1, lat2, lon2):
    lat1, lon1, lat2, lon2 = map(np.radians, (lat1, lon1, lat2, lon2))
    h = np.sin((lat2 - lat1) / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin((lon2 - lon1) / 2) ** 2
    return 2 * 6371.0088 * np.arcsin(np.sqrt(h))


def main() -> None:
    repo, source = Path(sys.argv[1]), Path(sys.argv[2])
    here = Path(__file__).parent
    stations = pd.read_parquet(
        repo / "data/processed/stations.parquet", columns=["city", "latitude", "longitude"]
    )
    taipei = stations[stations["city"] == "Taipei City"]

    rows: dict[str, dict] = {}

    def row(station_id: str) -> dict:
        return rows.setdefault(station_id, {"station_id": station_id, "sources": []})

    page = (source / "state.html").read_text(encoding="utf-8")
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", page, re.S):
        cells = [
            re.sub("<[^>]+>", "", html.unescape(c)).strip()
            for c in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)
        ]
        if len(cells) < 13:
            continue
        match = DISTRICT.search(cells[7])
        row(cells[0]).update(
            name=cells[1], hdps_type=cells[2], altitude_m=cells[3], longitude=float(cells[4]),
            latitude=float(cells[5]), county=cells[6], address=cells[7],
            district=match.group(0) if match else None, hdps_data_start=cells[8],
            hdps_closed=cells[9] or None, notes=cells[10] or None,
        )  # fmt: skip
        row(cells[0])["sources"].append("CWA-state.html")

    codis = json.loads((source / "station_list.json").read_text(encoding="utf-8"))
    for group in codis["data"]:
        for item in group["item"]:
            entry = row(item["stationID"])
            entry.setdefault("name", item.get("stationName"))
            entry.setdefault("county", item.get("countryName"))
            entry.setdefault("altitude_m", item.get("altitude"))
            entry.setdefault("latitude", item.get("latitude"))
            entry.setdefault("longitude", item.get("longitude"))
            entry.update(codis_start=item.get("stationStartDate"), codis_end=item.get("stationEndDate") or None)
            entry["sources"].append("CODiS")

    for dataset in ("O-A0002-001", "O-A0001-001", "O-A0003-001"):
        payload = json.loads((source / f"{dataset}.json").read_text(encoding="utf-8"))
        for item in payload["cwaopendata"]["dataset"]["Station"]:
            geo = item["GeoInfo"]
            point = next(c for c in geo["Coordinates"] if c["CoordinateName"] == "WGS84")
            entry = row(item["StationId"])
            entry.setdefault("name", item["StationName"])
            entry.setdefault("county", geo["CountyName"])
            entry.setdefault("altitude_m", geo.get("StationAltitude"))
            entry.setdefault("latitude", float(point["StationLatitude"]))
            entry.setdefault("longitude", float(point["StationLongitude"]))
            entry["district"] = geo["TownName"]  # live value wins over the parsed address
            if item.get("Maintainer"):
                entry["maintainer"] = item["Maintainer"]
            entry["sources"].append(dataset)

    table = pd.DataFrame(rows.values())
    table["km_to_nearest_taipei_youbike"] = [
        haversine(a, o, taipei["latitude"].to_numpy(), taipei["longitude"].to_numpy()).min()
        for a, o in zip(table["latitude"], table["longitude"], strict=True)
    ]
    inside = table["county"].isin(TAIPEI)
    near = ~inside & (table["km_to_nearest_taipei_youbike"] <= MAX_KM)
    table = table[inside | near].copy()
    table["scope"] = np.where(table["county"].isin(TAIPEI), "Taipei City", "New Taipei, <= 2 km")

    def kind(station_id: str) -> str:
        if station_id.startswith("46"):
            return "CWA manned (46)"
        for prefix, label in (("C0", "CWA automatic weather (C0)"), ("C1", "CWA automatic rain (C1)"),
                              ("C2", "CWA agricultural (C2)"), ("CAA", "CWA-maintained, CAA series"),
                              ("A0A", "CWA-maintained, A0A series")):  # fmt: skip
            if station_id.startswith(prefix):
                return label
        return "other agency"

    table["type"] = table["station_id"].map(kind)
    agency = table["type"] == "other agency"
    table["open_during_2023"] = [
        "NOT_DETERMINABLE" if not (isinstance(s, str) or isinstance(h, str))
        else ("yes" if min(x for x in (s, h) if isinstance(x, str)) <= "2023-01-01"
              and not isinstance(e, str) else "no")
        for s, h, e in zip(table["codis_start"], table["hdps_data_start"],
                           table["codis_end"].fillna(table["hdps_closed"]), strict=True)
    ]  # fmt: skip
    hourly = pd.read_csv(here / "codis_hourly_precip_2023.csv", usecols=["station_id"])
    records = hourly["station_id"].value_counts()
    table["codis_2023_hourly_records"] = table["station_id"].map(records).fillna(0).astype(int)
    table["sources"] = table["sources"].map(lambda s: "; ".join(dict.fromkeys(s)))
    order = [
        "station_id", "name", "type", "scope", "county", "district", "latitude", "longitude",
        "altitude_m", "codis_start", "codis_end", "hdps_data_start", "hdps_closed",
        "open_during_2023", "codis_2023_hourly_records", "km_to_nearest_taipei_youbike",
        "maintainer", "address", "notes", "sources",
    ]  # fmt: skip
    table = table[order].round({"km_to_nearest_taipei_youbike": 2}).sort_values("station_id")
    agency = agency.reindex(table.index)
    table[~agency].to_csv(here / "gauges.csv", index=False, encoding="utf-8-sig")
    table[agency].to_csv(here / "gauges_other_agencies.csv", index=False, encoding="utf-8-sig")
    print(len(table[~agency]), "CWA gauges;", int(agency.sum()), "other-agency gauges")
    print(table[~agency][["station_id", "name", "district", "open_during_2023", "codis_2023_hourly_records"]].to_string())


if __name__ == "__main__":
    main()
