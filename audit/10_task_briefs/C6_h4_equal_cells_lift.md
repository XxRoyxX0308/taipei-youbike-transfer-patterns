# C6 - H4: compare at equal cell count, and add a pair-lift table (owner: 謝尚諳, est. 3 h, ★ Dec 14)

## Goal
H4 currently compares the observed top-10% share with the null's top 10% **of the null's own non-empty cells**. The null has more non-empty cells, so this is not a like-for-like comparison (finding H4-2). Fix it by comparing the null's top **K** cells, where K is the number of observed pairs in the top 10%.

Also add a pair-lift table that names corridors (H4-3).

## Files
- `src/youbike_patterns/analysis/corridors.py`: one function, e.g. `top_k_share(null_counts, k)`, called from `run_corridors` for both nulls. Do not change `fit_gravity`.
- `src/youbike_patterns/reporting.py`: only `_section_h4`.
- `configs/pipeline.toml`: only `[analysis.corridors]`, adding e.g. `lift_min_expected = 5` and `lift_min_observed = 30`.
- `tests/test_hypotheses.py`: one synthetic test of `top_k_share`.
- `README.md`: only the H4 row of the Results table.
- `docs/methodology.md`: only the H4 section.

## Acceptance test, with values to match (`audit/recomputed/r_corridors.json`)

| Output | Key | Value | Tolerance |
|---|---|---|---|
| Observed top-10% share, test | `variants.names_dedup_pipelineDurationFilters.test.top_shares.0.1` | 0.7834 (pipeline reports 0.784) | ± 0.002 |
| K on test (independent null) | `null_independent.test.K_equal_10pct_of_observed_pairs` | 13,505 | the audit dedups; the pipeline's K may differ by < 1% |
| Independent null, top-K share | `null_independent.test.null_topK_share_mean` | 0.2500 | ± 0.01 |
| Gravity null, top-K share (K = 12,940, both ends with coordinates) | `null_gravity.null_topK_share_mean` | 0.7247 (max 0.7254) | ± 0.01; the pipeline's own gravity fit differs slightly |
| Observed share in the gravity scope | `null_gravity.observed_top10pct` | 0.7844 | ± 0.002 |
| Pairs passing the lift filter (expected ≥ 5, observed ≥ 30), test | `lift.test.pairs_passing_filter` | 2,812 | ± 2% |
| Top lift | `lift.test.top20_filtered_expected_ge5_observed_ge30[0]` | 吳興公車總站 → 泰和公園, 1,447 trips, lift 283.8, 0.52 km | same pair at rank 1 |
| Median distance of the top 20 lifts | `lift.test.top20_filtered_median_km` | 0.52 km | ± 0.05 |

**Headline sentence for the slide:** "Among pairs with coordinates, the busiest 10% carry 78.4% of trips (`null_gravity.observed_top10pct` = 0.7844). With the same number of cells, a size-and-distance (gravity) null gives about 72.5%: an excess of about 6 points." Over all test pairs after removing exact duplicates, the observed share is 78.3% (0.7834); quote the figure from the same scope as the null.

## Pitfalls
- **Same K for both.** Use the same K (from the observed data) for the null and the observed share. Mixing in each null's own 10% re-creates the bug.
- **Coordinates.** The gravity null needs coordinates. Pairs without them are dropped (about 3% of trips, `null_gravity.trips_dropped_no_coords_share` = 0.0299). Report the observed share in the same scope.
- **Lift and distance.** Lift against the independent null mostly reflects short distance (`lift.test.distance_note`). Present top lifts as "short hops", not as special corridors.
- **Rare pairs.** Without the expected ≥ 5 / observed ≥ 30 filter, the top lifts are pairs with 1–6 trips (`lift.test.top20_unfiltered_max_observed` = 6). Always apply the filter.
- **Shared files.** `reporting.py` is also edited by C2, C3, C4, C10, C11 and C13c (C13c edits `_section_h4` and `corridors.py` after you); `pipeline.toml` by C2, C3, C4, C12 and C13a; `README.md` by C1, C2, C3, C4 and C14; `docs/methodology.md` by C2 and C8. Keep your diff inside `_section_h4`, `[analysis.corridors]`, the H4 README row and the H4 methodology section, and rebase on `main` before the PR.
