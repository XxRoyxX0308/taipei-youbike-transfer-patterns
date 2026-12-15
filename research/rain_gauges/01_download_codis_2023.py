"""Download 2023 hourly observations from CODiS for every candidate gauge.

Usage: python 01_download_codis_2023.py <raw_cache_dir>

The endpoint and form fields are the ones the CODiS website itself uses, and the ones in
src/youbike_patterns/collect/weather.py. One request = one gauge-month; 1 s pause.
Raw JSON goes to the cache directory (large, reproducible). The precipitation column of
every record goes to codis_hourly_precip_2023.csv next to this script.
"""

import calendar
import csv
import json
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

URL = "https://codis.cwa.gov.tw/api/station"
GAUGES = {
    "466910": "cwb", "466920": "cwb", "466930": "cwb",
    "C0A770": "auto_C0", "C0A980": "auto_C0", "C0A9C0": "auto_C0", "C0A9F0": "auto_C0",
    "C0AC40": "auto_C0", "C0AC70": "auto_C0", "C0AC80": "auto_C0", "C0AH40": "auto_C0",
    "C0AH70": "auto_C0", "C0AI40": "auto_C0", "C1AC50": "auto_C1", "C1AI50": "auto_C1",
    # New Taipei, within 2 km of a Taipei City YouBike station
    "C0AH10": "auto_C0", "C0AI30": "auto_C0",
}  # fmt: skip


def fetch(station: str, station_type: str, month: int) -> bytes:
    start = f"2023-{month:02d}-01T00:00:00"
    end = f"2023-{month:02d}-{calendar.monthrange(2023, month)[1]}T23:59:59"
    form = {
        "date": f"{start}.000+08:00", "type": "report_date", "stn_ID": station,
        "stn_type": station_type, "more": "", "start": start, "end": end, "item": "",
    }  # fmt: skip
    request = urllib.request.Request(
        URL, data=urllib.parse.urlencode(form).encode(), headers={"User-Agent": "research-script"}
    )
    for attempt in range(5):
        try:
            with urllib.request.urlopen(request, timeout=120) as response:
                body = response.read()
            json.loads(body)
            return body
        except (OSError, ValueError) as error:
            print(f"  retry {station} {month}: {error}", flush=True)
            time.sleep(5 * (attempt + 1))
    raise RuntimeError(f"failed: {station} month {month}")


def main() -> None:
    cache = Path(sys.argv[1])
    cache.mkdir(parents=True, exist_ok=True)
    output = Path(__file__).with_name("codis_hourly_precip_2023.csv")
    with output.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["station_id", "observed_at", "precip_raw", "precip_flag"])
        for station, station_type in GAUGES.items():
            total = 0
            for month in range(1, 13):
                path = cache / f"{station}_2023-{month:02d}.json"
                if not path.exists():
                    path.write_bytes(fetch(station, station_type, month))
                    time.sleep(1.0)
                data = json.loads(path.read_text(encoding="utf-8"))["data"]
                for record in data[0]["dts"] if data else []:
                    rain = record.get("Precipitation") or {}
                    writer.writerow(
                        [station, record["DataTime"], rain.get("Accumulation"), rain.get("Accumulationf")]
                    )
                    total += 1
            print(station, total, flush=True)


if __name__ == "__main__":
    main()
