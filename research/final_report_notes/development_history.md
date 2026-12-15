# Project development history

Times are Taipei time (+08:00). Commit dates come from `git log --all`. Work before 2026-12-05 was not in Git, so those dates are **file timestamps** and are weaker evidence.

**Sources.** `UCL/` is `Documents/UCL-Predictor-Project`. `YB/` is `Documents/YouBike-Project`. `audit/` files are on branch `origin/audit/review-v2`, or on `origin/integrate/audit-into-main` for files 12 and 13. All other paths are in this repo.

## 1. Timeline

| Date | What happened | Evidence |
|---|---|---|
| 2026-11-29, 20:55 to 22:00 | **First idea: predict the UEFA Champions League (UCL) 2026-27.** The proposal asked how likely each team was to reach each round and win. A reference model existed and was reviewed the same evening. The review covered 31,307 matches and 465 teams | `UCL/20_validation/repo/PROPOSAL.md`; `UCL/logs/FINAL_REPORT.md` |
| 2026-11-29, 23:42 | **Switch to YouBike.** The first YouBike proposal is saved. It says "The goal is description and pattern discovery, not prediction". Reason for the switch: **NOT_DETERMINABLE** from the files | `YB/00_inbox/YouBike_Term_Project_Proposal.md` |
| 2026-11-29, 23:48 | First data check on January and July. It finds that the return time repeats the rent hour in 100% of rows, and that some names contain "?" | `YB/30_data_check/DATA_CHECK.md` |
| 2026-11-30, 02:59 | Review of the proposal. Hypotheses must be rewritten: H1 could not fail as worded, and the data cannot show stations filling or emptying | `YB/logs/FINAL_REPORT.md` |
| 2026-11-30, 11:48 | First Spark test on Windows, with PySpark 3.5.6. The RDD job crashes. DataFrame counts work. Spark cannot write Parquet, but pyarrow can | `YB/40_v2_audit/spark_out/spark_smoke_results.json` |
| 2026-11-30, 12:06 and 13:50 | Design v3, then the one-page proposal with H1 to H4, three members, and the split January to June, July to September, October to December | `YB/50_v3/` |
| 2026-12-05, 20:15 | **Full pipeline and first 2023 results**, in one commit of 97 files. All four hypotheses are reported as supported | `aec96fe` |
| 2026-12-05, 23:42 | **Gravity null for H4 and typhoon check for H3** added by the teammate, after the first look at the test split. Both are labelled that way | `e6c1138` |
| 2026-12-06, 04:59 to 06:20 | **Independent audit** of `main` at `e6c1138`. Results are recomputed from raw files with separate scripts | `2076caa` to `fc85154`; `audit/00_SUMMARY.md` |
| 2026-12-06, 05:42 | Fix: report the 127,383 trips that have an unmatched station end | `809ecc7`, `34da1fb` |
| 2026-12-06, 14:19 | **New H2 test pre-registered (v1)**, before any zoning file was opened | `ec0032e`; decision rule corrected in `a8cc87d` |
| 2026-12-06, 14:27 | MapReduce demo: one month, RDD against DataFrame, compared key by key | `c374088`, `78267e2` |
| 2026-12-07, 16:30 | **Team decisions applied.** H2 withdrawn as circular. k = 4 stated as a modelling choice. Activity sweep and whole-day split added | `b1a965e` |
| 2026-12-07, 18:20 | Useful parts of the audit taken into `main`: the both-ends match rate and the demo | `6450be5` |
| 2026-12-07, 18:45 | **Project trimmed to the proposal's scope.** The circular H2 code, typhoon check, web maps and corridor stability checks are removed | `626eeba` |
| 2026-12-07, 22:59 to 2026-12-08, 00:50 | H1 gets a gap statistic, two null models, a null for each activity threshold, and neutral type names | `305a792`, `39b4de0`, `affdd3b`, `d6e5b12`, `6f5ba91`, `c7e8621` |
| 2026-12-08, 01:08 | **PR #1 merged into `main`** | `18d4e9d` |
| 2026-12-13 | Presentation notes written. Exported numbers recounted with separate code: no mismatch. Demo run 13 times, with 1 failure | `YB/presentation_briefing.md`; `YB/60_presentation/data/facts.md` |
| 2026-12-14 | Planned presentation date. What happened on the day: **NOT_DETERMINABLE** from the files | `YB/presentation_briefing.md` |
| 2026-12-15 | **Rain gauge research** finished. Plan for a nearest-gauge H3 written | `research/rain_gauges/` |
| 2026-12-15 | **Land-use labels** for 1,826 stations and draft v2 of the H2 pre-registration | `research/h2_landuse/` |
| 2026-12-15 | **External checks.** Telecom day/night population by district (A18): weak agreement, expected direction. OpenStreetMap 2023 check: NOT_DETERMINABLE | `research/h2_landuse/external_checks_report.md` |
| 2026-12-15 | **Zoning review.** Second reading of the code table. One change, A19: the Dunhua corridor codes move to commercial on the zoning regulation. Labels become 474 work/school, 526 residential, 826 mixed | `preregistration_v2_DRAFT.md` section 11, amendment A19 |
| 2026-12-15, 18:07 | **H2 v2 pre-registration committed** locally, with the rain gauge research. Not pushed yet | `8e7d574` |
| 2026-12-15, 22:02 | **H2 v2 and the nearest-gauge H3 run once**, by a fresh agent, at HEAD `8e7d574`. H2 supported. Nearest-gauge H3 (exploratory): -64.0% | `research/h2_landuse/results/run_log.txt`; `research/rain_gauges/results/run_log.txt` |
| 2026-12-15, 22:10 | Results committed and pushed, together with the pre-registration | `f7bfea4` |
| 2026-12-15, 22:18 | A14 done: zoning and CODiS files in `data/manifest.json`, spatial libraries pinned. Deviation D1 closed | `f849fc8` |
| 2026-12-15, 22:40 | `main`'s config gets the four missing station-name keyword lists | `ba10d19` |
| 2026-12-15, 22:48 | **PR #2 merged into `main`** with a merge commit. Verbal approval by two teammates, recorded in a PR comment | `98ba474`; PR #2 |
| 2027-01-08 | Final report due | `YB/10_blind/brief.md` |

## 2. From the UCL idea to YouBike

The two ideas differed in these ways. None of the files says which of them, if any, caused the switch.

| | UCL idea | YouBike |
|---|---|---|
| Goal | Predict matches that had not been played | Find patterns in past trips |
| Data size | 31,307 matches | 7,388,479 rows |
| Team | One person | Three people |
| Known gap in the review | No data source for the 2026-27 season was connected | Return time not published |
| Evidence | `UCL/10_blind/brief.md`; `UCL/logs/FINAL_REPORT.md` | `YB/10_blind/brief.md`; `YB/30_data_check/DATA_CHECK.md`; `reports/FINDINGS.md` |

## 3. How the pipeline was built

All stages arrived in `aec96fe`. Git does not show the order in which they were written.

| Stage | Design choice | Reason | Evidence |
|---|---|---|---|
| Collect | Fixed file IDs. A SHA-256 hash for every file | Anyone can check that they have the same data | `configs/pipeline.toml`; `docs/data.md` |
| Cleanse | Return hour = rent hour + 30 minutes + duration, rounded down to the hour | The published return time carries no information, and the rent minute is unknown | `src/youbike_patterns/cleanse/trips.py` |
| Cleanse | Station names matched in order: alias, exact, wildcard, fuzzy | The trip files give names, not IDs | `docs/methodology.md` |
| Organize | One table with a row per hour holds calendar, weather and split. Trips join to it by rent hour | All hypotheses then share one definition of rainy, dry and workday | `src/youbike_patterns/organize/` |
| Store | Parquet, with trips split by month | Typed columns, readable by both pandas and Spark | `docs/data.md`; `YB/50_v3/YouBike_Proposal_OnePage.md` |
| Count | Three MapReduce jobs in one pass over the trips | Each trip is read once | `docs/methodology.md`; `src/youbike_patterns/analysis/mapreduce.py` |
| Analyze | Learn on January to June, check on July to September, decide on October to December | A pattern counts only if it appears again in months that were not used to find it | `docs/methodology.md` |
| Visualize | Figures and `FINDINGS.md` are generated by code | Numbers are not typed by hand | `README.md` |
| Govern | Settings in one file. Code under MIT, data under the Open Government Data License v1.0. Automatic lint and tests on GitHub | Every threshold can be traced | `configs/pipeline.toml`; `.github/workflows/ci.yml` |

The first version had four counting jobs. `626eeba` removed `daily_destinations`, which only the old H2 test used. The old output file is still on disk.

## 4. The hypotheses

October to December results. Unless another source is given, numbers are from `reports/FINDINGS.md`.

| | Built | First result | Later changes | Current result | Checked by |
|---|---|---|---|---|---|
| H1 station types | `aec96fe` | 4 types, ARI 0.929. Types called office, residential, transit hub | k = 4 stated as a choice (`b1a965e`). Nulls, gap statistic and neutral names (PR #1) | **Supported.** ARI 0.929. The best null value is 0.471. 1,222 stations | Two null models. Whole-day split, ARI 0.898. Audit from raw files, ARI 0.944 (`audit/02_findings.md` H1-1) |
| H2 morning and evening destinations | `aec96fe` | Reported as supported: +32.2 and +30.1 points (`aec96fe`) | Found circular (`b963791`). v1 withdrawn (`b1a965e`). New test pre-registered (`ec0032e`, then v2 in `8e7d574`) and run once (`f7bfea4`) | **Supported (v2, pre-registered, zoning labels).** Delta_W +14.03, Delta_R +16.12 points. Both pass all four conditions (`research/h2_landuse/results/h2_report.md`) | Volume-matched and shuffled-label nulls. Validate also passes. All sensitivity analyses pass. Independent recomputation of Delta_W and Delta_R by a separate reviewer: exact match (`research/verification/independent_h2_check_output.txt`). See sections 5 and 7 |
| H3 rain | `aec96fe` | -62.6%, interval -70.0% to -52.8% | Typhoon check added (`e6c1138`), then removed from `main` (`626eeba`). Nearest-gauge version run as exploratory (`f7bfea4`) | **Supported.** Same number. Nearest gauge (exploratory): -64.0% (-70.6% to -55.2%) (`research/rain_gauges/results/h3_nearest_gauge_report.md`) | Dry-hour placebo, -0.7%. Audit reproduced it exactly, and a second model gave a rate ratio of 0.44 (`audit/02_findings.md` H3-1, H3-4) |
| H4 corridors | `aec96fe` | Top 10% of pairs carry 78.4%. Independent null 47.1% | Gravity null added (`e6c1138`) | **Supported.** 78.4% against 74.4% under gravity | Two null models, 20 samples each. Audit rebuilt both (`audit/02_findings.md` H4-1, H4-2) |
| FP-growth rules | `aec96fe` | 267 rules learned, 238 still hold | None found | Same | Rules are tested again on October to December. The audit did **not** check the counts independently (`audit/02_findings.md`, last table) |

## 5. What the audit changed

| Topic | Audit finding | Result on `main` |
|---|---|---|
| H2 | The test was circular. Labels from the naming rule alone gave +37.2 and +37.4 points. The clusters gave +32.2 and +30.1. Shuffled labels gave about 0 (H2-1; 200 runs in `audit/recomputed/r_cluster.json`) | v1 withdrawn in `b1a965e`. Code removed in `626eeba`. Replaced by H2 v2 with zoning labels, merged in PR #2 |
| H1 nulls | The 0.5 ARI pass mark was inside the range reached by data with no types (H1-3) | Null models added in `39b4de0` and `affdd3b` |
| H1 number of types | Nothing independent supports k = 4 (H1-4) | k = 4 stated as a choice in `b1a965e`. Gap statistic added in `305a792` |
| H1 names | "Office" and "residential" were rule labels, not checked against land use (H1-5) | Neutral names in `d6e5b12` |
| Unmatched trips | 127,383 trips were skipped without being reported (NAME-2) | Reported since `6450be5` |
| H3 model | The negative binomial model from the detailed design was missing (H3-4) | **Not on `main`** |
| H4 comparison | The null uses a different number of pairs, and pair lift is missing (H4-2, H4-3) | **Not on `main`** |
| Lock file | Package versions were not fixed (ENV-2) | **Not on `main`** |

**The H4 gravity model did not come from the audit.** The teammate added it in `e6c1138` on 2026-12-05. The audit started from that commit and confirmed the model.

**PR #1** has 7 commits and changes 22 files. All 3 automatic checks passed. GitHub shows it opened at 01:07:58 and merged at 01:08:10, by the same account, with no GitHub review. The description says it was "merged directly as agreed" and reports a separate check by a reviewer that wrote none of the code. Whether that reviewer was a person or an AI agent: NOT_DETERMINABLE from the PR.

## 6. Work since PR #1

Sources: `status.md` in this folder and the files it cites.

| Item | Status |
|---|---|
| Land-use labels after the zoning review and A19: 474 work/school, 526 residential, 826 mixed (`research/h2_landuse/station_landuse_labels.csv`) | DONE |
| External check, telecom day/night by district (A18). After A19, November 2023: rho 0.315 for work/school (p = 0.32), -0.459 for residential (p = 0.13) (`external_checks_report.md`) | DONE. Weak, expected direction |
| External check, OpenStreetMap 2023 labels (`external_checks_report.md` Part A) | NOT_DETERMINABLE. Future work |
| H2 pre-registration v2 | DONE, `8e7d574` |
| H2 v2 test | DONE, `f7bfea4`. Supported (v2, pre-registered, zoning labels) |
| Rain gauge research: 17 gauges, 13 used, median distance 1.72 km | DONE |
| H3 with the nearest gauge | DONE (exploratory), `f7bfea4`. -64.0% (-70.6% to -55.2%) |
| A14 | DONE, `f849fc8`. Deviation D1 closed |
| Pipeline integration (PR #2) | DONE, merged in `98ba474` |
| Analysis notebooks | NOT_STARTED |
| LaTeX final report | NOT_STARTED |

## 7. How H2 v2 was run

1. Rules first. The pre-registration and the station labels were committed in `8e7d574` at 18:07, before any trip data was read for H2 v2.
2. One author, one runner. Claude Code wrote `07_run_h2.py` and `06_run_nearest_gauge_h3.py`. A fresh agent, with no access to the authoring conversation, ran each script once and returned the outputs unchanged (`research/h2_landuse/results/run_log.txt`, run decision D2).
3. Validate, then test, in one execution. Only test decides (`run_log.txt`, run decision D3).
4. Independent check. A separate reviewer (Claude, chat assistant) wrote its own script from the pre-registration, without reading `07_run_h2.py`. It gives Delta_W +14.03, Delta_R +16.12, 255,861 AM and 311,175 PM trips and 1,305 stations, the same as the run (`research/verification/independent_h2_check_output.txt`).
5. Pipeline check. In PR #2, `tests/test_reproduction.py` recomputes both analyses through `ybp` and matches every stored number (`d0fca54`).

**Deviations.**

- D1: A14 was not done before the run. Closed in `f849fc8` (`research/h2_landuse/results/h2_report.md`).
- P1 (publication order): "The pre-registration (8e7d574) was committed locally at 18:07 on 15 December, before the run at 22:02, but it was pushed to GitHub only together with the results at 22:10. GitHub therefore cannot prove the order; the order rests on local commit dates and on the run logs, which record HEAD 8e7d574 and the input hashes."

**PR #2.** It has 7 commits on top of `f7bfea4`. It was merged with a merge commit, so `8e7d574` and `f7bfea4` keep their hashes on `main`. Two teammates approved it verbally. The approval is recorded in a PR comment, not as a GitHub review (PR #2 on GitHub).
