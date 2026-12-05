# 05 Final verification (agent F)

Clean clone of `audit/independent-review` at b963791. `data/raw` was a junction to the original. The original venv was used, with its editable install pointed at the clone and restored afterwards. Only `cleanse` and `organize` were run; `analyze` was not.

## Tests in the clean clone

| Check | Result |
|---|---|
| `pytest -q` | 77 passed, 115 skipped |
| `ruff check src tests` / `ruff format --check` | All checks passed / 69 files formatted |
| `pytest -m audit tests/audit`, as cloned | 99 passed, 2 failed, 1 skipped, 13 xfailed |
| same, after the NAME-2 test edit | 100 passed, 1 failed, 1 skipped, 13 xfailed |
| same, after `git branch main origin/main` | **101 passed, 14 xfailed** |

The two failures:
- the expected strict XPASS of `test_cleansing_report_discloses_both_ends_and_unmatched_trips`;
- `test_teammate_reported_counts`, caused by the clone setup (below), not a defect.

No audit test reads `data/processed/counts`; only `recompute/r_spark.py` does, and its test reads the cached JSON. Counts were not needed and were not copied.

## Fix 809ecc7 + 34da1fb

**Verified.** The diff only adds counters and report keys; `write_parquet` and the trips frame are unchanged. Compared against the frozen pre-fix run-1 copy:
- all 12 interim and 12 processed trip files are equal by content (7,386,834 rows each);
- the name map, stations, calendar and hours tables are equal;
- `cleansing_report.json` is equal apart from the two new keys.

The clone's report gives `both_ends_match_rate` 0.982755 and unmatched origin 30,736, destination 98,288, either end 127,383. My own pandas count over `data/interim/trips` gives the same: 30,736 / 98,288 / 127,383 of 7,386,834, so 1 − 127,383/7,386,834 = 0.9827554.

I removed the xfail from the NAME-2 test and made it assert:
- the exact unmatched counts;
- `rows_kept` = 7,386,834;
- `both_ends_match_rate` within 1e-6 of 1 − 127,383/7,386,834.

It passes in the clone and in the original.

I also forced `r_data.py` to recompute in the clone, against raw data plus the live interim and processed outputs. The new `r_data.json` equals the committed one (the only difference is line endings).

## Independent H2 recompute from raw

The script is `verify_F/scripts/h2_raw.py`. It reads the raw CSVs and the DGPA calendar only, keys stations by raw name, keeps durations from 30 s to 6 h, and labels the 1,247 stations with at least 600 learn trip ends: 378 work, 727 home, 142 mixed.

| | Verifier F | Audit |
|---|---|---|
| H2-1 work effect (test, typed-trip denominator) | **+37.26 pp** | +37.2 (D: +37.24) |
| H2-1 home effect | **+37.42 pp** | +37.4 (D: +37.40) |
| same, all-trips denominator | +36.39 / +36.00 pp | - |
| label permutation, 50 runs | work −0.1 pp (SD 1.6, max +3.1); home −0.5 pp (SD 1.6, max +2.6) | −0.3 pp, SD 1.9 |
| H2-2 campus AM−PM (172 stations) | **+0.81 pp** | +0.8 pp |
| 100 random same-size sets | mean +0.1, p95 **+2.0 pp**; real value at the 81st percentile | p95 +1.8 pp (300 sets) |

**Both CRITICAL findings reproduce.** The labelling rule alone gives about +37 pp. Permuting the labels gives about 0. The campus contrast is not distinguishable from random station sets. My random sets are drawn uniformly from destination names, not matched on volume.

## Does not reproduce from a clean clone

1. `test_teammate_reported_counts` and the H4 corridor test run `git show main:...`. A single-branch clone has only `origin/main`, so the first fails and the second skips. Use `origin/main`, or fall back to it.
2. `recompute/r_cluster.py` defaults `AUDIT_CACHE` to `C:/Users/user/AppData/Local/Temp/claude/audit_cache`, a machine-specific path outside the repo. Tests pass only because the results are cached in `audit/recomputed/*.json`.
3. The data audit tests pass on cached JSON alone, without `data/interim` or `data/processed`. Only the NAME-2 test reads live outputs. A stale cache would therefore go unnoticed unless someone runs `r_data.py`.
4. `reporting.py` now indexes `matching['both_ends_match_rate']` directly. `ybp report` raises a KeyError on any pre-fix `cleansing_report.json` until `cleanse` is re-run.
5. In `02_findings.md`, the claims table still says "Both-ends 98.28% is missing (NAME-2)". It is now reported.
6. The editable install must be re-pointed to verify any clone, because the shared venv imports the original tree.

Not committed. Changed in the original: `tests/audit/test_audit_data.py` and this file.
