# C13b - Does rain affect station types differently? Exploratory (owner: 鄞永力, with 魏提安; est. 4 h, Jan 8)

## Goal
An **exploratory** extension of H3: does the drop in rentals during rain differ between station types? It is labelled exploratory in the report and has no pass/fail verdict.

## Files
- `src/youbike_patterns/analysis/rain.py`: one new function, run after C2's negative binomial model.
- `src/youbike_patterns/reporting.py`: only `_section_h3`, under an "Exploratory" sub-heading.

## Method
1. **Model.** Fit the C2 negative binomial model on **station-type × hour** counts, with a `rain × type` interaction. Departures by type and hour can be derived from `counts/station_hour` joined to `station_types.parquet`.
2. **Report.** Give a rate ratio per type with a 95% interval.
3. **Correct for multiple comparisons.** Apply a Benjamini–Hochberg FDR correction across the types (q = 0.05).

## Acceptance test
- **Consistent with the overall model.** The rate ratios per type bracket the overall rate ratio from C2 (test, ≥ 0.5 mm). Compare with `audit/recomputed/r_rain.json` → `nb_glm.test.rain_only.rain05.rate_ratio` = 0.4415. If every type sits far from the overall rate ratio on the same side, check the weights.
- **Correction shown.** FDR-adjusted p-values are reported next to the raw ones.

## Pitfalls
- **Type names.** Use the descriptive type names (`audit/06` §4), not office or residential.
- **No new verdict.** H3's verdict stays C2's. Do not add a new hypothesis after seeing these results.
- **Overdispersion.** Counts per type are larger and more overdispersed. Use NB2, not Poisson.
- **Shared files.** `rain.py` is C2's file too, so do this after C2 is merged. `reporting.py` is also edited by C3, C4, C6, C10 and C11. Rebase on `main` before the PR.
