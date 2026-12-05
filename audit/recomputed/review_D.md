# Review D: audit recompute scripts and tests (agents A, B, C)

Reviewer D wrote none of the reviewed code. Throwaway checks are in
`C:\Users\user\AppData\Local\Temp\claude\review_D\` (a_dups.py, c_h2.py, ef_rain.py, g_null.py).
No repo file other than this one was modified.

Test run: `.venv/Scripts/python -m pytest -m audit tests/audit -q` gives **77 passed, 18 xfailed** in 3.6 s. All results come from the cached JSONs; nothing was recomputed during the run.

## Independence

- No script imports `youbike_patterns`. `r_corridors.py:22` imports `load_trips` from `r_rain.py` (another audit helper), which is fine.
- A reads `data/interim/cleansing_report.json`, `station_name_map.csv`, `data/processed/trips` and `hours.parquet` only as comparison targets. It also reads `configs/typhoon_warnings.csv`, `configs/work_suspensions.csv` and `configs/pipeline.toml` (r_data.py:345-369) as the source of the expected values. The typhoon, suspension and split checks therefore only test the code against its own config; no external source is involved.
- C does the same for disruption days (`r_rain.py:185-197`).
- C depends on an NCHU weather mirror outside the repo (`r_rain.py:31`). A forced recompute fails on any other machine. The mirror's values are 100% identical to CODiS, so it confirms the stamp convention only. It is not an independent measurement.
- B and C hard-code teammate claims (`r_cluster.py:59-74`, `test_audit_rain.py:13-20`, `test_audit_corridors.py:234-242`). They match `main:reports/metrics/*.json` where I checked (H3 and H4 test values).

## Agent A (data)

CONFIRMED (rechecked)
- 16,699 exact duplicates, and they are chance collisions. A's statistic counts adjacent sorted pairs (r_data.py:113-121). It is biased upward because ties block 1-s neighbours: it gives 0.517. An **all-pairs** count within (rent_time, origin, dest) gives p0 = 16,887 and p1 = 33,377, so p0/p1 = 0.506. The expected value is 0.5, so the excess is about 200 pairs (about 1.5 SD). A stronger test: duplicate twins sit next to each other in file order 14.5% of the time, against 14.3% for 1-second pairs (median row gap 233 vs 222). Double logging would make twins adjacent.
- 127,383 trips (1.7245%) have a null origin_id or dest_id in `data/processed/trips` (origin 30,736, dest 98,288).
- Row-level rent_hour, return_hour and duration equality with the processed trips. Kept count is 7,386,834.

WEAKNESSES
- `test_audit_data.py:63`: the tolerance 0.4 < ratio < 0.65 would accept about 4,000 double-logged rows. Use the all-pairs ratio with a band of about ±0.03.
- The return-hour check (r_data.py:160-161) re-implements the pipeline's +30 min midpoint rule. It validates the implementation, not the assumption. The rule moves 418,114 trips (5.7%) to a later hour than the floor(rent + duration) rule does.
- NAME-2 xfail (`test_audit_data.py:155-158`) asserts zero null IDs. No matcher can satisfy that when names are genuinely unmatched, so it is a disclosure point, not a code defect. The 99.13% trip-end rate is reported.
- CAL-1: the pipeline carries a separate `is_work_suspension_day` flag. Keeping day_type equal to the DGPA calendar is a design choice. Its real consequence is H3-1 (below).
- SPLIT-1 is real (station_types.py:105-107 inner-joins on return hour) but tiny (58 arrivals).
- `test_processed_null_ids_equal_unmatched_volume` compares one pipeline output with another.

ERRORS: none found.

## Agent B (H1/H2)

CONFIRMED
- c1 is reproduced exactly from B's cache with my own code: the AM≥1.25×PM arrival rule on learn gives work +37.24pp and home +37.40pp on test. Permuting **those** labels gives mean -0.3pp (SD 1.9pp). B's own c2 permutes the cluster role groups, not the c1 labels; the conclusion is the same.
- Gap statistic: the Tibshirani rule `g[i] >= g[i+1] - s[i+1]` with `s = sd*sqrt(1+1/B)` is correct (r_cluster.py:409-425). Gap rises monotonically to k=8 for both references.
- Persistence: the a1 null (r_cluster.py:467-477) applies the **same** per-station permutation in learn and test. It therefore keeps each station's self-similarity and destroys only the shared shapes between stations. The null persistence is 0.877 (p95 0.901, max 0.9019, n=20) against a real value of 0.9019, which equals the null max. The null is meaningful: it is not trivially 1.0, and it shows that persistence measures station stability rather than types. H1 stability evidence has to rest on ARI (0.94 vs null max 0.43).

ERRORS (interpretation)
- `test_h2_holds_with_departure_based_labels`, reason at `test_audit_cluster.py:157-161`: I reproduced the -20.8pp. However, the log ratios log(AM arr/PM arr) and log(PM dep/AM dep) correlate at **-0.56** across stations, and 548 of the 725 arrival-"home" stations are departure-"work". The departure rule does not encode commute roles, so the "opposite sign" is not evidence against H2. It shows that stations are AM-busy or PM-busy in both directions. Report this data property instead.

WEAKNESSES
- ARI-threshold xfail (`:79-84`): it rests on 1 of 35 null draws (k=5, 0.519), with 5 reps per k and n_init=10. At the chosen k=4 the null max is 0.466 (5 reps) or 0.442 (20 reps). The threshold is loose, but the real ARI (0.94) clears every null by more than 0.5.
- Role-normalised xfail (`:126-130`): "equals null max" uses only 5 null reps, and the null mean is 0.075.
- Threshold-sweep xfail: the 0.75 at N=200 is one seed-fixed run with no seed check.
- c3 and c4 nulls (r_cluster.py:607-608, 618-619) record 0.0 whenever the rule labels no work or home cluster. That happens in 79% of c3 draws and 100% of c4 draws. Their summaries are degenerate (all zeros, not an effect distribution). No test uses them.
- H2 bootstrap resamples days only (r_cluster.py:334-338), so the CI half-width is about 0.3pp. `test_campus_name_effect_ci_above_zero` passes on that CI, while the random-station-set null (SD 1.1pp) says the effect is not significant. The passing test is misleading.
- B drops duplicates and keys stations by name, so it gets 1,244 learn stations against the pipeline's 1,222. The reproduction tolerances (±0.05 ARI) absorb this.

## Agent C (H3/H4)

CONFIRMED
- H3-1 recomputed from processed trips plus raw CODiS JSON with my own matching code; my rainy/dry flags agree 100% with hours.parquet. The validate result is -70.13% zero-filled and -55.72% with 2023-08-03 as missing (118 of 126 rainy hours kept). Learn and test are unchanged.
- NB GLM test RR is 0.4415 [0.3565, 0.5468]. A discrete NB2 with joint alpha (0.0335, identical to C's profile alpha) and date-clustered SE gives the same values. The spec is sound: service hours 6-23, hour×day_type and month fixed effects, temperature terms, typhoon flag. No offset is needed for citywide counts.
- H4-1 recomputed on **ID-based** processed pairs (131,803 pairs, 1,501,337 trips, exactly the pipeline's numbers). The independent null's top 10% of its own 470,966 non-empty cells is 47.2%. At K = 13,181 it is 25.0%.

ERRORS
- `test_h4_survives_fair_null` and the H4-2 reason ("ranked by raw volume, mostly tracks station size") ignore the pipeline's **gravity null** (corridors.py:16-22, 286-287). In `reports/metrics/h4_corridors.json` the gravity null carries **74.4%** against the observed 78.4% (test). The independent null is the easy null. Calling it "fair" overstates H4. The equal-K correction is conservative for the gravity null too (147k null pairs > 132k observed).

WEAKNESSES
- H4-2 xfail is a grep for the word "lift" (`test_audit_corridors.py:320-322`); a comment containing the word would flip it. The top filtered lifts (about 200-280, MRT exit to an adjacent station) mostly measure distance decay.
- `top_10pct_of_all_possible_cells` is always 1.0 (r_corridors.py:105-106), so it is degenerate.
- Wording slips: the H3-1 reason says "zero rentals in every hour", but 2023-08-03 has 9 rentals in hours 0-5 (zero only in service hours). The mapreduce citation is :51, but the fillna is at :53. The H4-1 reason says "~482k" (C's name-based null); the pipeline's is 470.7k.
- `test_nb_and_matched_estimates_are_consistent_on_test` uses a tolerance of 0.15 (actual difference 0.068).
- The CI replication is bit-identical because it uses the same seed and algorithm. That checks the implementation, not robustness.
