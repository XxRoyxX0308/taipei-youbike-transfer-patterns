# 11 - Verification I: task briefs (7614db7) and the 07 runner.py fix (a07b8b6)

Verifier I. Every JSON value was printed from its cited key path.

## 1. Recomputed values

- **C2: OK, all 7 rows.** Stored: 0.44152 (0.35653 / 0.54677); 0.43031; −0.55722 (−0.62150 / −0.47252); −0.72435; −0.24270 (−0.31189 / −0.17223); −0.62568 (−0.70007 / −0.52775). The spec matches `nb_glm.spec`, including the two flags. The −70.1% footnote is `teammate_replication.validate.change` −0.70133. `alignment.strongest_negative_association` is the h+1 PIPELINE variant.
- **C6: OK, all 8 rows.** 0.78338; K 13,505; independent top-K 0.24999; gravity 0.72471 (max 0.72540) with K 12,940; observed in scope 0.78444; `pairs_passing_filter` 2,812. Rank-1 pair: 吳興公車總站 → 泰和公園, 1,447 trips, lift 283.78, 0.5237 km. Median 0.5205; dropped share 0.02988; unfiltered max 6.
  - Minor: the headline's "78.4%" is the gravity-scope figure (0.7844). The full-test figure 0.7834 rounds to 78.3%. The excess is 5.97 pp, so "about 6" is still right.
- **C10: OK, all rows.** 7,388,479 / 7 / 185 / 1,453 / 7,386,834 / 0 / 16,699 / 0.505947 / 30,736 / 98,288 / 127,383 / 18. 7 + 185 + 1,453 = 1,645 = 7,388,479 − 7,386,834. Audit match rates: 0.96928 and 0.984184, OK.
- **C8 and C12: OK.** 127,383 / 30,736 / 98,288. 127,383 / 7,386,834 = 1.7245%, so 1.72%.
- **C13a: OK.** η² 0.86828. Cluster means 0.0904 / 0.3417 / 0.1838 / 0.7709 (clusters 0–3).
- **C13b and C13c: OK.** 0.44152; 0.78338; `typhoon_days_by_split.test` = 5. 2023-08-03 is in validate, OK.
- **C7 r_spark: OK.** `mismatched_keys` = 0 for `rdd_vs_df` in hourly_rentals, station_hour, od_pairs and daily_destinations.

No missing key paths. No wrong split, null family, or CI-vs-point mix-up.

## 2. Values from other sources

- **January counts: OK.** 593,490 and 663 / 368,676 / 140,286 / 90,882 (08 §1, lines 17–21).
- **Runtimes: OK.** 41.5 s (09 line 42) and 59.8 s (08 line 8). 1,222 stations and 50 lines: 08 line 36, OK.
- **Cold start 28 s, and 134 s with 48 partitions (C7): UNVERIFIABLE.** Neither value appears anywhere in audit/ or demo/.
- **Test counts: OK against 08 §6** (77 passed, 115 skipped; 101 passed, 14 xfailed).
  - WRONG pointer: C14 also cites `audit/09_verification_h.md`, which contains no pytest counts.
  - Note: 08 ran `pytest -m audit tests/audit`, not the bare `pytest -m audit`.
- **Match rates: OK.** `cleansing_report.json`: `trip_end_match_rate` 0.991267 and `both_ends_match_rate` 0.982755.
- **statsmodels: OK.** It is absent from `pyproject.toml` (lines 23–33).
- **CSV header: OK.** `借車時間,借車站,還車時間,還車站,租借時數,借車日期`.
- **reporting.py and pipeline.toml names: OK.** `_section_h1` (50), `_h2` (81), `_h3` (104), `_h4` (158), and `write_findings` (255), which has a `## Data` block. The tables `[sources.stations]` (47), `[analysis.station_types]` (146), `[analysis.commute]` (168), `[analysis.rain]` (173) and `[analysis.corridors]` (182) all exist.
- **C1: OK.** 46 pins and the cited versions; Java 21 in CI. `809ecc7` touches `cleanse/runner.py`.

## 3. The 07 fix (runner.py row)

**OK, every citation:**
- `station_types.py:269` reads `station_hour`;
- `commute.py:101` reads `daily_destinations`;
- `commute.py:103` reads `station_types`;
- `rain.py:114` reads `hourly_rentals`;
- `corridors.py:262` reads `od_pairs`;
- `rules.py:38-45` reads `station_types` and then the processed trips. rules.py has no `counts` read.
- runner.py is 64 lines.

The row omits the `hours` and `stations` inputs. That is incomplete, not wrong.

Outside scope, WRONG: 07 lines 15–16 cite `pipeline.toml [clustering]` and `[hypotheses]`. Neither table exists.

## 4. Rule compliance

- **URLs: OK.** C12 and C13a say to open and check the source live, and "Do not guess". No brief contains a URL.
- **"Rebase on main before the PR": OK** in every brief that touches a shared file (C7 touches none).
- **Lists of other tasks touching a shared file: WRONG.**
  - The README table omits C13b (`_section_h3`, `rain.py`) and C13c (`_section_h4`, `corridors.py`).
  - So C2 does not name C13b, and C6 does not name C13c, although each shares the same section.
  - C10 and C11 do not list C13b or C13c.
  - C13c lists no other editors at all.
  - C14 says README.md is edited by "C1–C6", but no C5 is listed.
- **Scope: WRONG, 2 cases.**
  - The README assigns C2 the README H3 row and the methodology H3 section, and C6 the README H4 row and the methodology H4 section. Neither brief lists those files.
  - C12's pitfall tells the owner to edit `cleanse/stations.py`, which is not in its Files list.

**Verdict:** the numbers are clean. The fixes needed are the shared-file lists, two scope gaps, one wrong pointer (C14 → 09), and two unsourced timings in C7.
