# Data: sources, provenance and tables

## Sources and licences

All sources are published under the [Open Government Data License v1.0](https://data.gov.tw/license),
which permits reuse with attribution. The code is MIT-licensed; that licence does not
extend to the data.

| Source | Publisher |
|---|---|
| [Taipei transit-transfer YouBike rentals 2023](https://data.gov.tw/dataset/169174) (12 monthly CSV files) | Taipei City Department of Transportation |
| YouBike 2.0 stations, [Taipei](https://data.gov.tw/dataset/137993) and [New Taipei](https://data.ntpc.gov.tw/datasets/010e5b15-3823-4b20-b401-b1cf000550c5) (live feeds) | Taipei City / New Taipei City Governments |
| [Hourly observations, CWA station 466920](https://codis.cwa.gov.tw/StationData) | Central Weather Administration |
| [Government office calendar 2023](https://data.gov.tw/dataset/14718) (workdays vs days off) | Directorate-General of Personnel Administration |

The rental records contain no rider identifiers, only hour-truncated times, station
names and durations.

## Provenance

* `ybp collect` downloads every file and writes one entry per file to
  `data/manifest.json`: URL, retrieval time, SHA-256, size and licence. The manifest is
  committed to Git; the data files are not.
* `ybp verify` re-hashes the files on disk against the manifest.
* The station feeds are live snapshots, so their hashes change between downloads and
  their coordinates reflect the download date, not 2023.
* Source URLs (with the 12 pinned trip-file IDs), every threshold and the random seed
  live in `configs/pipeline.toml`.

## Tables

All derived tables are Parquet. Timestamps are local time (Asia/Taipei).

| Stage | File | Content |
|---|---|---|
| Raw | `data/raw/` | Untouched downloads |
| Cleansed | `data/interim/trips/` | `rent_hour`, `return_hour` (derived), `duration_s`, `origin_name`/`dest_name`, `origin_id`/`dest_id` (null if unmatched) |
| | `data/interim/cleansing_report.json` | Rows read, kept and dropped per rule; station-matching rates |
| | `data/interim/station_name_map.csv` | Every raw station name and its match; used to curate `configs/station_aliases.csv` |
| Organized | `data/processed/hours.parquet` | One row per hour: `split`, `day_type`, `period`, weather, `is_rainy`, `is_dry` |
| | `data/processed/trips/` | Trips joined with their rent-hour context |
| | `data/processed/stations.parquet` | Station attributes, 2023 departures/arrivals, `tag_campus` |
| Analyzed | `data/processed/counts/` | Spark MapReduce outputs: `hourly_rentals`, `station_hour`, `od_pairs` |
| | `data/processed/station_types.parquet` | H1 type per station (learn split) and in the test split |
| Reports | `reports/` | `FINDINGS.md`, `metrics/*.json`, `tables/*.csv`, `figures/*.png` |
