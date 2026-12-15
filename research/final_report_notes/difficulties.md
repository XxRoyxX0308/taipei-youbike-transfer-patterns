# Difficulties and how we handled them

**Sources.** `audit/` files are on branch `origin/audit/review-v2`. `YB/` is `Documents/YouBike-Project`. `CR` is `data/interim/cleansing_report.json`. Codes such as H2-1 are finding numbers in `audit/02_findings.md`. Other paths are in this repo.

Status: DONE means handled and visible in the current results. PARTIAL means work remains.

## Data

| Difficulty | Why it mattered | What we did | Status | Evidence |
|---|---|---|---|---|
| The return time is a copy of the rent hour, in 100% of rows | We could not see when bikes arrived. H1 needs arrivals | Rebuilt it: rent hour + 30 minutes + duration, rounded down to the hour. 566,817 trips (7.7%) now end in a later hour. It is still an estimate | DONE | CR; `cleanse/trips.py`; `YB/60_presentation/data/return_hour_fix.csv` |
| Duration is text, such as `00:42:38` | It cannot be added to a time | Parsed to seconds. 0 rows failed. Dropped 185 trips under 30 seconds and 1,453 over 6 hours | DONE | CR; `configs/pipeline.toml` |
| Times are given only to the hour | The exact minute is unknown, so peak edges are blurred | Assumed the middle of the hour. All analysis is by hour. Listed as a limit | DONE | `docs/methodology.md` |
| Trips give station names, not IDs. Some characters are lost as "?" | Without an ID there is no location and no reliable join | Matched in order. Distinct names: 6 by alias, 2,253 exact, 7 by wildcard, 1 fuzzy, 31 unmatched | DONE | CR; `configs/station_aliases.csv` |
| Some names never match | 0.87% of trip **ends** are unmatched. That removes 1.72% of **trips** (127,383) from station work | Kept them in city totals. Left them out of station analysis. Both rates are now reported | DONE | CR; `809ecc7`; NAME-2 |
| The station list is a live 2026 feed, not a 2023 one | Stations closed or renamed since 2023 can be missing | Added aliases for renamed places. A 2023 snapshot was suggested but is not used | PARTIAL | `docs/data.md`; NAME-4; `audit/03_plan.md` R5 |
| 16,699 exact duplicate rows | They could be double records | Kept them. The audit found they look like chance matches, because times are only to the hour. The design document said they would be removed. `FINDINGS.md` does not mention them | PARTIAL | DATA-2; `YB/50_v3/YouBike_Term_Project_Proposal_v3.md` |
| The data holds only rides that follow the MRT or a bus | It cannot show all YouBike use, or stations filling and emptying | Dropped the net-flow idea. Results describe transfer rides only | DONE | `YB/logs/FINAL_REPORT.md`; `docs/methodology.md` |

## Weather and calendar

| Difficulty | Why it mattered | What we did | Status | Evidence |
|---|---|---|---|---|
| Trace rain is coded -9.8. It appears in 806 hours at 466920 | Read as a number it is wrong. Read as dry it hides drizzle | Stored as 0 mm with a trace flag. A trace hour is neither rainy nor dry | DONE | `hours.parquet`; `docs/methodology.md`; H3-2 |
| Weather rows are stamped at the end of the hour | Rain would be joined to the wrong hour of trips | Moved each row to the hour it covers | DONE | `cleanse/weather.py`; H3-2 |
| One gauge stands for the whole city | It misses local rain. When the Nangang gauge has rain, 466920 also has rain only 25% of the time. For Wenshan it is 41% | Studied 17 gauges and assigned one to each of 1,222 stations. Median distance is 1.72 km. Ran an exploratory nearest-gauge H3: -64.0% (-70.6% to -55.2%), next to the main -62.6%. The main H3 still uses one gauge | DONE (exploratory) | `research/rain_gauges/gauge_summary.csv`, `station_to_gauge.csv`; `research/rain_gauges/results/h3_nearest_gauge_report.md` |
| Automatic gauges do not report trace rain | They would count drizzle as dry. Only 466910, 466920 and 466930 report it | An hour is dry only if 466920 also shows no rain and no trace. Used in the nearest-gauge run | DONE | `codis_hourly_precip_2023.csv`; `analysis_plan_nearest_gauge.md` |
| Gaps in gauge data are coded -999.5 and -999.6 | They could be read as rain values. CODiS does not explain the codes, so "missing" is our inference | Every negative value except -9.8 counts as missing | DONE | `research/rain_gauges/report.md` section 2 |
| Weekdays are not always workdays | 17 weekdays were days off and 6 weekend days were make-up workdays | Used the official office calendar, not the day of the week | DONE | `hours.parquet`; CAL-1 |
| One day had no service: 2023-08-03, during a typhoon | It made the July to September rain effect look larger: -70.1%, against -55.7% without that day | First shown as a separate check. That check was later cut from `main`, and the current report does not mention the outage. The October to December verdict is not affected | PARTIAL | `e6c1138`; `626eeba`; H3-3 |

## Spark and the demo

| Difficulty | Why it mattered | What we did | Status | Evidence |
|---|---|---|---|---|
| Spark could not write Parquet on Windows, because Hadoop's `winutils` was missing | Our storage format did not work in Spark | pyarrow reads the files and passes them to Spark, then writes the results | DONE | `YB/40_v2_audit/spark_out/spark_smoke_results.json`; `analysis/spark.py` |
| RDD jobs crashed on Windows with PySpark 3.5.6 and 4.1.1 | The MapReduce step could not run | The pipeline uses PySpark 4.3.0 and mappers in plain Python. No crash in the audit. The cause of the first crashes is NOT_DETERMINABLE | DONE | `YB/40_v2_audit/step1_v2_audit.md`; ENV-1; SPARK-1 |
| RDD is slower than DataFrame | Full year: 1,915 s against 55 s. One month: 17.1 s against 4.3 s | Kept RDD to show map and reduce. Checked it against DataFrame: 0 mismatched keys | DONE | `audit/recomputed/r_spark.json`; `YB/demo_saved_output.txt` |
| We only ran on one computer | We cannot claim results about a cluster | Said so clearly. Spark runs in local mode | DONE | `configs/pipeline.toml` (`local[*]`) |
| The live demo failed once in 13 runs. Spark's temporary folder disappeared. Cause: NOT_DETERMINABLE | It could fail in front of the class | Kept a saved output as a backup. Ten later runs passed | DONE | `YB/presentation_briefing.md` |

## Hypotheses

| Difficulty | Why it mattered | What we did | Status | Evidence |
|---|---|---|---|---|
| H1: the data does not give a natural number of types | The gap statistic picks no k from 2 to 8. Silhouette prefers k = 2 (0.344 against 0.233 for k = 4) | Said that k = 4 is our choice. It is the smallest k that separates morning from evening arrivals. k = 2 is shown next to it | DONE | `reports/FINDINGS.md`; `b1a965e`; `305a792` |
| H1: the pass mark was weak | We asked for ARI of at least 0.5. Data with no types reaches 0.471. With no activity threshold it reaches 0.945 | Kept the pass mark, but compare the result with the null. Real data gives 0.929 | DONE | `reports/FINDINGS.md`; `39b4de0`; `affdd3b` |
| H1: "90% of stations keep their type" sounded like proof | Shuffled data reaches 88.9% (95th percentile) | The report says this number is not evidence of types | DONE | `reports/FINDINGS.md` |
| H1: "office" and "residential" claimed too much | The clusters only know when trips happen, not what is near a station | Renamed to AM-arrival, balanced, PM-arrival and rental-heavy. FP-growth still uses the old names in the code | DONE | `d6e5b12`; `docs/h1_notes.md` |
| H2: the test was circular | Types were named from morning and evening arrivals, then used to test morning against evening. The naming rule alone gave +37.2 and +37.4 points. The clusters gave +32.2 and +30.1. Shuffled labels gave about 0 | Withdrew v1. Pre-registered v2 with labels from the zoning map only, and ran it once. Supported: Delta_W +14.03, Delta_R +16.12 points | DONE | H2-1; `b1a965e`; `8e7d574`; `research/h2_landuse/results/h2_report.md` |
| H2: the zoning map is only available as an April 2026 version | The trips are from 2023. No 2023 version was found | Use it and list the date gap as a limit | PARTIAL. Cannot be fixed with public data | `research/h2_landuse/datasets.csv`, `report.md` section 2 |
| H2: some zoning codes were hard to group | The Dunhua corridor codes were first classed "other". The telecom check flagged 松山區 first | Second reading of the code table. A19 moved the three codes to commercial on the zoning regulation (FE213597). 15 stations moved from mixed to work/school. Labels: 474, 526, 826 | DONE | `preregistration_v2_DRAFT.md` section 11, A19 |
| H2: one campus could drive the result | The NTU main campus has 59 work/school stations | Sensitivity analysis without it. Delta_W falls from +14.03 to +9.95 and still passes | DONE | `research/h2_landuse/results/h2_report.md` |
| H2: outside checks of the labels were hard to get | Village telecom data is paid. OSM history needed ohsome, which shut down its v1 API on 30 November 2026. Public Overpass servers failed with 502 and 504 errors, and a retry was stopped for low memory | Used free district telecom data (A18): weak agreement, expected direction. OSM check NOT_DETERMINABLE, kept as future work | PARTIAL | `research/h2_landuse/external_checks_report.md` |
| H2 v2: A14 not done before the run (deviation D1) | The zoning files were not in the manifest and the spatial library was not pinned | Label hashes were already committed in `8e7d574`, so no input changed. Completed later | DONE in `f849fc8` | `research/h2_landuse/results/h2_report.md` |
| H2 v2: GitHub cannot prove the rules came first (deviation P1, publication order) | The pre-registration and the results were pushed together | "The pre-registration (8e7d574) was committed locally at 18:07 on 15 December, before the run at 22:02, but it was pushed to GitHub only together with the results at 22:10. GitHub therefore cannot prove the order; the order rests on local commit dates and on the run logs, which record HEAD 8e7d574 and the input hashes." | Reported, cannot be fixed | `git log`; `research/h2_landuse/results/run_log.txt` |
| H2: the zoning files declare no coordinate system, and streets are blank | A wrong system would shift every station. 53% of stations fall outside every zone | Tested with 27 gauges located in schools: 23 land in a school zone under TWD97, 2 under TWD67. Used 150 m buffers instead of points | DONE | `research/h2_landuse/report.md` section 2 |
| H3: the October to December result was already known | A new version tested on the same months cannot be a fresh test | The nearest-gauge version is labelled exploratory. It cannot change the verdict | DONE | `analysis_plan_nearest_gauge.md` |
| H4: a large share for the top pairs is not enough evidence | Busy stations and short rides create concentration by themselves | Added two baselines. Independent: 47.1%. Gravity: 74.4%. Observed: 78.4% | DONE | `reports/FINDINGS.md`; `e6c1138` |
| Some checks were added after we saw the test results | They could look planned in advance | Labelled them as added later. The gravity null and the typhoon check were marked this way | DONE | `e6c1138`; `docs/methodology.md`, Limitations |

## Pipeline integration (PR #2)

| Difficulty | Why it mattered | What we did | Status | Evidence |
|---|---|---|---|---|
| `main`'s config was missing four station-name keyword lists (mrt, park, hospital, market) | `main` could not rebuild its own committed H1 tag table, and H2's MRT analysis needs `tag_mrt` | Copied the lists unchanged from the audit branch | DONE | `ba10d19` |
| The local processed data had been built by unmerged audit-branch code | It had columns that `main`'s code does not make. A rebuild on the new branch first dropped `tag_mrt` | Restored the data with the audit code, added the keyword lists, rebuilt, and checked that all shared columns are identical | DONE | PR #2 description; `ba10d19` |
| Spark counts were reused, not rerun, in PR #2 | The station-hour counts were made before the master table gained six columns. The counts do not use those columns | Said so in the PR. A rerun is left as an open task | PARTIAL | PR #2 description |
| Review of PR #2 | It needed team review before merging | Two teammates approved it verbally. The approval is recorded in a PR comment, not as a GitHub review | PARTIAL | PR #2 comment |

## Team workflow and AI tools

| Difficulty | Why it mattered | What we did | Status | Evidence |
|---|---|---|---|---|
| The first 2 commits held the whole pipeline, from one account | Each member must be able to explain their part | The audit mapped files to owners and prepared likely questions. Who wrote each file is NOT_DETERMINABLE from Git | PARTIAL | `git log`; GOV-1; `audit/07_ownership.md` |
| Three people shared one repo | Changes could overwrite each other | Audit on its own branch. Task rules: one branch per task, small diffs, checks before a pull request. A written "no force push" rule: NOT_DETERMINABLE | DONE | `audit/10_task_briefs/README.md`; `git branch -a` |
| Review before merging | Errors could reach `main` | PR #1 passed 3 automatic checks and reports a separate check of its numbers. PR #1 was merged without a GitHub review, 12 seconds after it was opened | PARTIAL | PR #1 on GitHub; `18d4e9d` |
| Test rules could be changed after seeing results | That would make a pass meaningless | Wrote the original H2 pre-registration (`ec0032e`) before the zoning files were opened. The v2 amendments were written after the zoning files were opened and the zoning code table was built, but before any trip data was read for H2. v2 was committed at 18:07 and run at 22:02 on 15 December. Every change is logged. Git cannot prove the order for the **first** criteria, because `aec96fe` holds both criteria and results. For v2, see deviation P1 (publication order) | PARTIAL | `ec0032e`; `aec96fe`; `8e7d574`; `preregistration_v2_DRAFT.md` |
| We used AI coding assistants | AI can write confident mistakes | Recomputed results from raw files with separate scripts, then had other agents check those. The checks caught real errors, such as wrong null values and an invalid H2 check. 35 of the 60 commits on all branches name Claude as co-author (count on 15 December, after PR #2). The 10 newest commits, for H2 v2 and PR #2, name no AI tool. For H2 v2, one agent wrote the scripts and a fresh agent ran each once. A separate reviewer (chat assistant) recomputed Delta_W and Delta_R with its own script, with an exact match | DONE | `research/verification/independent_h2_check_output.txt`; `git log --all`; `audit/00_SUMMARY.md`; `764dbad`; H2-3 |
| AI use is not visible on `main` | The course may require disclosure. The rule itself: NOT_DETERMINABLE | No commit on `main` names an AI tool, and neither do its documents. AI use in the teammate's commits: NOT_DETERMINABLE. The team agreed a disclosure sentence, now in `story_DRAFT.md` lesson 7. It is not on `main` yet | PARTIAL | `git log main`; text search of `origin/main` |
