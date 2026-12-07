# 13. Verification of the regenerated reports (1bc9602) and the test rewording (551e241)

Independent check, 2026-12-07, branch `integrate/audit-into-main` at d08e980. Read-only except for this file. `ybp` was not run, and no cache, report or test file was changed.

## 1. What was checked

- Step 2: every number in the comparison table. I recomputed each one from `reports/metrics/*.json` and `reports/tables/*.csv` at HEAD and from `audit/recomputed/*.json`. Tolerances come from `tests/audit/test_audit_*.py`.
- The "Meets criteria" column in `reports/FINDINGS.md`, the H4 round-off claim, the figures claim, and how the audit tests see `main`.
- Step 3: `git show 551e241`, line references at HEAD and at `b1a965e^`, the old `select_k`, and the three check commands.

## 2. Step 2 comparison (recomputed)

| Metric | Regenerated | Audit | Diff (mine) | Tolerance in audit tests | Within | vs yours |
|---|---|---|---|---|---|---|
| H1 k=4 test ARI | 0.929314 | 0.943536 (`stability_real.k4_test.ari`) | -0.0142 | ±0.05 (`test_k4_silhouette_and_stability_reproduce`) | yes | AGREE |
| H1 k=4 test persistence | 0.900429 | 0.901944 | -0.0015 | ±0.03 | yes | AGREE |
| H1 k=4 validate ARI | 0.897100 | 0.898051 (`k_table` k=4) | -0.0010 | ±0.03 | yes | AGREE |
| H1 k=4 learn silhouette | 0.232719 | 0.231255 | +0.0015 | ±0.01 | yes | AGREE |
| H1 stations typed (learn, N=100) | 1222 | 1244 | -22 (1.8% of 1222) | <3% (`test_station_count_close_to_teammate`) | yes | AGREE |
| H1 best silhouette k | 2 | 2 (`selected_k_silhouette`) | 0 | exact | yes | AGREE |
| H1 k=2 validate ARI | 0.986555 (`h1_model_selection.csv`) | 0.954036 | +0.0325 | none; ±0.03 is borrowed from the k=4 row | no (just outside) | AGREE, with a note: no audit test checks this value |
| H1 N=200 test ARI | 0.815503 (`h1_min_activity_sweep.csv`) | 0.753580 (5-seed mean, sd 0.0015); single seed 0.753482 | +0.0619 | none; ±0.05 is borrowed from the k=4 row | no | AGREE, with the same note |
| H2 verdict | `withdrawn` | n/a | | | yes | AGREE |
| H2 test work effect | 0.321504 | 0.320137 (`h2.cluster_test`) | +0.0014 | ±0.01 (`test_h2_effects_reproduce`) | yes | AGREE |
| H2 test home effect | 0.300778 | 0.300617 | +0.0002 | ±0.01 | yes | AGREE |
| H3 test matched change | -0.6256752929 | -0.6256752929 (`teammate_replication.test`) | 0 (ci_low also 0) | 1e-6 (`test_audit_rain.py:99`) | yes | AGREE |
| H3 test without typhoon days | -0.636023 | -0.636023 | 0 | no test | yes | AGREE |
| H4 test top-10% share | 0.783889 | 0.783391 | +0.0005 | ±0.005 | yes | AGREE |
| H4 gravity null top-10% | 0.744016 | 0.745029 | -0.0010 | ±0.01 | yes | AGREE |
| H4 independent null top-10% | 0.471455 | 0.471271 (`null_independent_pipeline_like_test`) | +0.0002 | ±0.005 | yes | AGREE on the result. Correction: `test_independent_null_value_reproduces` reads `null_independent.test` = 0.470767, so the diff the test sees is +0.0007. That is still within tolerance. |

Other claims:
- N=200 station sets: pipeline learn 1086 against audit `n_learn` 1103. CONFIRMED. The station sets differ at every N (N=100: 1222 vs 1244; N=50: 1282 vs 1306), but the large ARI gap shows up only at N=200. A different station set alone therefore does not prove the cause. NOT_DETERMINABLE is the right label.
- Direction of the finding: main's own minimum test ARI over N≥50 is 0.8155, which is below 0.85. The xfail `test_test_ari_robust_to_threshold` would still fail on main's numbers. CONFIRMED.
- H4 round-off: in `h4_corridors.json` only the three `gravity_fit.misallocated_share` values changed, by about 1e-17. In `h4_distance_bands.csv` all 154 rows and the header match, and the largest absolute cell difference is 1.1e-16. CONFIRMED.
- Figures: 1bc9602 touches nothing under `reports/figures` or `reports/maps`. CONFIRMED that figures were not regenerated.
- Audit tests against `main`: `main` = `origin/main` = b1a965e, and `git show main:reports/tables/h1_min_activity_sweep.csv` fails ("not in 'main'"). CONFIRMED that the suite does not test the regenerated reports. Precision: only two tests run `git show main:` at runtime (`test_audit_data.py:50` for FINDINGS.md, `test_audit_corridors.py:150` for h4_top_corridors.csv). The other claim values are hard-coded constants (`CLAIMS` in rain, `CLAIMS_TEST` in corridors, and 1222/0.9293/0.3215 and so on in cluster). Merging into main would not change those constants. They happen to equal the regenerated values for H1 k=4, H2, H3 and H4, so they are not stale.

## 3. Meets-criteria column

`h1_min_activity_sweep.csv` has `meets_criteria=True` at N = 0, 50, 100, 200 and 500. FINDINGS.md lines 53-57 show "yes" in all five rows. The criteria are `min_test_ari` 0.5 and `min_test_persistence` 0.7. Every row clears both: the lowest values are test ARI 0.702 at N=0 and persistence 0.832 at N=0. The column is computed correctly.

On "contradicts H1-ARI-BAR": the report does not refute the finding. It illustrates it. The column uses the 0.5 bar as a pass mark, and the audit shows that bar sits inside the multinomial-null range (null max up to 0.66). So "yes" everywhere, N=0 included, is what an uninformative bar produces. The report is in tension with the finding because it presents the bar as meaningful without a caveat. The finding itself still stands.

## 4. Step 3 checks (551e241)

- **(a) No assertion changes. CONFIRMED.** The diff touches 3 files (+12/-6). The changed lines are one test name, one new docstring, two xfail `reason` strings and one comment (`r_data.py:514`). No `assert` line and no numeric assertion value changed.
- **(b) Line references. CONFIRMED.** HEAD `station_types.py:313-317` is the AM≥PM → office/campus and PM≥AM → residential rule in `label_types`. At `b1a965e^` the same lines were 229-233. `:111-113` is `in_split` (split filter), `days`, and the merge in `build_profiles`. `:113` is `station_hour.merge(in_split, on="hour_start", how="inner")`. Old 105-107 had identical content.
- **(c) Reworded test. CONFIRMED.** The old `select_k` (`b1a965e^`, `station_types.py:173-177`) picks the highest validate ARI and sends ties within `stability_tolerance` = 0.02 to the higher silhouette. The old `k_candidates` were [3..8] (`pipeline.toml:148`). b1a965e removed both, and HEAD has `k_candidates = [2..8]`. The audit mirror (`r_cluster.py:578-584`, `k >= 3`) gives 4: k=4 has 0.898 and k=5 has 0.894, within 0.02, and k=4 has the higher silhouette. On 2..8, k=2 has validate ARI 0.954 against 0.898 for the runner-up, a gap of 0.056 > 0.02, so the old rule picks k=2. The docstring is accurate. Main's own table gives the same answer (k=2 0.987).
- **(d) Four listed places fixed, nothing else touched. CONFIRMED, with one miss.** The four items in `12_verification_integrate.md:55-58` are fixed. Only those 3 files changed. One stale reference was missed by both the earlier verifier and this commit: `test_audit_data.py:125` (comment) still says `station_types.py:107 inner-joins it away`. It should say 113. It is a comment only.
- **(e) Checks. CONFIRMED.** `ruff check src tests demo`: All checks passed. `pytest -q`: 86 passed, 115 skipped. `pytest -m audit tests/audit -q`: 101 passed, 14 xfailed. `git status` afterwards shows only the pre-existing `M data/manifest.json` (plus this file).

## 5. Anything missed

1. The k=2 validate ARI and N=200 rows use tolerances that no audit test defines. The table should say they are borrowed from the k=4 checks.
2. The test for the independent-null row reads `null_independent.test` (0.4708), not `null_independent_pipeline_like_test` (0.4713). Both are within ±0.005.
3. One stale line reference remains at `test_audit_data.py:125`.
4. The STALE_REPORT gap is mainly about hard-coded constants, not `git show main:`. When main is updated, the new H1 outputs (sweep, day split, k=2 alternative, H2 `withdrawn`) still have no audit test.

## 6. Overall verdict

**CONFIRMED WITH CORRECTIONS.** Every number recomputes to the claimed value, and all three test commands give the claimed counts. The corrections are small: two tolerances are borrowed rather than taken from the tests, the independent-null row names a different audit key than the one the test uses, "contradicts" overstates the conflict with H1-ARI-BAR, and one stale comment (`test_audit_data.py:125`) remains.
