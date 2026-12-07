# 12. Verification of the integration merge (audit/claude into main)

Independent check of the claims made after merging `audit/claude` into `main`. I did not do the merge. The only file I wrote is this one.

## 1. What was checked

- HEAD `a1863eb` on `integrate/audit-into-main`. Its parents are `b1a965e` (main, "Apply team decisions on split, activity threshold, H2 and k") and `90ae6f3` (audit/claude). The merge base is `e6c1138`.
- Working tree before and after the run: only `M data/manifest.json` (pre-existing) and `?? audit/logs/integrate_2026-12-07.txt`. Running the tests did not change any tracked file.
- Commands, run from the repo root:
  1. `.venv/Scripts/python.exe -m ruff check src tests demo`
  2. `.venv/Scripts/python.exe -m pytest -q`
  3. `.venv/Scripts/python.exe -m pytest -m audit tests/audit -q -rxXfs`
- Read-only git: `git diff --stat e6c1138 b1a965e [-- tests/audit reports audit]`, `git diff --stat 90ae6f3 HEAD -- tests/audit audit reports`, `git diff e6c1138 b1a965e -- configs src`, `git show e6c1138:src/.../station_types.py`, `git grep`.
- Cached audit values were read from `audit/recomputed/r_cluster.json` and `r_data.json`. Nothing was recomputed.

## 2. Test counts

| Check | Claimed | Observed | Pre-merge baseline (08 §6, 11) |
|---|---|---|---|
| ruff | All checks passed! | `All checks passed!` (rc 0) | all passed |
| `pytest -q` | 86 passed, 115 skipped | `86 passed, 115 skipped in 36.78s` | 77 passed, 115 skipped |
| `pytest -m audit tests/audit` | 101 passed, 14 xfailed | `101 passed, 14 xfailed in 5.30s` | 101 passed, 14 xfailed |

There are no failures, no XPASS, and no errors.

The +9 in `pytest -q` comes from main's own unit tests. `git diff 90ae6f3 HEAD -- tests` adds 10 test items (`test_team_decisions_are_in_the_config`, 3 parametrised `test_bad_day_split_fractions_are_rejected`, 5 in `tests/test_station_types_run.py`, and `test_withdrawn_h2_is_not_reported_as_supported`) and removes 1 (`test_select_k_prefers_stability_then_silhouette`). 77 + 10 - 1 = 86. The 115 skipped are the audit tests, which are skipped in a plain run (`tests/audit/conftest.py:31-38`). 115 tests are collected there.

**The xfail set is unchanged.** The 14 XFAIL IDs observed:
cluster: `test_preregistered_ari_threshold_exceeds_null_max_across_k`, `test_persistence_above_identity_preserving_null`, `test_test_ari_robust_to_threshold`, `test_selected_k_best_by_silhouette`, `test_gap_statistic_supports_k4`, `test_clusters_not_reducible_to_departure_share`, `test_role_normalised_k4_structure_above_null`, `test_ward_agrees_with_kmeans`, `test_h2_clustering_adds_beyond_labelling_rule`, `test_campus_name_effect_beats_random_station_sets`; corridors: `test_independent_null_compared_at_same_number_of_pairs`, `test_corridor_table_reports_lift_or_expected`; data: `test_arrivals_stay_in_rent_split`; rain: `test_validate_estimate_not_driven_by_outage_hours`.

The pre-merge reports (08, 11) give counts only, not IDs, so I could not compare ID lists directly. Instead I showed that every input to these tests is identical before and after the merge:
- `git diff --stat e6c1138 b1a965e -- tests/audit reports audit` is empty.
- `git diff --stat 90ae6f3 HEAD -- tests/audit audit reports` is empty, so the test files and the `audit/recomputed/*.json` caches are byte-identical to audit/claude.
- `git grep -c "xfail("` gives the same per-file counts at `90ae6f3` and HEAD (11/2/2/1/1). That is 14 `@pytest.mark.xfail(strict=True)` markers, plus 2 docstring mentions and 1 runtime `pytest.xfail` in `test_audit_spark.py:65`, which did not trigger.

With the same files, the same caches, the same `main:reports/*`, and `strict=True`, the outcome set is the same.

## 3. Classification check

| # | Claim | Verdict | Evidence |
|---|---|---|---|
| B0 | Audit tests never import `youbike_patterns`. They read the cached JSON plus `git show main:reports/...`. b1a965e did not touch reports, so the suite cannot see b1a965e's behaviour change. Main's regenerated outputs are NOT_DETERMINABLE (STALE_REPORT risk). | AGREE, with an addition | `grep youbike_patterns tests/audit` finds only docstrings saying "Does NOT import" plus a log regex in `r_spark.py:388`. The `load()` functions return the cache when it exists (`r_cluster.py:902-904`, `r_corridors.py:365-367`, `r_data.py:528-535`). `git show main:` is used in `test_audit_data.py:24-33` (`reports/FINDINGS.md`, test_teammate_reported_counts) and `test_audit_corridors.py:144-156`. `git diff --stat e6c1138 b1a965e -- reports` is empty. Addition: some audit inputs are neither cache nor git. `test_cleansing_report_discloses_both_ends_and_unmatched_trips` reads `data/interim/cleansing_report.json` directly (`test_audit_data.py:181`). `CLAIMS`/`CLAIMS_TEST` in `test_audit_rain.py:13` and `test_audit_corridors.py:17` are hard-coded constants. `r_data.py:486` reads `configs/pipeline.toml` `[splits]`, but only during a recompute. b1a965e does not change any of these, so the conclusion holds. |
| B1 | test_selected_k_best_by_silhouette: EXPECTED_CHANGE. It still xfails correctly, but the reason text "start at 3" is stale. | AGREE | Cache: silhouette k=2 0.342, k=4 0.231, `selected_k_silhouette`=2. HEAD `configs/pipeline.toml:160-162`: `k = 4`, `alternative_k = [2]`, `k_candidates = [2..8]`. The reason at `test_audit_cluster.py:135-136` still says "start at 3". Main now reports `best_silhouette_k` itself (`station_types.py` run_station_types, `reporting.py` H1 bullet). The finding is now disclosed by main, so this xfail documents an accepted point, not an open defect. |
| B2 | test_pipeline_selection_rule_reproduces_k4 (passing) is stale. b1a965e deleted select_k and stability_tolerance. It passes only against the cache. | AGREE | `select_k` and `stability_tolerance` were removed (diff of `station_types.py` and `config.py`). `grep select_k\|stability_tolerance src tests` (excluding audit) returns nothing. The test asserts the cached `selected_k_pipeline_rule == 4`, computed at `r_cluster.py:578-584` over `k >= 3`, which mirrors the old config. Extra point: under main's new `k_candidates` (which include 2), the old rule would pick k=2, because cached validate ARI is 0.954 at k=2 against 0.898 at k=4. The test therefore checks a rule that no longer exists, on a candidate set that no longer exists. |
| B3 | H2 tests: EXPECTED_CHANGE. H2 is withdrawn, the findings are accepted, and the tests still xfail correctly. The first reason's line reference is stale. | AGREE, with a line correction | `commute.py:47` `VERDICT_WITHDRAWN`, `commute.py:153-154,170`. `pipeline.toml:188-189` `withdrawn = true`, `replacement = "audit/05_h2_preregistration.md"`. The withdrawn reason in main ("circular: the station types are named from their AM and PM arrival shares") is the audit's finding. Line check: at `e6c1138`, lines 229-233 are the AM≥PM / PM≥AM rule inside `label_types`. At HEAD, `label_types` starts at line 288 and the same rule is at lines **313-317**, which is the precise replacement for the stale reference. |
| B4 | test_test_ari_robust_to_threshold: EXPECTED_CHANGE (disclosure only). The xfail stays correct. | AGREE | `pipeline.toml:167-168`: main threshold 100, `min_trip_ends_sweep = [0, 50, 100, 200, 500]`. `min_activity_sweep()` reports every value, and the note says "none is picked as best". Cached 5-seed test ARI means: N=50 0.889, 100 0.945, 200 0.754, 500 0.908, so the N=200 dip still fails the `>= 0.85` assert. Two differences, neither changes the verdict: main runs one seed, while the audit used 5 seeds. Main's N=0 is clamped to at least 1 trip end per split (`split_profiles`, `max(1.0, ...)`), while the audit test excludes N=0 (cached N=0 test ARI 0.696). |
| B5 | SPLIT-1 is unaffected. The line numbers 105-107 are stale. The 8/1/1 day split does not materially worsen the finding, because profiles keep service hours 06-23 only. | AGREE. The reasoning holds and is stronger than claimed. | At HEAD, the merge is at `station_types.py:113` and the service-hour filter at `:114` (`service_hours = [6, 24]`, `pipeline.toml:142`). Old 105-107 became 111-113. Return hour = floor(rent hour + 30 min + duration) (`pipeline.toml:96-98`), and trips over 6 h are dropped (`max_duration_hours = 6`, `pipeline.toml:94`). The latest possible return hour for a rental in hour 23 is therefore 23:00 + 0:30 + 6:00 = 05:30, which is hour 05 the next day. **No cross-midnight arrival can reach hours 06-23**, so SPLIT-1 has zero effect on H1 profiles under both the month blocks and the day split. The 58 counted by `r_data.py:519-524` are raw arrivals, counted before the service-hour filter. The day split creates up to ~365 boundaries instead of 2, but the same bound applies. The day split is used only in `day_split_check`, and no audit test covers it. |
| B6 | Unaffected by b1a965e, still open: H1-ARI-BAR, persistence vs identity null, gap, departure share, role-normalised k4, Ward, H4-1, H4-3, H3-1. | AGREE | `pipeline.toml:171-172`: `min_test_ari = 0.5`, `min_test_persistence = 0.7`, both unchanged. `git diff --stat e6c1138 b1a965e` does not touch `corridors.py`, `mapreduce.py` or `rain.py`. All 9 tests xfail with unchanged reasons. Main now discloses "gap settles on no k" in the config comment (`pipeline.toml:157-159`), but the gap finding stays true. |
| B7 | No test is REAL_BUG. | AGREE | 0 failed and 0 xpassed. Every xfail maps to a known finding with `strict=True`. None of b1a965e's changes contradicts an audit assertion that the suite can see. |

## 4. Anything missed

1. **H1-ARI-BAR interacts with main's new sweep table.** `reporting.py` adds a "Meets criteria yes/no" column for each threshold, using the 0.5 / 0.7 bars. Every row is likely to read "yes", including N=200 at ARI ~0.75, so a reader could take the table as evidence of robustness. The audit finding says the 0.5 bar sits inside the null range. This is a reporting concern, not a test failure.
2. **Stale reason texts to fix later in the audit branch.** This verification does not edit them.
   - `test_audit_cluster.py:136`: "start at 3".
   - `test_audit_cluster.py:204`: `station_types.py:229-233`, now 313-317.
   - `test_audit_data.py:134`: `station_types.py:105-107`, now 111-113.
   - The comment at `r_data.py:514` cites `station_types.py:107`, now 113.
3. **The SPLIT-1 severity could go down.** Section 3 B5 shows the 58 leaked arrivals never enter H1 profiles. The finding is still technically true at the station_hour level, but it has no effect on H1 under either split.
4. **The STALE_REPORT risk is real and untested.** Main's new outputs (`h1_min_activity_sweep.csv`, `h1_day_split_check.csv`, the H1 `alternatives`, the H2 `withdrawn` verdict) are not in `reports/` on main. No audit test reads them. Once reports are regenerated, `test_teammate_reported_counts` still needs the "rentals read" and "kept" strings. `reporting.py:364` still writes them, so that test should survive regeneration.
5. **`test_pipeline_selection_rule_reproduces_k4` will keep passing indefinitely** even though the rule is gone. It should be marked obsolete or reworded to "k=4 is a fixed choice", or it will keep suggesting that a selection rule is still verified.

## 5. Overall verdict

**CONFIRMED WITH CORRECTIONS.** All counts and B0-B7 classifications hold. The corrections are minor: the B3 line reference should be 313-317 (the rule) rather than "about 288-322"; B0 omits that one test reads `data/interim/cleansing_report.json` directly; and B5's reasoning holds more strongly than claimed, because the 6-hour cap means no cross-midnight arrival can reach the service hours at all.
