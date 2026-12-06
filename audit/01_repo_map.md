# 01 - Repository map

Audit of branch `main` at commit `e6c1138` (audit branch: `audit/review-v2`). Written 2026-12-06.
Line numbers refer to that commit.

## 1. History and authorship

| Commit | Author (git) | Date | Size | Content |
|---|---|---|---|---|
| `aec96fe` | XxRoyxX0308 (鄞永力) | 2026-12-05 20:15 +08 | 97 files, +34,366 lines | The whole pipeline, all docs, all tests and all generated reports, in one commit |
| `e6c1138` | XxRoyxX0308 (鄞永力) | 2026-12-05 23:42 +08 | 25 files, +6,698 / -1,367 | Gravity null (H4) and typhoon sensitivity (H3), added after the first test-split evaluation |

Facts that matter for the course rules:

* **One person committed 100% of the code.** The README team table (`README.md:170-176`) assigns H1/evaluation to 魏提安 and Spark/H4/maps/demo to 謝尚諳. Neither has written any line of the code they are listed as owning.
* The code arrived as one 34k-line commit. Git cannot show how it was written. Either way, each owner must now be able to explain modules they did not write (see `03_plan.md`, "explainability").

## 2. What exists

About 4,500 lines of Python in `src/youbike_patterns/`, 13 unit-test files, 3 docs, and generated outputs in `reports/`. Data is not committed. `data/manifest.json` holds the SHA-256 of every raw file.

| File | What it does | Pipeline step | Hypothesis |
|---|---|---|---|
| `cli.py` | `ybp` command: collect, verify, cleanse, organize, analyze, visualize, report, run | all | - |
| `config.py`, `configs/pipeline.toml` | Typed config; every threshold, URL, split and seed | all | all |
| `layout.py` | Canonical file paths for every stage | all | - |
| `io.py` | Atomic Parquet, LF-only CSV/JSON writers | 4 | - |
| `logging_utils.py` | Logging setup | - | - |
| `collect/trips.py` | 12 monthly CSVs from data.taipei with pinned resource IDs, parallel | 1 | - |
| `collect/stations.py` | **Live** Taipei and New Taipei YouBike 2.0 feeds (2026 snapshot, not 2023) | 1 | - |
| `collect/weather.py` | CWA CODiS JSON API, station 466920, per month | 1 | H3 |
| `collect/office_calendar.py` | DGPA government office calendar 2023 (holidays and make-up workdays) | 1 | all |
| `collect/http.py`, `collect/context.py`, `collect/manifest.py` | Retries, `.part` downloads, SHA-256 manifest. Skips files whose hash matches (idempotent, `context.py:28-35`) | 1, 7 | - |
| `cleanse/trips.py` | Parses times and durations; drops missing, too short (<30 s), same-station <60 s, too long (>6 h). Return hour = floor(rent hour + 30 min + duration) (`:112-117`) | 2 | all |
| `cleanse/station_names.py` | Name normalisation; alias → exact → `?` wildcard → fuzzy (difflib ≥0.90, digits must agree) → unmatched | 2 | all |
| `cleanse/stations.py` | Merges both station feeds; out-of-bounds coordinates → NaN | 2 | H1, H4 |
| `cleanse/weather.py` | CODiS hour-ending → `hour_start = observed − 1 h` (`:128-131`); -9.8 → 0 mm + `is_trace` | 2 | H3 |
| `cleanse/calendar.py` | DGPA flag `2` → day off | 2 | all |
| `cleanse/runner.py` | Runs cleansing, writes interim Parquet, name map and cleansing report | 2, 4 | - |
| `organize/hours.py` | Hour table: day type, split, rainy (≥0.5 mm), dry (no rain/trace in hour and 2 h before), period | 3 | H3 |
| `organize/disruptions.py`, `configs/typhoon_warnings.csv`, `configs/work_suspensions.csv` | Typhoon days (26) and 1 work-suspension day | 3 | H3 |
| `organize/stations.py` | Station dimension, name keyword tags (campus, mrt, park...) | 3 | H1, H2 |
| `organize/runner.py` | Joins trips to the hour context, writes `processed/trips/month=*/` | 3, 4 | - |
| `analysis/spark.py` | Spark session, pyarrow fallback for Parquet on Windows | 5 | - |
| `analysis/mappers.py`, `analysis/mapreduce.py` | RDD `flatMap` + `reduceByKey` multi-output job: hourly rentals, station-hour, OD pairs, daily destinations | 5 | all |
| `analysis/station_types.py` | H1: profiles, k-means, k selection, ARI/persistence, rule-based type names | 5 | H1 |
| `analysis/commute.py` | H2: AM−PM share to office/campus and to residential types, workday bootstrap | 5 | H2 |
| `analysis/rain.py` | H3: matched rainy vs dry hours, day-cluster bootstrap, placebo, typhoon sensitivity | 5 | H3 |
| `analysis/corridors.py` | H4: pair concentration, Gini, independent and gravity nulls, Jaccard | 5 | H4 |
| `analysis/rules.py` | FP-growth (Spark MLlib) on per-trip attributes | 5 | (H2/H3 context) |
| `analysis/stats.py` | Bootstrap, Gini, top share, Lorenz | 5 | all |
| `visualization/figures.py`, `maps.py`, `style.py` | 8 PNG figures; 2 folium maps (online tiles, `maps.py:25`) | 6 | all |
| `reporting.py` | Generates `reports/FINDINGS.md` from metrics JSON | 6 | all |
| `tests/*.py` (13 files, 77 tests) | Synthetic unit tests. `conftest.py` never touches `data/`. 2 tests are Spark tests | - | - |
| `docs/methodology.md`, `data_dictionary.md`, `data_governance.md` | Method, columns, licences | 7 | all |
| `.github/workflows/ci.yml` | Ruff + pytest on 3.11/3.12 with Java 21 | 7 | - |

## 3. Status per pipeline step (against the team brief)

| Step | Status | Evidence |
|---|---|---|
| 1 Collect (12 CSVs, station list, weather, each with date and hash) | **PARTIAL** | Trips, weather and calendar are pinned and hashed (`pipeline.toml:33-45`, `collect/manifest.py`). The station list is a **live 2026 feed** (`collect/stations.py:3-5`), so its hash changes every run: re-running `collect` on 2026-12-06 gave a different hash and 3,459 stations. No 2023 snapshot is used, although the v3 proposal names the Wayback 2023-10-07 snapshot. |
| 2 Cleanse: broken names | DONE | `cleanse/station_names.py:115-121` (`?` wildcard), aliases CSV |
| 2 Cleanse: return hour = rent hour + duration | DONE (with documented +30 min) | `cleanse/trips.py:112-117`. `return_time` is read only for an audit statistic (`:157-162`) |
| 2 Cleanse: flag duplicates | **MISSING** (flagging) | No duplicate detection anywhere in `cleanse/` (grep "duplic"). 16,699 exact duplicates stay in every table. The audit shows they are consistent with chance collisions (02 DATA-2), so keeping them is defensible, but it is not reported |
| 2 Cleanse: odd durations | DONE | `cleanse/trips.py:143-148`, counted in the report |
| 2 Cleanse: match names to station list | PARTIAL | Only the per-trip-end rate is reported (`cleanse/runner.py:114-136`). The both-ends rate and the trips lost from station-level analyses are not reported, and unmatched ends are skipped silently in `analysis/mappers.py:35-52` |
| 3 Organize/store: Parquet trips, stations, weather | DONE | `organize/runner.py`, Hive-partitioned by month |
| 4 Spark/MapReduce: (station, hour, day type) count; drop-offs per destination and peak; OD pairs | DONE (RDD) | `analysis/mappers.py`, `mapreduce.py`. There is **no** DataFrame `groupBy` twin, and no check of Spark against pandas in the pipeline |
| 5 H1 k-means + Ward check | PARTIAL | k-means only. **No Ward, no gap statistic, no null reference, one seed** (`station_types.py:133-134, 290-303`) |
| 5 H2 | **WRONG (circular)** | Types are named by AM vs PM arrival share (`station_types.py:229-233`). H2 then tests AM vs PM arrival share to those types (`commute.py:122-123`) |
| 5 H3 rate ratio + bootstrap + NB model | PARTIAL | Matched geometric-mean ratio with a rainy-day bootstrap (`rain.py`). **No negative binomial model**, no 1.0 mm sensitivity, no trace category, no temperature control |
| 5 H4 pair counts, lift, FP-growth | PARTIAL | Pair counts and concentration against nulls (`corridors.py`). **No pair lift.** FP-growth is run on trip attributes, not on corridors (`rules.py`) |
| 6 Visualize | DONE | 8 figures, 2 maps. The maps need internet tiles, so the demo is not offline |
| 7 Govern | PARTIAL | Licences and manifest are present (`docs/data_governance.md`). There is no lock file (`pyproject.toml` has only lower bounds), the station snapshot is not reproducible, and there is no personal-data statement |
| Split | Month blocks: Jan–Jun / Jul–Sep / Oct–Dec | `pipeline.toml:126-128`, `organize/hours.py:23-30`. Whole dates, so there is no trip-level leakage. It matches the submitted PDF; it is **not** the 8/1/1 day split under discussion |

## 4. Missing compared with the team brief

1. Duplicate flagging (the evidence supports keeping them, but the count must be reported).
2. Both-ends match rate; accounting of trips dropped from station-level work.
3. A DataFrame `groupBy` equivalent of the MapReduce job, checked row by row against the RDD result and pandas.
4. H1: a null reference (hour-shuffled profiles, random labels), the gap statistic, a Ward check, seed sensitivity and NMI.
5. H2: a test that does not reuse the quantity that defined the labels.
6. H3: the negative binomial model with hour × day type, month and temperature, and SEs clustered by date; a 1.0 mm threshold; a trace category.
7. H4: pair lift with minimum support; FP-growth over corridors in context, if still wanted.
8. A 2023 station snapshot; a lock file; an offline demo.
9. The decision on the minimum activity N (the repo fixes it at 100 trip ends per month, `pipeline.toml:151`, without a sweep).

## 5. Deviations from the submitted proposal

Source of truth: the submitted one-page PDF (`113590032_YouBike_Proposal_OnePage.pdf`, kept outside the repo because it contains student IDs; its text is identical to `YouBike-Project/50_v3/YouBike_Proposal_OnePage.md`). The detailed design is `YouBike-Project/50_v3/YouBike_Term_Project_Proposal_v3.md`.

| # | Topic | PDF says | v3 design says | Repo does | Better, and why | Report sentence needed? |
|---|---|---|---|---|---|---|
| D1 | Split | Jan–Jun / Jul–Sep / Oct–Dec | Same | **Same** (`pipeline.toml:126-128`) | See §6 | Only if we change it |
| D2 | Return hour | rent hour + duration | rent hour + duration, spread over possible hours | floor(rent hour + **30 min** + duration) | Repo. The rent minute is unknown, and the mid-hour assumption is unbiased. This is documented in `docs/methodology.md:34-44` | Yes, one sentence |
| D3 | Duplicates | not mentioned | report them, run with and without | **ignored** | Keep them and report them: they look like chance collisions (02 DATA-2), and removing them moves H3 by < 0.001 | Yes |
| D4 | Too-long trips | not mentioned | flag > 4 h, report with and without | drop > 6 h | Either works if fixed in advance. The repo's choice is documented | Yes, one sentence |
| D5 | Station list | YouBike 2.0 station lists | Wayback 2023-10-07 first, then current feeds | current 2026 feeds only | v3, for reproducibility and for 2023 names | Yes |
| D6 | Weather | CWA 466920 | NCHU mirror of CODiS, h+1 alignment | CODiS JSON API, h+1 alignment (`cleanse/weather.py:46-47`) | Equivalent if the values match (checked in 02) | No |
| D7 | Holidays | not mentioned | weekday/weekend/holidays; LNY and typhoon flagged | DGPA office calendar (holidays and make-up days) + typhoon flags | Repo. More exact | No |
| D8 | H1 method | k-means for station types | k-means k=3..8, **gap statistic vs hour-permuted null**, stability Jaccard, check vs log volume, Ward | k-means, k by validate ARI, rule-based names; **no null, no Ward, no volume check** | v3. Without a null, the stability claim has no baseline (see 02) | Yes |
| D9 | H2 method | morning → offices/campuses, evening → homes | per-destination AM−PM drop-off share, BH-FDR, no net flow | AM−PM share to **types named by that same AM/PM pattern** | Neither as built. The repo test is circular (02, F-H2-1) | Yes, must be rewritten |
| D10 | H3 method | rainy vs similar dry hours | **NB GLM** + matched ratio; 0.5/1.0 mm; trace separate; temperature | matched ratio only; 0.5 mm; trace treated as wet | v3. The NB model is required for "controlling for hour, day type, month" | Yes |
| D11 | H4 method | few pairs carry large share | top-1% share, Gini, Jaccard across months, **lift with expected ≥ 5**, FP-growth + Kulczynski | top-x% share, Gini, independent and gravity nulls, Jaccard; **no lift**; FP-growth on attributes | Repo for nulls (gravity null is a real improvement). v3 for lift | Yes |
| D12 | Post-hoc additions | - | - | Gravity null and typhoon sensitivity added after the test split was seen. They are labelled as such (`methodology.md:133,163,205-207`) | Honest as labelled | Keep the label |
| D13 | Owners | 3 owners | 3 owners | 1 git author for all code | - | Process risk, not a report sentence |
| D14 | Spark env | (none) | PySpark 3.5 + Java 17/21, RDD on WSL/Colab | `pyspark>=4.0` (installs 4.3.0); RDD path runs on Windows (see 02) | Pin both | README |

## 6. Which split the evidence supports

* **What the repo does:** month blocks, by whole date. There is no leakage between splits, because every date belongs to exactly one split (verified in `tests/audit/test_audit_data.py`).
* **Problem with month blocks:** they confound "different data" with "different season". Validate (Jul–Sep) holds summer break and 5 of the 6 typhoons. Test (Oct–Dec) has 21 rainy days. A stability ARI between Jan–Jun and Oct–Dec mixes noise with real seasonal change. The H3 validate estimate moves from −70% to −56% when one typhoon day is removed (`reports/FINDINGS.md`, sensitivity table).
* **8/1/1 whole days within each month, stratified by weekday/weekend, fixed seed:** every split sees every season, so the held-out sets test sampling stability, not seasonal drift. Day-level splitting keeps trips of one day together (no leakage through same-day dependence).
* **Recommendation:**
  * Use 8/1/1 days for H1 stability and for k selection.
  * Keep the month-block result as a secondary "does it survive a season change" check.
  * State the change in the report, because the PDF promised month blocks.
  * For H3 and H4 the split matters little. Use the full year with day-level bootstrap and controls.
