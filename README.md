# Where and When Taipei Rides

**Pattern mining on 7.4 million YouBike rentals that began right after an MRT or bus
ride in Taipei, 2023.**

Taipei published every 2023 YouBike 2.0 rental that started right after the rider left
the MRT or a bus: 7,388,479 trips. This project looks for *patterns* in these
first-mile/last-mile trips, not predictions. It runs an end-to-end, reproducible data
pipeline (download -> cleanse -> organize -> Parquet -> Spark MapReduce, k-means and
FP-growth -> figures and maps) and tests four hypotheses on held-out months.

## Results

H1, H3 and H4 are **supported** on the held-out test months (Oct-Dec 2023). The first
H2 test is **withdrawn** as circular, and a replacement test is pre-registered.
Full numbers, intervals and figures: [`reports/FINDINGS.md`](reports/FINDINGS.md).

| | Verdict | Evidence on the test split |
|---|---|---|
| **H1** | Supported | 4 station types (office, residential, two-way residential, transit hub); ARI 0.93 between learned and test-period types, and 90% of stations keep their type. k = 4 is a modelling choice; k = 2 (preferred by silhouette), other activity thresholds and a whole-day split are reported next to it |
| **H2** | Withdrawn | The first test was circular: station types are named from their AM/PM arrival shares, and H2 measured that same contrast. A replacement test labels destinations from land-use zoning only and is pre-registered in [`audit/05_h2_preregistration.md`](audit/05_h2_preregistration.md). It will be run for the Jan 8 report |
| **H3** | Supported | Rentals are 63% lower in rainy hours than in matched dry hours (95% CI -70% to -53%); a dry-vs-dry placebo shows -0.7%; without typhoon days the drop is 64% (CI -72% to -51%) |
| **H4** | Supported | The busiest 10% of station pairs carry 78% of trips, against 47% under an independent-ends null model. A gravity null that keeps station sizes and trip lengths explains most of this (74%), but the busiest 1% of pairs still carry 45% of trips against 35% |

Two robustness checks were added after the first test-split evaluation. They are
reported next to the pre-registered verdicts and do not change them:

* **H3 without typhoon days.** The estimate is repeated without the 26 days that had a
  typhoon warning in effect, and without the one Taipei work-suspension day. The test
  estimate barely moves. The validate estimate was inflated by that suspension day:
  -56% without it, against -70% with it.
* **H4 against a gravity null.** The independent-ends null implies 5 km trips, while
  transfer trips average under 1 km. A distance-aware null, fitted on the learn split,
  shows that most of the concentration comes from short trips between busy stations.
  The rest comes from specific corridors.

![Concentration over station pairs against two null models, and trip length](reports/figures/h4_lorenz.png)

![Station types: share of a station's trips by hour](reports/figures/h1_type_profiles.png)

Interactive maps: [`reports/maps/station_types.html`](reports/maps/station_types.html),
[`reports/maps/corridors.html`](reports/maps/corridors.html) (download and open in a
browser).

## Hypotheses

| | Hypothesis | Method |
|---|---|---|
| **H1** | Stations form a few stable usage types (office, campus, residential...). | k-means on hourly arrival/departure profiles; k = 4 by choice, k = 2 alongside; stability across periods and on a whole-day split |
| **H2** | Morning riders head to offices and campuses; evening riders to homes. | First test (AM vs PM destination-type shares) withdrawn as circular; replacement with land-use zoning pre-registered |
| **H3** | Riding drops in rainy hours compared with similar dry hours. | Rainy hours matched to dry hours with the same hour, day type and season; placebo check; typhoon-day sensitivity |
| **H4** | A few station-to-station trips carry a large share of all trips. | Top-k share, Gini and Lorenz curve against an independent-ends null and a gravity (size + distance) null |

All four are fitted on **Jan-Jun** (learn), tuned on **Jul-Sep** (validate) and decided
once on **Oct-Dec 2023** (test), with criteria fixed in
[`configs/pipeline.toml`](configs/pipeline.toml). Details:
[`docs/methodology.md`](docs/methodology.md).

## Data lifecycle

```mermaid
flowchart LR
    A[1. Collecting<br/>download, date + SHA-256] --> B[2. Cleansing<br/>station names, return hour]
    B --> C[3. Organizing<br/>join trips, stations,<br/>weather, calendar]
    C --> D[4. Storing<br/>Parquet]
    D --> E[5. Analyzing<br/>Spark MapReduce,<br/>k-means, FP-growth]
    E --> F[6. Visualization<br/>figures, maps]
    A -.-> G[7. Governing<br/>licences, manifest in Git]
```

| Stage | Command | Output |
|---|---|---|
| 1. Collecting | `ybp collect` | `data/raw/`, `data/manifest.json` (URL, retrieval time, SHA-256, licence) |
| | `ybp verify` | Re-hashes raw files against the manifest |
| 2. Cleansing | `ybp cleanse` | `data/interim/` typed tables, cleansing report, station-name map |
| 3-4. Organizing, storing | `ybp organize` | `data/processed/` Parquet: trips, hours, stations |
| 5. Analyzing | `ybp analyze` | Spark counts, station types, `reports/metrics/`, `reports/tables/` |
| 6. Visualization | `ybp visualize` | `reports/figures/*.png`, `reports/maps/*.html` |
| | `ybp report` | `reports/FINDINGS.md` |
| All | `ybp run` | Everything above, in order |

## Data sources

| Dataset | Publisher | Licence |
|---|---|---|
| [Taipei transit-transfer YouBike rentals 2023](https://data.gov.tw/dataset/169174) | Taipei City Department of Transportation | Open Government Data License v1.0 |
| [YouBike 2.0 stations, Taipei](https://data.gov.tw/dataset/137993) and [New Taipei](https://data.ntpc.gov.tw/datasets/010e5b15-3823-4b20-b401-b1cf000550c5) | Taipei City / New Taipei City Governments | Open Government Data License v1.0 |
| [Hourly weather, CWA station 466920 (Taipei)](https://codis.cwa.gov.tw/StationData) | Central Weather Administration | Open Government Data License v1.0 |
| [Government office calendar 2023](https://data.gov.tw/dataset/14718) | Directorate-General of Personnel Administration | Open Government Data License v1.0 |

Data files are not committed. `ybp collect` downloads them (about 900 MB) and records
provenance in [`data/manifest.json`](data/manifest.json); see
[`docs/data_governance.md`](docs/data_governance.md).

## Quick start

Requirements: Python 3.11+, Java 17+ (for Spark), about 2 GB of free disk space.
Everything runs on the CPU.

```bash
git clone <repository-url> && cd taipei-youbike-transfer-patterns
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -e ".[dev]"

ybp run                            # or run the stages one by one, see above
```

Measured on a 20-core laptop with 32 GB of RAM:

| Stage | Time |
|---|---|
| `collect` | about 30 min (data.taipei throttles each connection; the 12 monthly files are fetched in parallel) |
| `cleanse`, `organize` | about 1 min |
| `analyze` | about 20 min, almost all of it the Spark MapReduce pass over 7.4 million trips |
| `visualize`, `report` | a few seconds |

Useful options:

```bash
ybp collect --source weather       # one source only (trips, stations, weather, calendar)
ybp analyze --task rain            # one analysis (counts, station-types, commute, rain, corridors, rules)
ybp --config my.toml run           # alternative configuration
ybp -v cleanse                     # debug logging
```

**Windows note.** Spark's native Parquet reader needs Hadoop's `winutils.exe` and
`hadoop.dll` under `HADOOP_HOME`. Without them, the pipeline loads Parquet into Spark
through pyarrow automatically; results are identical.

## Repository layout

```
configs/
  pipeline.toml            sources, splits, thresholds, Spark settings
  station_aliases.csv      curated renames (e.g. 營建署 -> 國土管理署)
  typhoon_warnings.csv     CWA typhoon warnings of 2023 (H3 sensitivity)
  work_suspensions.csv     Taipei work-suspension days (H3 sensitivity)
data/
  manifest.json            provenance of every raw file (tracked)
  raw/ interim/ processed/ (not tracked; rebuilt by the pipeline)
docs/
  methodology.md           how each hypothesis is tested, and the limitations
  data_dictionary.md       every table and column
  data_governance.md       licences, provenance, reproducibility
reports/
  FINDINGS.md              generated results with verdicts
  figures/ maps/ tables/ metrics/
src/youbike_patterns/
  cli.py                   `ybp` command
  config.py  layout.py     typed configuration and canonical file locations
  collect/                 1. downloaders, manifest, HTTP with retries
  cleanse/                 2. trips, station-name matching, weather, calendar
  organize/                3-4. hour dimension (incl. typhoon days), stations, joined trips
  analysis/                5. Spark session, MapReduce, H1-H4, FP-growth, statistics
  visualization/           6. matplotlib figures, folium maps
  reporting.py             FINDINGS.md generator
tests/                     unit tests (pytest), including Spark MapReduce tests
```

## Development

```bash
pytest                    # unit tests (Spark tests start a local session)
pytest -m "not spark"     # skip Spark
ruff check src tests && ruff format --check src tests
```

### Independent audit

`audit/` holds an independent audit of the pipeline: repo map, findings, plan and
metrics against null models. `tests/audit/` recomputes every reported number from
`data/raw/` without importing `youbike_patterns`:

```bash
pip install -r audit/env/requirements-lock.txt   # exact environment of the audit (adds statsmodels)
pip install -e . --no-deps
ybp collect                                       # the audit needs data/raw/
pytest -m audit                                   # reads cached results in audit/recomputed/
python tests/audit/recompute/r_data.py            # recompute one area from raw (also r_cluster, r_rain, r_corridors, r_spark)
```

Known defects are strict `xfail` tests named after their finding id in
`audit/02_findings.md`. Plain `pytest` skips the audit tests.

See [`CONTRIBUTING.md`](CONTRIBUTING.md).

## Team

| Member | Responsibilities |
|---|---|
| Wei Ti-An (魏提安) | Team lead; station clustering (H1) and evaluation design |
| Yin Yong-Li (鄞永力) | Data pipeline (collecting, cleansing, organizing) and rain analysis (H3) |
| Hsieh Shang-An (謝尚諳) | Spark MapReduce, trip patterns and corridors (H4), maps and demo |

## License

Code: [MIT](LICENSE). Data: Open Government Data License v1.0, attributed to the
publishers listed above.
