# C2 - H3: negative binomial model as the headline (owner: 鄞永力, est. 5 h, ★ Dec 14)

## Goal
The proposal promised a model that adjusts for hour, day type, month and temperature. Add it to `analysis/rain.py` as **one function**. Its rate ratio becomes the H3 headline. The existing matched estimate stays as the robustness check. Also add the dose–response, and the validate value with the outage day treated as missing.

## Files
- `src/youbike_patterns/analysis/rain.py`: one new function, e.g. `fit_negative_binomial`, called from `run_rain`. Do not change `match_controls`.
- `configs/pipeline.toml`: only inside `[analysis.rain]`.
- `src/youbike_patterns/reporting.py`: only `_section_h3`.
- `pyproject.toml`: add `statsmodels` to the dependencies, then tell the C1 owner so the lock is regenerated.
- `tests/test_hypotheses.py`: one synthetic test, e.g. a known rate ratio recovered within 5%.
- `README.md`: only the H3 row of the Results table.
- `docs/methodology.md`: only the H3 section.

## Specification
The audit's version is in `tests/audit/recompute/r_rain.py`; read it before writing yours. Its spec, from `r_rain.json` → `nb_glm.spec`:
- **Model:** NB2 GLM on service hours 06–23: `rentals ~ rain + C(hour)*C(day_type) + C(month) + temp + (temp-25)^2`.
- **Flags:** one flag for typhoon days and suspension days, plus a separate work-suspension-day flag.
- **Fitting:** α by profile likelihood; standard errors clustered by date.
- **Rain:** precipitation ≥ 0.5 mm, using the pipeline's existing h+1 weather alignment (`cleanse/weather.py`).

## Acceptance test, with values to match (`audit/recomputed/r_rain.json`)

| Output in `reports/metrics/h3_rain.json` | Key in `r_rain.json` | Value | Tolerance |
|---|---|---|---|
| Test rate ratio (rain ≥ 0.5 mm) | `nb_glm.test.rain_only.rain05.rate_ratio` | 0.4415 | ± 0.01 |
| 95% interval | `….ci_low` / `….ci_high` | 0.3565 / 0.5468 | ± 0.02 |
| Test RR without typhoon days | `nb_glm.test.rain_only_without_typhoon_days.rain05.rate_ratio` | 0.4303 | ± 0.01 |
| Validate matched change, outage hours missing | `replication_outage_hours_as_missing.validate.change` | −0.5572 (CI −0.6215 to −0.4725) | ± 0.005 |
| Dose–response: matched change at ≥ 1.0 mm, test | `strict_matched.rain_ge_1_0.test.change` | −0.7244 | ± 0.02 (the audit's matching is stricter) |
| Trace-only hours vs dry, test | `strict_matched.trace_only.test.change` | −0.2427 (CI −0.3119 to −0.1722) | ± 0.02 |
| Existing matched estimate (must not change) | `teammate_replication.test.change` | −0.6257 (CI −0.7001 to −0.5277) | ± 0.001 |

## Pitfalls
- **Time alignment.** Use the h+1 alignment the pipeline already uses. The audit found it the strongest (`alignment.strongest_negative_association`). Re-aligning silently moves the estimate.
- **Interpretation.** Report RR, not a percentage of "riders lost". The result is an association, not causal.
- **Outage day.** 2023-08-03 has zero-rental hours (a work-suspension day). Treat it as missing for the validate headline and keep −70.1% in a footnote.
- **Shared files.** `reporting.py` is also edited by C3, C4, C6, C10, C11 and C13b (C13b edits `_section_h3` and `rain.py` after you); `pipeline.toml` by C3, C4, C6, C12 and C13a; `README.md` by C1, C3, C4, C6 and C14; `docs/methodology.md` by C6 and C8. Keep your diff inside `_section_h3`, `[analysis.rain]`, the H3 README row and the H3 methodology section, and rebase on `main` before the PR.
- **Dependency.** statsmodels is a new dependency, so coordinate with C1.
