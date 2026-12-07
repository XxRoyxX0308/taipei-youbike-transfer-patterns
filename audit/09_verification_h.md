# 09 - Verification H (fix commits after report G)

Key paths are in `audit/recomputed/r_cluster.json`.

## 1. 764dbad (H1 numbers): OK, with minor pointer errors

| Number | Key path | Value |
|---|---|---|
| 0.449 | `stability_nulls.a1_hour_shuffle_same_perm.ari.max` | 0.44882 |
| 0.305 / 0.420 | `stability_nulls.c_multinomial_citywide_mean.ari.mean` / `.max` | 0.30451 / 0.42041 |
| 0.049 / 0.137 | `a1_….learn_silhouette.p95` / `c_….learn_silhouette.p95` | 0.04896 / 0.13726 |
| 0.877 / 0.894 / 0.902 | `a1_….persistence.mean` / `.p95` / `.max` | 0.87671 / 0.89391 / 0.90194 |
| 0.203 / 0.196 / 0.219 | `confounds.role_normalised_k_table[1]` (k=3) `.silhouette` / `.null_multinomial_silhouette_p95` / `_max` | 0.20260 / 0.19628 / 0.21911 |
| 0.1065 / 0.1058 | `[3]` (k=5) `.silhouette` / `…_p95` | 0.10649 / 0.10584 |
| 0.130 / 0.178 | `[2]` (k=4) `.silhouette_5seeds.mean` / `…_p95` | 0.13031 / 0.17777 |

- **Statistics: OK.** The ARI nulls are learn→test (`r_cluster.py:635-665`), the same split as test ARI 0.944 (`stability_real.k4_test.ari` 0.94354). The silhouette and persistence fields are the right ones, and the k indices are correct. The persistence null max is exactly equal to the real value (0.9019442). For k=5, all 5 seeds are above p95 (min 0.10587), so "at the p95" slightly undersells the result.
- **"0.18 and 0.09": OK.** In `h1_type_summary.csv`, departure_share is 0.18470 for type 0 and 0.09046 for type 2.
- **Unchanged values: OK.** "Means 0.23–0.39, maxima 0.42–0.66" matches `k_table_multinomial_null[*].null_validate_ari_mean` (0.2301–0.3915) and `_max` (0.4152–0.6632). This is the validate family, the only one computed across k. The 0.005 matches `b_random_labels.ari.max` 0.00476.
- **Stale values: OK.** In `audit/` and `tests/audit/`, 0.43 and 0.51 appear only as the H3 RR and in the "earlier values" note. 0.901 appears only as a gap value (`06:46`). `test_audit_cluster.py:94` "~0.33/~0.51" is correct for the validate null at k=4 (0.3316/0.5085). No "no k from 2 to 8" remains.
- **Minor WRONG:** `02_findings.md:47` cites `→ nulls` instead of `stability_nulls`. The H1-5 row cites `→ confound` instead of `confounds`.

## 2. 29e8ed8 (07_ownership)

- **Matching order: OK.** `station_names.py:107` alias, `:110` exact, `:115` wildcard, `:123-125` fuzzy with a digit guard.
- **Task order: OK.** Set at `runner.py:21`.
- **Dependencies: WRONG.** The claim "every task reads the `counts` outputs" is false for `rules`. It reads `layout.trips` (`rules.py:40-45`, which is `processed/trips` per `layout.py:82-84`) and `station_types` (`rules.py:38`), never counts. The other modules do read counts: `station_types.py:269`, `commute.py:101` (plus station_types at `:103`), `rain.py:114`, `corridors.py:262`.
- **FP-growth items: OK.** `rules.py:62-69` builds period, day, weather (rain/dry/damp), origin type, dest type and duration.

## 3. a8cc87d and 2d3f1a4 (05)

- **Scope: OK.** The diff changes only 05: null step 2 (within-decile), the verdict table, the falsification paragraph and the log.
- **No zoning-derived numbers: OK.** The only numbers are parameters (150 m, 0.40, 2,000, 2.0 pp, 5%, 300 m) and earlier non-zoning results.
- **No zoning files or script: OK.** A `find` for .shp/.dbf/.shx/.prj/.zip/.gpkg and names containing zoning, 分區 or 156197 returns nothing. `manifest.json` has 0 hits. `audit/h2/` does not exist. No .py file uses geopandas, shapely or pyogrio, or mentions `station_zoning`.
- **Verdict order: OK.** The rule is first-match. Row 1 needs an interval below 0, while a pass needs at least +2 pp, so every combination maps to exactly one verdict.
- **Log hashes: OK.** `git log --follow` gives 2d3f1a4, a8cc87d and ec0032e, and the log cites ec0032e and a8cc87d.
- **05_final_verification: OK.** No reference remains in the working tree or in `git grep HEAD`.

## 4. 78267e2 (demo guard)

- **OK.** The guard (`mapreduce_demo.py:72-74`) runs before the full join (`:85`). It aborts on any NULL rent_hour or return_hour, the case where the join and reduceByKey diverge. The RDD job (`:151`) runs first.
- **Run: OK.** Measure-Command wall time was **41.5 s**, exit 0 (script total 39.9 s; RDD 19.2 s, DataFrame 5.6 s). The output was `RESULT: 0 mismatched keys` on 593,490 trips.
