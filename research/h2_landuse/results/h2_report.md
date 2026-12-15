# H2 v2 results

Run started 2026-12-15T14:02:15Z at commit `8e7d574494f8c2fdfdf0a7b5998cebf220c78581`. Rules: `preregistration_v2_DRAFT.md` as committed in `8e7d574`, and the decisions in `run_log.txt`.

## Verdict (test split, Oct-Dec 2023)

**H2 supported (an association, at zoning level): the work/school half (delta_W), the residential half (delta_R).** (Row 2 of the verdict table.)

Deviation D1: A14 (zoning files in data/manifest.json, spatial library pinned) not done before the run. The labels were computed earlier and their hashes are committed in 8e7d574, so A14 does not change any input. To be completed when the analysis is integrated into the pipeline.

Population: 1305 stations with a trip end in the test split. Trips: 255861 AM and 311175 PM on 63 workdays.

| Condition | Delta_W (work/school, AM minus PM) | Delta_R (residential, PM minus AM) |
|---|---|---|
| Effect | +14.03 points | +16.12 points |
| 1. Holm-adjusted p (volume-matched null) <= 0.05 | 0.0010 (yes) | 0.0010 (yes) |
| 2. 95% bootstrap interval entirely above 0 | +13.69 to +14.36 points (yes) | +15.84 to +16.39 points (yes) |
| 3. Effect at least 2.0 points | yes | yes |
| 4. Above the 95th percentile of the shuffled-label null | 95th pct +3.05 points (yes) | 95th pct +2.69 points (yes) |
| Unadjusted one-sided p | 0.0005 | 0.0005 |
| Volume-matched null, 2.5th to 97.5th pct | -3.17 points to +4.02 points | -2.66 points to +3.35 points |
| Stations in the set | 371 | 345 |
| Passes all four | **yes** | **yes** |

## Sensitivity analyses (test). They cannot change the verdict

Each is judged on the same four conditions. S3 has no null (D4). "Without industrial land" is NOT PRE-SPECIFIED.

| Analysis | Delta_W | W passes | Delta_R | R passes | Would-be verdict |
|---|---|---|---|---|---|
| Radius 200 m (A2) | +15.02 points | yes | +16.98 points | yes | H2 supported (an association, at zoning level): the work/school half (delta_W), the residential half (delta_R) |
| Radius 300 m (A2) | +13.65 points | yes | +14.34 points | yes | H2 supported (an association, at zoning level): the work/school half (delta_W), the residential half (delta_R) |
| Radius 500 m (A2) | +10.75 points | yes | +7.01 points | yes | H2 supported (an association, at zoning level): the work/school half (delta_W), the residential half (delta_R) |
| Government land as work/school (A8) | +16.30 points | yes | +16.12 points | yes | H2 supported (an association, at zoning level): the work/school half (delta_W), the residential half (delta_R) |
| Without the NTU main campus (A9) | +9.95 points | yes | +15.07 points | yes | H2 supported (an association, at zoning level): the work/school half (delta_W), the residential half (delta_R) |
| MRT proximity (v1 S1) | +14.03 points | yes | +16.12 points | yes | H2 supported (an association, at zoning level): the work/school half (delta_W), the residential half (delta_R) |
| Continuous shares (v1 S3) | +10.87 points (CI +10.63 to +11.12 points) | no null | +9.94 points (CI +9.78 to +10.09 points) | no null | not applicable |
| Without industrial land (NOT PRE-SPECIFIED) | +11.00 points | yes | +16.12 points | yes | H2 supported (an association, at zoning level): the work/school half (delta_W), the residential half (delta_R) |

## Validate split (Jul-Sep 2023): validate, not used for the verdict

Would-be verdict on validate: H2 supported (an association, at zoning level): the work/school half (delta_W), the residential half (delta_R). Population 1296 stations, 65 workdays.

| Condition | Delta_W (work/school, AM minus PM) | Delta_R (residential, PM minus AM) |
|---|---|---|
| Effect | +14.73 points | +16.48 points |
| 1. Holm-adjusted p (volume-matched null) <= 0.05 | 0.0010 (yes) | 0.0010 (yes) |
| 2. 95% bootstrap interval entirely above 0 | +14.36 to +15.09 points (yes) | +16.17 to +16.78 points (yes) |
| 3. Effect at least 2.0 points | yes | yes |
| 4. Above the 95th percentile of the shuffled-label null | 95th pct +2.82 points (yes) | 95th pct +2.86 points (yes) |
| Unadjusted one-sided p | 0.0005 | 0.0005 |
| Volume-matched null, 2.5th to 97.5th pct | -3.07 points to +4.14 points | -2.67 points to +3.51 points |
| Stations in the set | 367 | 343 |
| Passes all four | **yes** | **yes** |

Sensitivity analyses on validate:

| Analysis | Delta_W | W passes | Delta_R | R passes | Would-be verdict |
|---|---|---|---|---|---|
| Radius 200 m (A2) | +15.40 points | yes | +17.25 points | yes | H2 supported (an association, at zoning level): the work/school half (delta_W), the residential half (delta_R) |
| Radius 300 m (A2) | +13.95 points | yes | +14.38 points | yes | H2 supported (an association, at zoning level): the work/school half (delta_W), the residential half (delta_R) |
| Radius 500 m (A2) | +11.21 points | yes | +6.54 points | yes | H2 supported (an association, at zoning level): the work/school half (delta_W), the residential half (delta_R) |
| Government land as work/school (A8) | +17.28 points | yes | +16.47 points | yes | H2 supported (an association, at zoning level): the work/school half (delta_W), the residential half (delta_R) |
| Without the NTU main campus (A9) | +10.26 points | yes | +15.32 points | yes | H2 supported (an association, at zoning level): the work/school half (delta_W), the residential half (delta_R) |
| MRT proximity (v1 S1) | +14.73 points | yes | +16.48 points | yes | H2 supported (an association, at zoning level): the work/school half (delta_W), the residential half (delta_R) |
| Continuous shares (v1 S3) | +11.49 points (CI +11.24 to +11.76 points) | no null | +10.00 points (CI +9.81 to +10.17 points) | no null | not applicable |
| Without industrial land (NOT PRE-SPECIFIED) | +11.90 points | yes | +16.48 points | yes | H2 supported (an association, at zoning level): the work/school half (delta_W), the residential half (delta_R) |

## Notes

- Effects are differences in shares, in percentage points.
- Any result is an association, not proof of trip purpose (L5).
- Full numbers are in `h2_results.json`.
