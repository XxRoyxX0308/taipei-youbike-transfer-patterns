# Data governance

This document covers the last step of the proposal's data lifecycle: open data,
licences recorded, and scripts and hashes kept in Git.

## Sources and licences

| Source | Publisher | Licence | Access |
|---|---|---|---|
| Taipei transit-transfer YouBike rentals, 2023 (12 monthly CSV files) | Department of Transportation, Taipei City Government | [Open Government Data License v1.0](https://data.gov.tw/license) | [data.gov.tw/dataset/169174](https://data.gov.tw/dataset/169174) |
| YouBike 2.0 stations, Taipei City (live feed) | Department of Transportation, Taipei City Government | Open Government Data License v1.0 | [data.gov.tw/dataset/137993](https://data.gov.tw/dataset/137993) |
| YouBike 2.0 stations, New Taipei City (live API) | New Taipei City Government | Open Government Data License v1.0 | [data.ntpc.gov.tw](https://data.ntpc.gov.tw/datasets/010e5b15-3823-4b20-b401-b1cf000550c5) |
| Hourly observations, CWA station 466920 (Taipei) | Central Weather Administration | Open Government Data License v1.0 | [CODiS](https://codis.cwa.gov.tw/StationData) |
| Government office calendar 2023 | Directorate-General of Personnel Administration | Open Government Data License v1.0 | [data.gov.tw/dataset/14718](https://data.gov.tw/dataset/14718) |
| Typhoon warnings 2023 (issue and lift times, curated in `configs/typhoon_warnings.csv`) | Central Weather Administration | Open Government Data License v1.0 | [CWA typhoon database](https://rdc28.cwa.gov.tw/TDB/) |
| Taipei work-suspension days (curated in `configs/work_suspensions.csv`) | Taipei City Government, as reported by the Central News Agency | Facts only; each row links its source | [CNA, 2 Aug 2023](https://www.cna.com.tw/news/ahel/202308025005.aspx) |

The Open Government Data License v1.0 permits reuse, including commercial reuse, provided
the source is attributed. This repository attributes each source here and in the README.
Its code is MIT-licensed; the licence does not extend to the data.

## Provenance: `data/manifest.json`

`ybp collect` writes one manifest entry per downloaded file:

```json
"raw/trips/youbike_transfer_2023-01.csv": {
  "source": "trips",
  "url": "https://data.taipei/api/dataset/.../resource/.../download",
  "retrieved_at": "2026-12-05T10:03:12Z",
  "sha256": "…",
  "size_bytes": 71238645,
  "license": "Open Government Data License, version 1.0",
  "license_url": "https://data.gov.tw/license",
  "catalogue_url": "https://data.gov.tw/dataset/169174",
  "request": {}
}
```

* The **manifest is committed to Git**; the data files are not (see `.gitignore`).
* `ybp verify` re-hashes every file on disk and reports `ok`, `mismatch` or `missing`.
* `ybp collect` skips files whose hash already matches the manifest. If a source
  publishes different bytes for the same file, the manifest is updated and a warning
  is logged, so changes are visible in `git diff data/manifest.json`.
* Downloads are atomic: a file is written to `*.part` and renamed only after the full
  body has arrived and been hashed.

## Snapshot sources

The station feeds are *live*: they also report current bike counts, and stations are
added, renamed and removed over time. Their retrieval time in the manifest therefore
matters. Coordinates and names reflect the snapshot date, not 2023; the effect on
matching is quantified in `data/interim/cleansing_report.json`.

## Reproducibility

* Source URLs, including the 12 pinned trip-file resource IDs, live in
  `configs/pipeline.toml`.
* Hand-curated reference lists (station-name aliases, typhoon warnings,
  work-suspension days) are CSV files in `configs/`, each row with its source.
* All thresholds and the random seed are configuration values, versioned in Git.
* Every derived file can be rebuilt from the raw files with `ybp cleanse`,
  `ybp organize`, `ybp analyze`, `ybp visualize` and `ybp report`.
* Cleansing keeps a row-level audit: every dropped row is attributed to one rule,
  and the totals must reconcile with the rows read.

## Privacy

The rental records contain no rider identifiers: only hour-truncated times, station
names and durations. No attempt is made to link trips into individual travel histories.
