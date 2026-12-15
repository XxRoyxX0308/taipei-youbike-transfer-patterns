"""STATUS: NOT RUN (stopped after 1 of 9 tiles; no output was used). Recorded as NOT_DETERMINABLE in
external_checks_report.md. Kept for future work only.

Part A, step 1: fetch OpenStreetMap features for Taipei City as of 2023-07-01 from the Overpass API.

Reads no trip data. Writes raw Overpass JSON, one file per tile, to <out_dir> (outside the repo).

Usage: python 05_osm_fetch_overpass.py <out_dir>

Why Overpass and not ohsome: the ohsome v1 API (api.ohsome.org/v1) now redirects to its v2
migration guide, and v2 needs an account API key. Overpass "attic" queries with
[date:"2023-07-01T00:00:00Z"] return OSM as it was at that moment, which is the date the task asked for.
Data (c) OpenStreetMap contributors, ODbL 1.0.
"""

import json
import sys
import time
from pathlib import Path

import requests

URL = "https://overpass-api.de/api/interpreter"
DATE = "2023-07-01T00:00:00Z"
# Loose box around Taipei City (south, west, north, east), cut into tiles; trimmed later by the official boundary.
SOUTH, WEST, NORTH, EAST = 24.95, 121.44, 25.22, 121.67
ROWS, COLS = 6, 6

QUERY = """[out:json][timeout:600][maxsize:1073741824][date:"{date}"];
(
  way["building"]({b});
  relation["building"]({b});
  way["landuse"~"^(commercial|retail|industrial|residential|education)$"]({b});
  relation["landuse"~"^(commercial|retail|industrial|residential|education)$"]({b});
  nwr["amenity"~"^(school|university|college)$"]({b});
  nwr["office"]({b});
);
out tags geom;
"""


def main() -> None:
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    # The first run used a 3 x 3 grid; dense central tiles timed out at the server, so the grid is now
    # 6 x 6. A 6 x 6 cell is skipped when the 3 x 3 tile that contains it (tile_RC.json) was already saved.
    # Overlapping replies are harmless: 06_osm_coverage_gate.py keeps each OSM element once.
    dy, dx = (NORTH - SOUTH) / ROWS, (EAST - WEST) / COLS
    for r in range(ROWS):
        for c in range(COLS):
            path = out / f"tile6_{r}{c}.json"
            if path.exists() or (out / f"tile_{r // 2}{c // 2}.json").exists():
                continue
            box = f"{SOUTH + r * dy:.4f},{WEST + c * dx:.4f},{SOUTH + (r + 1) * dy:.4f},{WEST + (c + 1) * dx:.4f}"
            wait = 30
            for _ in range(6):
                reply = requests.post(URL, data={"data": QUERY.format(date=DATE, b=box)},
                                      headers={"User-Agent": "research-script"}, timeout=900)  # fmt: skip
                if reply.status_code == 200 and reply.text.lstrip().startswith("{"):
                    data = reply.json()
                    if "remark" in data and "runtime error" in data["remark"]:
                        raise SystemExit(f"tile {r}{c}: {data['remark']}")
                    path.write_text(reply.text, encoding="utf-8")
                    print(f"tile {r}{c} {box}: {len(data['elements'])} elements, base {data['osm3s']['timestamp_osm_base']}")
                    break
                print(f"tile {r}{c}: HTTP {reply.status_code}, retry in {wait} s")
                time.sleep(wait)
                wait *= 2
            else:
                raise SystemExit(f"tile {r}{c}: gave up")
            time.sleep(10)  # be polite to the public server
    meta = {"endpoint": URL, "date": DATE, "box": [SOUTH, WEST, NORTH, EAST], "tiles": ROWS * COLS}
    (out / "fetch_meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
