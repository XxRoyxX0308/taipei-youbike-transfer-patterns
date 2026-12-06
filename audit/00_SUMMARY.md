Current version: branch audit/claude. audit/independent-review is outdated (numbers later corrected by verifiers G, H, I).

# Audit summary: branch `audit/independent-review`

This summarises what was done on this branch, how, and what changed. Start here, then
read `01` → `04`. The base is `main` at `e6c1138`. Nothing on `main` was changed.

## 1. Verdict in five lines

1. The pipeline is well engineered and reproducible. Re-run from raw data on another day and machine, it reproduces every reported metric. Its Spark MapReduce output matches pandas row by row.
2. **H2 "Supported" is not justified.** The test is circular: it measures again the AM/PM rule that named the station types. The one non-circular check finds nothing.
3. **H1 is half true.** The clusters are real structure, far above every null. But they are mostly one axis: the share of a station's trips that are rentals, i.e. closeness to an MRT exit. k = 4 is a choice, not a finding, and the pre-registered pass bars sit inside the null range.
4. **H3 and H4 hold** under every independent check. That includes the negative binomial model the repo lacks (rain rate ratio 0.44 [0.36, 0.55] on test) and a gravity null compared at equal cell count (+6 pp).
5. **Process risk:** one person committed all the code, and the course requires each owner to explain their own modules.

## 2. Approach

| Step | What was done | Where |
|---|---|---|
| Read | Every file, both commits, the submitted proposal PDF and the v3 design | `01_repo_map.md` |
| Reproduce | Fresh venv, then the README exactly: collect → cleanse → organize → analyze → visualize → report, on Windows 11, Python 3.12.10, PySpark 4.3.0, Java 25 | `audit/logs/`, `audit/env/` |
| Recompute | Three independent agents (data; clustering + H2; rain + corridors) and one Spark agent wrote scripts that read **only raw files** and never import the pipeline | `tests/audit/recompute/` |
| Review | A fourth agent re-derived seven key claims and found two interpretation errors, which the original agents then corrected | `audit/recomputed/review_D.md` |
| Nulls | Every H1–H4 score compared with a null: hour-shuffled profiles, a citywide-mean multinomial, random labels, the label rule alone, random station sets, a placebo, and independent and gravity nulls at equal cell count | `04_metrics.md` |
| Fix | Only bugs that are IMPORTANT or worse and have a small local fix: one fix (NAME-2), in two commits | see §4 |
| Verify | A fresh agent that wrote no fix: clean clone, all tests, CRITICAL findings re-checked from raw data | `05a_final_verification.md` |

## 3. Files added or changed

| Path | Type | Purpose |
|---|---|---|
| `audit/00_SUMMARY.md` | new | This file |
| `audit/01_repo_map.md` | new | File map, step status DONE/PARTIAL/MISSING/WRONG, **deviations from the submitted proposal**, split recommendation |
| `audit/02_findings.md` | new | All findings: id, label, severity, file:line, how verified |
| `audit/03_plan.md` | new | Dec 14 minimal demo, Jan 8 report, future phase, owners, explainability risk |
| `audit/04_metrics.md` | new | Every metric we would show, recomputed, against its null |
| `audit/05a_final_verification.md` | new | Report of the independent final verifier |
| `audit/env/requirements-lock.txt` | new | Exact package versions that reproduced the results |
| `audit/logs/*.log` | new | Raw logs of every reproduction step |
| `audit/recomputed/*.json`, `review_D.md` | new | Cached recompute results and the reviewer's report |
| `tests/audit/` | new | `pytest -m audit`: 5 recompute scripts and 5 test files. Skipped in plain `pytest` |
| `tests/audit/ruff.toml` | new | Relaxes only stylistic lint rules for the audit scripts, so CI stays green |
| `src/youbike_patterns/cleanse/runner.py` | **fix** | Report the both-ends match rate and trips with an unmatched end (NAME-2) |
| `src/youbike_patterns/reporting.py` | **fix** | Print those two numbers in FINDINGS.md (NAME-2) |
| `reports/FINDINGS.md` | regenerated | Only the Data line (new numbers) and the timestamp change |
| `docs/data_dictionary.md` | doc | The new report fields |
| `README.md` | doc | "Independent audit" section: how to run it |

No teammate file was deleted. No analysis code or verdict logic was changed.

## 4. Fixes applied (one commit each)

| Commit | Finding | What was wrong | Fix | How verified |
|---|---|---|---|---|
| `809ecc7` | NAME-2 (IMPORTANT) | 127,383 trips (1.72%) with an unmatched station end are silently skipped by every station-level MapReduce job; the report showed only the 99.13% trip-end rate | Count unmatched trips per end, and add `both_ends_match_rate` and `unmatched_trips` to `cleansing_report.json` and the log line | Fixed cleanse run in a scratch directory: 0.982755 and 127,383 / 30,736 / 98,288, equal to the independent recompute |
| `34da1fb` | NAME-2 | FINDINGS.md hid the loss | Data line prints both-ends 98.28% and the 127,383 excluded trips | `ybp report` output checked; regenerated FINDINGS.md differs only on that line and in the timestamp |

## 5. What was deliberately **not** changed (and why)

| Item | Why not fixed in code |
|---|---|
| H2 circularity (CRITICAL) | It is a design problem, not a code bug. Fixing it means choosing a new method, which the team must decide (`03_plan.md` §0). |
| H1 nulls, gap statistic, Ward | Method additions, not bug fixes. Planned as D5/R3. |
| NB model for H3 | Missing method. Planned as D3 (code is ready in `tests/audit/recompute/r_rain.py`). |
| Exact duplicates kept | The evidence says they are chance collisions (DATA-2). Keeping them is correct; it only needs a sentence in the report. |
| Validate H3 −70% outage day | Already disclosed by the teammate; the test split is unaffected. Planned as D4. |
| Null top-share denominators (H4-2) | The error is conservative for the verdict. Planned as D7. |
| `data/manifest.json` changes from re-collecting the live station feed | Not committed: they come from the live feed, not from a decision (NAME-4). |

## 6. Limits of this audit

* The determinism run 2 of `analyze` was stopped by Claude Code because the machine ran low on memory. Cleanse and organize were compared: 36/36 files identical. Analyze reproducibility rests on run 1 vs the teammate's committed outputs.
* The machine's disk was nearly full (2.4 GB free of 448 GB). Raw trip CSVs in `data/raw/trips/` are hard links to the earlier audit's byte-identical copies.
* Unverified independently: the FP-growth rule counts, the corridor Spearman, the gravity top-1% share. They are marked UNVERIFIED in `02_findings.md`.

* Final verifier notes (`05a_final_verification.md`):
  * After pulling this branch, re-run `ybp cleanse` before `ybp report`. A cleansing report written by the old code lacks the new fields, so `ybp report` stops with a KeyError.
  * Audit tests that compare with the teammate's results use `git show main:`, so a local `main` branch must exist (`git branch main origin/main` in a single-branch clone).
  * `r_cluster.py` caches to a temp path on this machine; it is recomputed when the path is missing.

## 7. How to re-run everything

```bash
pip install -r audit/env/requirements-lock.txt && pip install -e . --no-deps
ybp collect && ybp run         # about 40 min; Java 21 or 25 both work with PySpark 4.3
pytest                         # unit tests (77)
pytest -m audit                # audit tests, from cached JSON
python tests/audit/recompute/r_cluster.py   # any recompute from raw (r_data, r_rain, r_corridors, r_spark)
```
