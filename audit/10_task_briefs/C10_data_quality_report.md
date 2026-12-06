# C10 - Data-quality report and cleaning-rules table (owner: 鄞永力, est. 5 h, Jan 8)

## Goal
Generate two outputs from the numbers the cleansing stage already computes, so the report shows them in one place:
- a 6-dimension data-quality report: completeness, validity, accuracy, consistency, timeliness, uniqueness;
- a cleaning-rules table: rule, reason, rows affected.

## Files
- `src/youbike_patterns/cleanse/runner.py`: add any missing counters to `cleansing_report.json`. The unmatched-trip counters were added in `809ecc7`; follow the same pattern.
- `src/youbike_patterns/reporting.py`: only the Data lines in `write_findings`, or a new `_section_data` function.
- `reports/tables/data_quality.csv` and `reports/tables/cleaning_rules.csv` (generated).

## Acceptance test, with values to match (`audit/recomputed/r_data.json`)

| Item | Dimension | Key | Value |
|---|---|---|---|
| Raw rows | completeness | `year.rows` | 7,388,479 |
| Rows with an empty field | completeness | `year.null_any_field` | 7 |
| Duration < 30 s | validity | `year.dur_lt30` | 185 |
| Duration > 6 h | validity | `year.dur_gt6h` | 1,453 |
| Rows kept | - | `year.expected_kept` | 7,386,834 (dropped = 7 + 185 + 1,453 = 1,645) |
| Rent time outside the file's month | consistency | `year.rent_outside_file_month` | 0 |
| Exact duplicate rows (kept, see below) | uniqueness | `year.exact_dup_rows` | 16,699 |
| Duplicate vs 1-second-apart ratio (chance-collision check) | uniqueness | `year.pairs_ratio_0_to_1` | 0.506 (≈ 0.5 means chance) |
| Trips with an unmatched origin / destination / either | accuracy (matching) | `processed_trips.origin_id_null` / `dest_id_null` / `either_id_null` | 30,736 / 98,288 / 127,383 |
| Service hours with zero rentals | timeliness (outage) | `r_rain.json` → `hourly.service_hours_with_zero_rentals` | 18 |

All counts must match exactly.

## Pitfalls
- **Match rates.** `r_data.json` also has `year.match_both_ends` = 0.969 and `year.match_trip_ends` = 0.984. Those come from the **audit's own simpler name normalisation**, not the pipeline's matcher. The pipeline's figures are 99.13% trip ends and 98.28% both ends (`cleansing_report.json`). Report the pipeline's figures and do not "fix" them toward the audit's.
- **Duplicates.** They are kept because the evidence says they are chance collisions (finding DATA-2). The table must say "kept" and give the reason, not "removed".
- **Timeliness.** For a 2023 archive this means the outage hours and the data's publication date, not freshness.
- **Shared files.**
  - `reporting.py` is also edited by C2, C3, C4, C6, C11, C13b and C13c. Keep your diff in the Data lines or your new function.
  - `cleanse/runner.py` changed in `809ecc7`.

  Rebase on `main` before the PR.
