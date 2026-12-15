# Status check: land-use H2, nearest rain gauge and final methods

Updated on 2026-12-15, after PR #2 was merged. `main` is at `98ba474`, the merge commit of PR #2. Times are Taipei time (+08:00) unless marked Z (UTC).

| Work item | Status |
|---|---|
| H2 with land-use labels (v2) | **DONE**. Supported (v2, pre-registered, zoning labels) |
| Rain gauge research | **DONE** |
| H3 with the nearest gauge | **DONE (exploratory)**. It cannot change the H3 verdict |
| A14: zoning and gauge files in the manifest, spatial libraries pinned | **DONE** in `f849fc8`. Deviation D1 closed |
| External check, telecom day/night by district (A18) | **DONE**. Weak agreement, expected direction |
| External check, OpenStreetMap 2023 labels | **NOT_DETERMINABLE**. Future work |
| Analysis notebooks | **NOT_STARTED** |
| LaTeX final report | **NOT_STARTED** |

**What needs action:**

1. Write the analysis notebooks. NOT_STARTED.
2. Write the LaTeX final report, due 2027-01-08 (`YB/10_blind/brief.md`). NOT_STARTED.
3. Decide whether to rerun the Spark counts (`ybp analyze --task counts`) on the new master table. PR #2 reused the existing counts.

## A. H2 with land-use labels

Folder: `research/h2_landuse/`.

### A1. Dataset: DONE

| Item | Value | Source |
|---|---|---|
| Name | 臺北市都市計畫使用分區圖 (Taipei zoning map) | `datasets.csv` |
| Publisher | Taipei City Department of Urban Development | `datasets.csv` |
| ID | data.gov.tw 156197 | `datasets.csv` |
| Version | 1 April 2026 (files marked 截至1150401). No other version was found | `datasets.csv`, `report.md` section 2 |
| Licence | Open Government Data License v1.0 | `datasets.csv` |
| Files used | Detailed plan, 15,518 polygons. The main plan (3,840 polygons) was the fallback and was never needed | `datasets.csv` |
| 2023 version | NOT_FOUND | `report.md` section 2 |
| Coordinate system | None declared. Treated as EPSG:3826 | `report.md` section 2, amendment A5 |
| In `data/manifest.json` | Yes, `raw/zoning/main.zip` and `raw/zoning/detail.zip`, with SHA-256, URL, licence and retrieval time | `f849fc8` |

### A2. Station labels: DONE, final after the review

`station_landuse_labels.csv` has 1,826 stations. Counts below were recounted from the file on 2026-12-15. Its SHA-256 is `f501e59f6f112cec680829a0560fdc5b5236e27693ad37f74d003fd56529ef5f`, the same as committed in `8e7d574` (`results/run_log.txt`).

| Column | Meaning | Work/school | Residential | Mixed |
|---|---|---:|---:|---:|
| `label` | **150 m, primary** | **474** | **526** | **826** |
| `label_200m` | 200 m | 448 | 530 | 848 |
| `label_300m` | 300 m | 368 | 482 | 976 |
| `label_500m` | 500 m | 296 | 350 | 1,180 |
| `label_without_industrial` | 150 m, industrial land as "other" | 375 | 526 | 925 |
| `label_government_as_work` | 150 m, government land as work/school | 547 | 525 | 754 |

Before A19 the primary counts were 459, 526 and 841 (`preregistration_v2_DRAFT.md` section 4). `in_ntu_main_campus` marks 59 stations.

### A3. Zoning review and A19: DONE

| Item | Value | Source |
|---|---|---|
| Review | 15 December 2026. Second reading by Claude (chat assistant, separate from the agent that built the table). Approved by Sebastian Vallejos (魏提安) | `preregistration_v2_DRAFT.md` section 11 |
| Changes | One: A19 | Same |
| A19 | The three Dunhua corridor codes move from "other" to commercial, so work/school. Reason: the zone's control points, point 9, default to 第三種商業區 rules (Taipei legal interpretation FE213597) | `preregistration_v2_DRAFT.md`, amendment A19 |
| How it was found | The telecom check (A18) flagged 松山區 first. The decision rests on the regulation, not on the correlation | Same |
| Effect | 15 stations move from mixed to work/school (8 in 松山區, 7 in 大安區). No trip data was read | Same |
| Open points kept | Hospital and medical land stays "other" (limitation L8). Government land stays "other" (sensitivity A8) | `preregistration_v2_DRAFT.md` sections 9 and 11 |

### A4. External checks on the labels

| Check | Status | Result | Source |
|---|---|---|---|
| Telecom day/night population by district (A18, V-TEL) | DONE | All correlations point the expected way, but none is significant. After A19, November 2023: Spearman rho 0.315 for the work/school share (p = 0.32), -0.459 for the residential share (p = 0.13). Before A19 the work/school rho was 0.203 (p = 0.53). n = 12 districts | `external_checks_report.md` Part B; `telecom_district_correlations.csv` |
| OpenStreetMap labels as of 2023-07-01 | NOT_DETERMINABLE | Not run. The ohsome v1 API was shut down on 30 November 2026, and v2 needs an account key. Public Overpass servers failed with 502 and 504 errors (1 of 9 areas downloaded). A retry was stopped because the computer was low on memory. Kept as future work | `external_checks_report.md` Part A |

### A5. Pre-registration: DONE

| Item | Value | Source |
|---|---|---|
| Commit | `8e7d574`, 2026-12-15 18:07 | `git log` |
| Pushed to GitHub | With the results commit `f7bfea4`, 2026-12-15 22:10 | `git log`; deviation P1 (publication order) |
| Amendments | A1 to A19. A18 is the telecom check, A19 the Dunhua change | `preregistration_v2_DRAFT.md` |

### A6. The H2 v2 run: DONE

Run started 2026-12-15T14:02:15Z (22:02:15 Taipei) at HEAD `8e7d574` (`results/h2_report.md`, `results/run_log.txt`). Validate and test were run once each, in the same execution. The verdict comes from test only.

**Who ran it.** Claude Code wrote `07_run_h2.py`. A fresh subagent with no access to the authoring conversation ran it once and returned its outputs unchanged (`results/run_log.txt`, decision D2 of the run log). A separate reviewer (Claude, chat assistant) then recomputed the test effects with its own script, written from the pre-registration without reading `07_run_h2.py`. Delta_W +14.03, Delta_R +16.12, 255,861 AM and 311,175 PM trips and 1,305 stations all match the run (`research/verification/independent_h2_check_output.txt`). Its shuffled-label 95th percentiles (+2.66 and +2.75) use its own seed, so they differ slightly from the run's.

**Test split (October to December 2023).** 1,305 stations, 255,861 AM and 311,175 PM workday trips, 63 workdays. Source: `results/h2_report.md`.

| Condition | Delta_W (work/school, AM minus PM) | Delta_R (residential, PM minus AM) |
|---|---|---|
| Effect | +14.03 points | +16.12 points |
| Holm-adjusted p <= 0.05 (volume-matched null) | 0.0010, yes | 0.0010, yes |
| 95% interval entirely above 0 | +13.69 to +14.36, yes | +15.84 to +16.39, yes |
| Effect at least 2 points | yes | yes |
| Above the shuffled-label 95th percentile | +3.05, yes | +2.69, yes |
| Passes all four | **yes** | **yes** |

Verdict: **H2 supported (an association, at zoning level)**, row 2 of the verdict table (`results/h2_report.md`).

**Validate split (July to September 2023).** Delta_W +14.73, Delta_R +16.48. Both pass all four conditions. Not used for the verdict (`results/h2_report.md`).

**Sensitivity analyses, test.** They cannot change the verdict. Every one with a null passes on both halves (`results/h2_report.md`).

| Analysis | Delta_W | Delta_R |
|---|---:|---:|
| Radius 200 m (A2) | +15.02 | +16.98 |
| Radius 300 m (A2) | +13.65 | +14.34 |
| Radius 500 m (A2) | +10.75 | +7.01 |
| Government land as work/school (A8) | +16.30 | +16.12 |
| Without the NTU main campus (A9) | +9.95 | +15.07 |
| MRT proximity (v1 S1) | +14.03 | +16.12 |
| Continuous shares (v1 S3), no null | +10.87 | +9.94 |
| Without industrial land (NOT PRE-SPECIFIED) | +11.00 | +16.12 |

Without the NTU main campus, Delta_W falls from +14.03 to +9.95 and still passes.

### A7. Deviations

**D1.** "A14 (zoning files in data/manifest.json, spatial library pinned) not done before the run. The labels were computed earlier and their hashes are committed in 8e7d574, so A14 does not change any input. To be completed when the analysis is integrated into the pipeline." (`results/h2_report.md`.) **Closed** in `f849fc8`: both zoning archives and the 204 CODiS gauge files are in `data/manifest.json`, and `geopandas` 1.2.1, `pyogrio` 0.13.0 and `shapely` 2.2.0 are pinned in the optional `geo` group of `pyproject.toml`.

**P1 (publication order).** "The pre-registration (8e7d574) was committed locally at 18:07 on 15 December, before the run at 22:02, but it was pushed to GitHub only together with the results at 22:10. GitHub therefore cannot prove the order; the order rests on local commit dates and on the run logs, which record HEAD 8e7d574 and the input hashes."

Note: D1 to D5 are the labels in `results/run_log.txt`. D2 to D5 there are run decisions (who runs, validate, sensitivities, debugging). P1 is not in the run log.

## B. Rain gauges

Folder: `research/rain_gauges/`.

### B1. Gauges and data: DONE

| Item | Value | Source |
|---|---|---|
| Gauges with all 8,760 hourly records for 2023 | 17 | `codis_hourly_precip_2023.csv` |
| Gauges nearest to at least one station | 13 | `station_to_gauge.csv` |
| Stations assigned | 1,222 | `station_to_gauge.csv` |
| Distance: median, 90th percentile, max | 1.72 km, 2.98 km, 6.13 km | `station_to_gauge.csv` |
| Raw CODiS downloads in `data/manifest.json` | 204 files (17 gauges × 12 months) | `f849fc8` |

### B2. The nearest-gauge H3: DONE, EXPLORATORY

Run started 2026-12-15T14:02:20Z at HEAD `8e7d574` (`results/h3_nearest_gauge_report.md`). It was planned after the October to December result was known, so it cannot change the H3 verdict and has no pass or fail.

| Split | Main H3 (466920, published) | B: 466920 for every area | C: nearest gauge |
|---|---|---|---|
| test | -62.6% (-70.0% to -52.8%) | -63.2% (-70.3% to -53.7%) | **-64.0% (-70.6% to -55.2%)** |
| validate | -70.1% (-86.8% to -49.4%) | -66.4% (-80.6% to -50.6%) | -68.8% (-82.3% to -54.7%) |
| learn | -64.1% (-68.5% to -59.0%) | -65.0% (-69.4% to -59.8%) | -65.5% (-69.6% to -61.0%) |

Source: `results/h3_nearest_gauge_report.md`. C minus B on test is -0.8 points: changing the gauge barely moves the pooled result. The sanity check on 466920 passed with 96 matched rainy hours on 21 days, the same as the main H3.

## C. Pipeline (PR #2)

| Item | Value | Source |
|---|---|---|
| Branch | `feature/final-methods`, from `prereg/h2-landuse-v2` | PR #2 |
| Merged | 2026-12-15 22:48, merge commit `98ba474` (not squash, not rebase). `8e7d574` and `f7bfea4` are ancestors of `main` | `git log`; `git merge-base --is-ancestor` |
| Review | Verbal approval by teammates 鄞永力 and 謝尚諳, recorded in a PR comment. It is not a GitHub review | PR #2 comment |
| Master table v2 | Six new columns per trip: `origin_landuse`, `dest_landuse`, `origin_gauge_id`, `rain_local_mm`, `is_rainy_local`, `is_dry_local` | `352a823` |
| New analysis tasks | `ybp analyze --task landuse` and `--task rain-local` | `8335516` |
| Reproduction test | Pipeline output equals every number in `research/*/results/*.json` at the stored precision | `d0fca54`; `tests/test_reproduction.py` |
| Test suite | 101 passed (91 existing, 10 new) | pytest run, 2026-12-15 |
| Spark counts | Reused, not rerun | PR #2 description |

## D. Other findings

1. **The outage note is still missing from the main H3 report.** `reports/FINDINGS.md` shows the July to September H3 result as -70.1%. Without 2023-08-03 the audit found -55.7% (`e6c1138`; `audit/02_findings.md` H3-3). The nearest-gauge run recomputes it for versions B and C only: -56.7% and -59.4% (`results/h3_nearest_gauge_report.md`). The October to December verdict is not affected.
2. **Git cannot prove that the first pass marks came before the first results.** `aec96fe` holds both. For H2 v2 see deviation P1 (publication order).
3. **Audit recommendations not on `main`:** the negative binomial rain model, a full lock file, pair lift for H4, and the H4 null at an equal number of pairs (`audit/10_task_briefs/`, tasks C1, C2 and C6). PR #2 pins only the spatial libraries.
4. **`data/manifest.json` station feeds.** The live feeds re-downloaded on 2026-12-05 are now committed (`68a00a8`). No trip, weather or calendar hash changed.
