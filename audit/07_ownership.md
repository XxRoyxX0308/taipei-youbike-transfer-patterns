# 07 - Code ownership and how to explain each file

Git shows one author for every line (finding GOV-1). The course requires each member to explain the code they own. The split below follows the roles in the README. Each owner should be able to answer the "likely question" for every file without notes (plan D11).

Paths are relative to `src/youbike_patterns/` unless stated. Line counts are as of `212a642`.

## 魏提安: lead, clustering (H1), H2, evaluation and reporting

| File | Inputs → outputs | Key decision | Likely professor question |
|---|---|---|---|
| `analysis/station_types.py` (372 lines) | `counts/station_hour.parquet`, `hours.parquet` → `station_types.parquet`, `h1_*.json/csv` | **Profile:** 72 values per station (2 day types × rent/return × 18 hours), normalised to sum to 1. Square-root (Hellinger) transform, then k-means. **Choosing k:** the most stable k on validate (ARI), ties within 0.02 broken by silhouette. **Names:** `label_types` names types from rule-based AM/PM arrival shares | "Why k = 4 when silhouette prefers 2?" Answer from `06_h1_reframe.md` §3: it is a modelling choice; say so |
| `analysis/commute.py` (166) | `counts/daily_destinations`, `station_types.parquet` → `h2_commute.json` | AM − PM share of trips ending at each type; workday bootstrap | "Isn't this circular?" Yes (H2-1). Explain why, and present the pre-registered zoning test (`05_h2_preregistration.md`) |
| `analysis/stats.py` (82) | arrays → numbers | Percentile bootstrap (plain and cluster), Gini, top-share, Lorenz curve | "What does the cluster bootstrap resample, and why days?" Trips on the same day are correlated, so a whole day is the independent unit |
| `analysis/runner.py` (64) | config → runs tasks in order | Fixed order counts → station-types → commute → rain → corridors → rules. Real inputs: `station-types`, `commute`, `rain` and `corridors` read `counts` outputs (`station_types.py:269`, `commute.py:101`, `rain.py:114`, `corridors.py:262`); `commute` also reads `station_types.parquet` (`commute.py:103`); `rules` reads the processed trips and `station_types.parquet`, never counts (`rules.py:38-45`) | "What breaks if `station-types` runs before `counts`?" It has no `station_hour` table to read |
| `reporting.py` (307) | `reports/metrics/*.json`, `cleansing_report.json` → `FINDINGS.md` | Generated, never hand-edited; verdicts come from the metrics | "Where does each verdict's threshold come from?" From the `[analysis.*]` tables in `pipeline.toml` (e.g. `[analysis.corridors] min_top_share`), fixed before the test split was run |
| `configs/pipeline.toml` `[splits]`, `[analysis.station_types]`, `[analysis.commute]` sections | - | Month-block split learn Jan–Jun / validate Jul–Sep / test Oct–Dec | "Why month blocks instead of random days?" They match the proposal, prevent leakage within a day, and give a seasonal hold-out. The cost is a confound with season |
| `tests/test_hypotheses.py` (H1/H2 parts), `tests/test_stats.py` | synthetic data | - | "Do these tests check the real numbers?" No, they use synthetic data. `tests/audit/` checks the real numbers |

## 鄞永力: data pipeline (collect, cleanse, organize) and rain (H3)

| File | Inputs → outputs | Key decision | Likely professor question |
|---|---|---|---|
| `collect/*.py` (trips, stations, weather, office_calendar, http, manifest, context, runner) | URLs in `pipeline.toml` → `data/raw/`, `data/manifest.json` | SHA-256 recorded while downloading; retries; one manifest entry per file | "How do you know the raw files didn't change?" `ybp verify` re-hashes them. Note: the station feed is live, so its hash changes (NAME-4) |
| `cleanse/trips.py` (180) | one monthly CSV → typed trips + `FileReport` | Return hour = floor(rent hour + 30 min + duration), because the raw file only has the hour of the rental | "Why +30 min?" The rent time is only known to the hour, so its expected value is the middle of the hour |
| `cleanse/station_names.py` (140) | raw names + station table → `station_id` per name | Normalise width and prefix; then, in order: curated alias table, exact match on the normalised key, wildcard (`?` = one lost character), fuzzy match above a cutoff (never across different house or lane numbers) | "What happens to names that don't match?" They are kept in the trip table but skipped by station-level jobs: 127,383 trips, now reported (NAME-2) |
| `cleanse/weather.py` (81) | CODiS JSON → `weather_hourly.parquet` | A gauge row stamped h covers hour h−1, so trips in hour h join the row stamped h+1. Trace (−9.8) becomes 0 mm with `is_trace` | "Why h+1?" The audit checked h, h+1 and h+2: h+1 correlates best (−0.61) |
| `cleanse/calendar.py`, `cleanse/stations.py`, `cleanse/runner.py` | raw calendar and station lists → interim tables, `cleansing_report.json` | Make-up workdays come from the DGPA calendar; Taipei and New Taipei stations are merged | "How many rows did cleansing drop, and why?" See `cleansing_report.json`: 1,645 of 7,388,479 |
| `organize/hours.py` (88) | weather + calendar → `hours.parquet` | One row per hour; rainy = ≥ 0.5 mm, with a dry buffer; the split is assigned by date | "Can a trip leak between splits?" Not within a rent date. One edge case: SPLIT-2 |
| `organize/disruptions.py`, `organize/stations.py`, `organize/runner.py` | `configs/*.csv`, interim tables → processed Parquet | 26 typhoon days and 1 work-suspension day flagged separately; station name tags | "Why flag typhoon days instead of dropping them?" So H3 can be run with and without them |
| `analysis/rain.py` (226) | `hourly_rentals`, `hours` → `h3_rain.json` | Each rainy hour matched to dry hours with the same hour of day, day type and split, within ±14 days; geometric-mean log ratio; rainy-day cluster bootstrap; dry-vs-dry placebo | "Is −63% causal?" No, it is an association. The NB model (plan D3) adjusts for month and temperature |
| `config.py`, `layout.py`, `io.py`, `cli.py`, `logging_utils.py` | - | Typed config; one place for every path; LF line endings | "Where would I change the rain threshold?" `pipeline.toml [weather]` |
| `configs/station_aliases.csv`, `typhoon_warnings.csv`, `work_suspensions.csv` | hand-curated | Curated lists, versioned in git | "Where does each typhoon date come from?" CWA warning records |
| `tests/test_trip_cleansing.py`, `test_station_names.py`, `test_weather_and_calendar.py`, `test_hours.py`, `test_disruptions.py`, `test_manifest.py`, `test_config.py`, `test_io.py` | synthetic data | - | - |

## 謝尚諳: Spark MapReduce, corridors (H4), FP-growth, maps and demo

| File | Inputs → outputs | Key decision | Likely professor question |
|---|---|---|---|
| `analysis/mappers.py` (101) | one trip row → `(job, key), count` pairs | **Multi-output MapReduce:** one map pass emits pairs for 4 jobs, and one `reduceByKey` adds them. Standard library only, so Windows Python workers start fast | "Why not a DataFrame `groupBy`?" The course asks for MapReduce. The demo shows that the two give identical results (SPARK-1) and that the RDD path is about 35× slower over the full year |
| `analysis/mapreduce.py` (87) | `data/processed/trips` → `counts/*.parquet` | Collect the small results to the driver and write them with pyarrow (no `winutils` needed) | "What is collected to the driver, and how big is it?" About 6.7 M aggregated rows, not 7.4 M trips |
| `analysis/spark.py` (124) | Parquet → Spark DataFrame | Without Hadoop native IO on Windows, load through pyarrow | "Does this scale?" No: the data must fit in driver memory. It is fine for 7.4 M rows |
| `analysis/corridors.py` (440) | `counts/od_pairs` → `h4_corridors.json`, tables | Top-k share and Gini compared with two nulls: independent ends (rows × columns) and **gravity** (station sizes × distance-band deterrence, fitted by iterative proportional fitting on learn) | "Why is the gravity null the fair comparison?" Transfer trips are short. Compare at equal cell count: 78.4% vs about 72.5% (H4-2) |
| `analysis/rules.py` (176) | trips → FP-growth itemsets and rules | Spark MLlib FP-growth on trip attributes: period, day type, weather, origin type, destination type, duration band | "What did the rules teach you?" Little (H4-4). Keep them out of the demo |
| `visualization/maps.py` (120) | station types, corridors → `reports/maps/*.html` | folium / Leaflet. **Online tiles**, so it needs internet | "Will it work without Wi-Fi?" Not as written. Use `demo/offline_map.py` |
| `visualization/figures.py` (444), `style.py` (101), `__init__.py` | metrics and tables → `reports/figures/*.png` | One style module; every figure has a CSV table behind it | "Which table backs this figure?" `reports/tables/` |
| `tests/test_mappers.py`, `tests/test_spark_io.py` | synthetic trips | Mappers checked against a local (non-Spark) count | - |
| `demo/mapreduce_demo.py`, `demo/offline_map.py` (new on `audit/review-v2`) | one month of trips; station types | See `demo/README.md` | "Show me the MapReduce running." |

## Shared

| File | Owner for questions |
|---|---|
| `README.md`, `docs/methodology.md`, `docs/data_governance.md`, `docs/data_dictionary.md` | Each owner answers for the section of their stages |
| `tests/audit/`, `audit/` | 魏提安 (as lead). Every number is reproducible with `pytest -m audit` and `tests/audit/recompute/` |
