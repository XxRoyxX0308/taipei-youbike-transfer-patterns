# Where and When Taipei Rides

**Pattern mining on 7.4 million YouBike rentals that began right after an MRT or bus
ride in Taipei, 2023.**

Taipei published every 2023 YouBike 2.0 rental that started right after the rider left
the MRT or a bus: 7,388,479 trips. This project looks for *patterns* in these
first-mile/last-mile trips, not predictions. A reproducible pipeline (download ->
cleanse -> organize -> Parquet -> Spark MapReduce, k-means and FP-growth -> figures)
tests four hypotheses, fitted on Jan-Jun (learn), checked on Jul-Sep (validate) and
decided once on Oct-Dec 2023 (test). Method: [`docs/methodology.md`](docs/methodology.md).
Data and provenance: [`docs/data.md`](docs/data.md).

## Results

Full numbers, intervals and figures: [`reports/FINDINGS.md`](reports/FINDINGS.md).

| | Hypothesis | Verdict on the test split |
|---|---|---|
| **H1** | Stations form a few stable usage types | **Supported.** 4 types (AM-arrival, balanced, PM-arrival, rental-heavy); ARI 0.93, 90% of stations keep their type. k = 4 is a modelling choice; k = 2 (rental-heavy vs. mixed) is reported next to it, as are other activity thresholds (ARI 0.70-0.93) and a whole-day 8/1/1 split (ARI 0.90) |
| **H2** | Morning riders head to offices and campuses; evening riders to homes | **Supported (v2, pre-registered, zoning labels).** Morning trips end at work/school-zoned stations 14.0 points more often than evening trips (95% CI 13.7 to 14.4), and evening trips end at residential-zoned stations 16.1 points more often (95% CI 15.8 to 16.4). Both halves beat a volume-matched null and a shuffled-label null. The first test (v1) was withdrawn as circular, because its station types were named from the same AM/PM contrast |
| **H3** | Riding drops in rainy hours compared with similar dry hours | **Supported.** Rentals are 63% lower than in matched dry hours (95% CI -70% to -53%); a dry-vs-dry placebo shows -0.7%. Exploratory check with each station's nearest rain gauge: -64.0% (95% CI -70.6% to -55.2%). It does not replace the main result |
| **H4** | A few station-to-station trips carry a large share of all trips | **Supported.** The busiest 10% of pairs carry 78% of trips, against 47% under an independent-ends null. A gravity null (station sizes + trip length) explains most of it (74%) |

![Station types: share of a station's trips by hour](reports/figures/h1_type_profiles.png)

## Pipeline

| Stage | Command | Output |
|---|---|---|
| Collecting | `ybp collect`, `ybp verify` | `data/raw/`, `data/manifest.json` (URL, time, SHA-256, licence) |
| Cleansing | `ybp cleanse` | `data/interim/`: typed trips, cleansing report, station-name map |
| Organizing, storing | `ybp organize` | `data/processed/` Parquet: trips (with zoning label of both ends and local rain at the origin's nearest gauge), hours, stations |
| Analyzing | `ybp analyze [--task counts/station-types/landuse/rain/rain-local/corridors/rules]` | Spark counts, `reports/metrics/`, `reports/tables/` |
| Visualization | `ybp visualize`, `ybp report` | `reports/figures/*.png`, `reports/FINDINGS.md` |
| All | `ybp run` | Everything above, in order |

## Quick start

Requirements: Python 3.11+, Java 17+ (for Spark), about 2 GB of free disk space.

```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e ".[dev]"   # add ",geo" only to rebuild the zoning labels in research/h2_landuse/
ybp run          # about 1 h: 30 min download, 20-60 min Spark counts
pytest           # pytest -m "not spark" skips Spark
ruff check src tests && ruff format --check src tests
```

On Windows without Hadoop's `winutils.exe`, Parquet is loaded into Spark through pyarrow
automatically; results are identical.

## Notebooks

Each notebook installs this package at a pinned commit and calls the same functions as `ybp run`.
It downloads the processed data from the release
[`v-final-data`](https://github.com/XxRoyxX0308/taipei-youbike-transfer-patterns/releases/tag/v-final-data),
checks every file against its SHA-256, and ends by comparing its numbers with the committed results.

| Notebook | What it shows | Colab |
|---|---|---|
| [`00_master_table.ipynb`](notebooks/00_master_table.ipynb) | The master trip table v2: fields, row counts, one real trip before and after | [![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/XxRoyxX0308/taipei-youbike-transfer-patterns/blob/main/notebooks/00_master_table.ipynb) |
| [`01_H1_station_types.ipynb`](notebooks/01_H1_station_types.ipynb) | H1: station types (k-means with two null models) | [![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/XxRoyxX0308/taipei-youbike-transfer-patterns/blob/main/notebooks/01_H1_station_types.ipynb) |
| [`02_H2_landuse.ipynb`](notebooks/02_H2_landuse.ipynb) | H2 v2: zoning labels and the pre-registered test | [![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/XxRoyxX0308/taipei-youbike-transfer-patterns/blob/main/notebooks/02_H2_landuse.ipynb) |
| [`03_H3_rain.ipynb`](notebooks/03_H3_rain.ipynb) | H3: rain, citywide (main) and nearest gauge (EXPLORATORY) | [![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/XxRoyxX0308/taipei-youbike-transfer-patterns/blob/main/notebooks/03_H3_rain.ipynb) |
| [`04_H4_corridors.ipynb`](notebooks/04_H4_corridors.ipynb) | H4: top-10% share with independent and gravity baselines | [![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/XxRoyxX0308/taipei-youbike-transfer-patterns/blob/main/notebooks/04_H4_corridors.ipynb) |
| [`05_FPgrowth.ipynb`](notebooks/05_FPgrowth.ipynb) | FP-growth rules with Spark | [![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/XxRoyxX0308/taipei-youbike-transfer-patterns/blob/main/notebooks/05_FPgrowth.ipynb) |

## Layout

```
configs/                 pipeline.toml (sources, splits, thresholds), station_aliases.csv
data/manifest.json       provenance of every raw file (data itself is not tracked)
research/                H2 v2 pre-registration, zoning labels, rain-gauge research, run logs
docs/                    methodology.md, data.md
notebooks/               Colab notebooks for the final methods (00 to 05)
reports/                 FINDINGS.md, figures/, tables/, metrics/ (generated)
src/youbike_patterns/    collect/ cleanse/ organize/ analysis/ visualization/, cli.py
tests/                   pytest, including Spark MapReduce tests
demo/                    stand-alone MapReduce walk-through
```

## Team

| Member | Responsibilities |
|---|---|
| Wei Ti-An (魏提安) | Team lead; station clustering (H1) and evaluation design |
| Yin Yong-Li (鄞永力) | Data pipeline (collecting, cleansing, organizing) and rain analysis (H3) |
| Hsieh Shang-An (謝尚諳) | Spark MapReduce, trip patterns and corridors (H4), demo |

## License

Code: [MIT](LICENSE). Data: Open Government Data License v1.0, attributed to the
publishers in [`docs/data.md`](docs/data.md).
