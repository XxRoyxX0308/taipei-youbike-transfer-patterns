# H3 with the nearest rain gauge: EXPLORATORY

**EXPLORATORY.** The citywide H3 stays the main result: test change -62.6% (95% CI -70.0% to -52.8%), from `reports/metrics/h3_rain.json`. Nothing here changes its verdict. There is no pass or fail. Only the pooled estimate supports a conclusion; per-area numbers are descriptive.

Run started 2026-12-15T14:02:20Z at commit `8e7d574494f8c2fdfdf0a7b5998cebf220c78581`. Rules: `analysis_plan_nearest_gauge.md` as committed in `8e7d574`, and the decisions in `run_log.txt`.

Deviation D1: A14 (zoning files in data/manifest.json, spatial library pinned) not done before the run. The labels were computed earlier and their hashes are committed in 8e7d574, so A14 does not change any input. To be completed when the analysis is integrated into the pipeline. (A14 belongs to H2 and does not touch any H3 input.)

## Pooled change in rentals, rainy against matched dry hours (EXPLORATORY)

| Split | A. Current H3, as published | B. 466920 for every area (EXPLORATORY) | C. Nearest gauge (EXPLORATORY) | C minus B, points |
|---|---|---|---|---|
| learn | -64.1% (-68.5% to -59.0%), 167 h | -65.0% (-69.4% to -59.8%), 2171 h | -65.5% (-69.6% to -61.0%), 2376 h | -0.5 |
| validate | -70.1% (-86.8% to -49.4%), 126 h | -66.4% (-80.6% to -50.6%), 1638 h | -68.8% (-82.3% to -54.7%), 1640 h | -2.4 |
| test | -62.6% (-70.0% to -52.8%), 96 h | -63.2% (-70.3% to -53.7%), 1248 h | -64.0% (-70.6% to -55.2%), 1480 h | -0.8 |
| validate without 2023-08-03 | not recomputed | -56.7% (-63.4% to -48.3%), 1534 h | -59.4% (-64.5% to -53.0%), 1514 h | -2.7 |

B and C use the same 1,222 typed stations, the same Jan-Jun weights and the same new dry rule, so C minus B is the effect of changing the gauge. A minus B mixes other changes and is not interpreted. C minus B is a point difference only.

## Dry-against-dry placebo (EXPLORATORY)

| Split | A (published) | B | C |
|---|---|---|---|
| learn | -1.4% | -2.0% | -2.0% |
| validate | -1.4% | -1.8% | -1.8% |
| test | -0.7% | -1.5% | -1.3% |

## Per area, test split, version C (EXPLORATORY, descriptive only, no verdict or ranking)

| Gauge (area) | Stations | Jan-Jun weight | Matched rainy hours | Rainy days | Change |
|---|---|---|---|---|---|
| 466920 | 189 | 0.167 | 96 | 21 | -64.8% |
| C0A770 | 87 | 0.091 | 69 | 18 | -65.2% |
| C0A980 | 4 | 0.001 | 80 | 19 | -22.4% |
| C0A9C0 | 29 | 0.005 | 80 | 17 | -65.8% |
| C0A9F0 | 137 | 0.061 | 107 | 27 | -62.8% |
| C0AC70 | 216 | 0.206 | 137 | 34 | -63.9% |
| C0AC80 | 64 | 0.020 | 183 | 38 | -65.5% |
| C0AH10 | 105 | 0.102 | 112 | 26 | -54.3% |
| C0AH70 | 179 | 0.183 | 114 | 26 | -63.3% |
| C0AI30 | 71 | 0.074 | 69 | 18 | -68.0% |
| C0AI40 | 52 | 0.050 | 69 | 16 | -71.3% |
| C1AC50 | 23 | 0.011 | 84 | 17 | -64.5% |
| C1AI50 | 66 | 0.030 | 280 | 40 | -67.4% |

## Check before running: rainy hours lost to the 3-match rule (plan section 7, version C, rain data only)

| Gauge (area) | learn: rainy / kept / lost | validate: rainy / kept / lost | test: rainy / kept / lost |
|---|---|---|---|
| 466920 | 167 / 167 / 0 | 126 / 126 / 0 | 96 / 96 / 0 |
| C0A770 | 147 / 147 / 0 | 117 / 117 / 0 | 70 / 69 / 1 |
| C0A980 | 161 / 161 / 0 | 104 / 104 / 0 | 80 / 80 / 0 |
| C0A9C0 | 149 / 149 / 0 | 118 / 118 / 0 | 80 / 80 / 0 |
| C0A9F0 | 171 / 163 / 8 | 129 / 129 / 0 | 107 / 107 / 0 |
| C0AC70 | 208 / 207 / 1 | 145 / 145 / 0 | 141 / 137 / 4 |
| C0AC80 | 249 / 248 / 1 | 143 / 143 / 0 | 185 / 183 / 2 |
| C0AH10 | 173 / 170 / 3 | 137 / 137 / 0 | 113 / 112 / 1 |
| C0AH70 | 187 / 187 / 0 | 137 / 137 / 0 | 115 / 114 / 1 |
| C0AI30 | 142 / 142 / 0 | 102 / 102 / 0 | 69 / 69 / 0 |
| C0AI40 | 144 / 144 / 0 | 117 / 117 / 0 | 69 / 69 / 0 |
| C1AC50 | 160 / 160 / 0 | 101 / 101 / 0 | 84 / 84 / 0 |
| C1AI50 | 338 / 331 / 7 | 164 / 164 / 0 | 296 / 280 / 16 |

Lost in total (version C): learn 20, validate 0, test 25. The rule was not loosened.

## Notes

- Change is exp(weighted mean of area mean log ratios) - 1. Weights are each area's share of Jan-Jun departures, rescaled over the areas that have matched rainy hours.
- The 95% interval resamples whole calendar dates for the whole city, 2,000 times, seed 42.
- "Validate without 2023-08-03" removes that date's hours from both rainy and dry hours before matching.
- Limits (plan section 8): 466920 can miss drizzle elsewhere; 117 stations are more than 3 km from their gauge; rain is measured at the gauge, not the dock; any result is an association.
- Full numbers are in `h3_nearest_gauge.json`.
