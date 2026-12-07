# C13c - H4 without typhoon and work-suspension days (owner: 謝尚諳, est. 1 h, Jan 8)

## Goal
H3 already reports results without typhoon days. Do the same check for H4, so robustness is handled consistently across hypotheses.

## Files
- `src/youbike_patterns/analysis/corridors.py`: re-run the concentration on test, excluding the 5 typhoon days in test (`r_rain.json` → `hours_flags.typhoon_days_by_split.test` = 5) and the work-suspension day. That day is 2023-08-03, which falls in validate, so it does not affect test.
- `src/youbike_patterns/reporting.py`: one line in `_section_h4`.

## Acceptance test
- **Report both figures.** Give the test top-10% share without those days next to the headline. Compare it with `audit/recomputed/r_corridors.json` → `variants.names_dedup_pipelineDurationFilters.test.top_shares.0.1` = 0.7834.
- **Expectation, not a target.** A change of under 1 pp is expected. If it is larger, investigate before reporting.
- **Same comparison as C6.** Use the C6 equal-cell-count comparison for the gravity null.

## Pitfalls
- **OD counts.** The `counts/od_pairs` table is keyed by split, not by date. Excluding days needs `daily_destinations` or the processed trips. Do not drop whole months.
- **Order and shared files.** Do this after C6 is merged: C6 edits the same `_section_h4` and `corridors.py`. `reporting.py` is also edited by C2, C3, C4, C10, C11 and C13b. Keep the diff inside `_section_h4` and rebase on `main` before the PR.
