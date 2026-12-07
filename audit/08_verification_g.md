# 08 - Verification G (ec0032e, 212a642, 571169e, c374088)

My own measurements on `audit/claude`. I wrote only this file.

## 1. mapreduce_demo.py

- **OK, timing.** Wall time with `Measure-Command`, Python start and JVM exit included:
  - defaults: **53.1 s** and **59.8 s**;
  - `--month 2023-10`: **52.1 s**.

  Every run exited 0 with `0 mismatched keys`. RDD 25–26 s, DataFrame 6 s, as the README says.
- **OK.** It calls the pipeline's `count_by_key(trips.rdd, map_all_jobs)`.
- **OK, independent pandas recount of 2023-01.** Every count matches the demo:

  | Job | Keys | Total |
  |---|---|---|
  | rows | - | 593,490 |
  | hourly | 663 | 593,490 |
  | station_hour | 368,676 | dep 590,654 / arr 585,262 |
  | od | 140,286 | 582,578 |
  | daily_dest | 90,882 | 585,262 |

- **OK.** Null filters mirror each mapper; TIMESTAMP_NTZ keeps dates aligned.
- **BUG (latent).** The `station_hour` full join does not match null `hour` keys, while the RDD path merges them. It is not triggered: there are 0 null rent/return hours.

## 2. offline_map.py

- **OK, it runs:** 2.2 s, 251 KiB.
- **OK, nothing is fetched.** The scan for src=, href, url(, import, fetch, XHR, `<link`/`<img`/`<iframe`, WebSocket, sendBeacon and eval returned 0 hits. The only "http" is the SVG namespace.
- **OK.** Names use `textContent` only; `</` is escaped.
- **OK, syntax.** `node --check` passes.
- **OK, counts.**
  - Legend 257/320/355/290 equals `station_types.parquet`.
  - 3,459 background dots equal `stations.parquet`.
  - 50 corridor trip counts equal CSV ranks 1–50.
- **OK, renders offline.** Headless Chrome with a dead proxy and NOTFOUND DNS produced 4,681 circles (3,459 + 1,222) and 50 lines.

## 3. 06_h1_reframe.md

The type table matches `h1_type_summary.csv`, and the k table matches `r_cluster.json`.

- **WRONG CLAIM (inherited from 02 H1-2/H1-3).** Some null values are not in `r_cluster.json`:

  | Null | Doc | `r_cluster.json` |
  |---|---|---|
  | Hour-shuffle test-ARI max | 0.43 | 0.449 |
  | Multinomial null, mean / max | 0.33 / 0.51 | 0.30 / 0.42 |
  | Silhouette p95 | 0.059 / 0.152 | 0.049 / 0.137 |
  | Persistence p95 | 0.901 | 0.894 |

  The doc's 0.33/0.51 is the k=4 *validate*-ARI null. The doc's figures appear in no recompute output. Conclusions unchanged.
- **WRONG CLAIM (also in 02 H1-5).** "No structure left for any k 2–8" is false. With role normalisation, k=3 has silhouette 0.203 against a null p95 of 0.196, and k=5 is marginal (0.1065 vs 0.1058).
- **Minor.** Rental shares 0.18 vs 0.09 are not "nearly the same".

## 4. 07_ownership.md (24 claims checked)

**OK:**
- all 18 line counts;
- the +30 min return hour (`trips.py:117`);
- the h+1 weather key (`weather.py:47`) and the −0.61 correlation (02 H3-2);
- ±14 days (`pipeline.toml:176`);
- 1,645 drops (7 + 185 + 1,453);
- 127,383 unmatched trips;
- pyarrow fallback in `spark.py`;
- online Esri tiles;
- IPF gravity fit on learn;
- 72 features;
- 26 typhoon days plus 1 suspension day;
- 6.72 M aggregated rows;
- 35×;
- 78.4% vs 72.5%.

**WRONG CLAIM (minor):**
- **Station-name matching order.** The code runs alias first, then exact, wildcard and fuzzy (`station_names.py:12`).
- **`runner.py` order.** As written, it implies that rain and corridors depend on station types. They depend only on counts.
- **`rules.py` items.** The list omits `day=` and `weather=`.

## 5. 05_h2_preregistration.md

- **OK.**
  - No .shp, .dbf, .zip, .gpkg or `*zoning*` file exists anywhere outside `.venv`.
  - No `data/` file is newer than ec0032e.
  - There is no `audit/h2/` and no zoning script.
  - geopandas and shapely are not installed.
  - The §-references are correct, as are +32/+30/+37/+0.8 pp and the AM/PM bands.
- **WRONG CLAIM (inconsistent decision rule).**
  - The "falsifies" paragraph says H2 is falsified if *either* half fails. The table calls a single pass "partially supported".
  - The paragraph also omits the 2 pp and CI conditions.
  - "Contradicted" (null p5, uncorrected) can co-occur with "one passes", and no precedence is stated.
- **Minor.** The null should sample within each decile.

## 6. Lint and tests

- `ruff check src tests demo`: all passed.
- `pytest -q`: **77 passed, 115 skipped**.
- `pytest -m audit tests/audit -q`: **101 passed, 14 xfailed**.
