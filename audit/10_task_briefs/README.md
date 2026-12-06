# 10 - Task briefs for 鄞永力 and 謝尚諳

The plan's tasks are listed in `audit/03_plan.md` and the session plan (Part C). This folder holds a self-contained brief for every task that **鄞永力 or 謝尚諳 owns**. Each owner implements their own tasks; the audit does not edit their modules.

## Rules for every task

1. **Branch:** create a new branch from `main`, named `feat/<task>-<short-name>` (e.g. `feat/c2-h3-nb`). Do not branch from `audit/*`.
2. **Shared files:** change only your own section, keep the diff minimal and do not reformat other code. Rebase on `main` before opening a PR.
3. **Numbers:** your result must match the value given from `audit/recomputed/*.json`, within the stated tolerance. If it does not match, do not change the target; tell the team.
4. **Checks before the PR:**
   - `ruff check src tests`;
   - `ruff format --check src tests`;
   - `pytest`;
   - `pytest -m audit` (needs `data/raw/`; run locally).
5. **Verification:** someone other than the author checks the acceptance test.

## Briefs

| Brief | Owner | Dec 14 minimum set? |
|---|---|---|
| [C1 - lock file](C1_lock_file.md) | 鄞永力 | ★ |
| [C2 - H3 negative binomial model](C2_h3_nb_glm.md) | 鄞永力 | ★ |
| [C6 - H4 at equal cell count + pair lift](C6_h4_equal_cells_lift.md) | 謝尚諳 | ★ |
| [C7 - offline demo rehearsal](C7_demo_rehearsal.md) | 謝尚諳 | ★ |
| [C8 - governance docs](C8_governance_docs.md) | 鄞永力 | ★ |
| [C10 - data-quality report + cleaning-rules table](C10_data_quality_report.md) | 鄞永力 | |
| [C11 - takeaway and limits note per figure](C11_figure_notes.md) | 謝尚諳 | |
| [C12 - 2023 station snapshot](C12_station_snapshot_2023.md) | 鄞永力 | |
| [C13a - distance to the nearest MRT exit](C13a_mrt_exit_distance.md) | 鄞永力 | |
| [C13b - rain × station type (exploratory)](C13b_rain_by_station_type.md) | 鄞永力 (with 魏提安) | |
| [C13c - H4 typhoon / suspension sensitivity](C13c_h4_sensitivity.md) | 謝尚諳 | |
| [C14 - one command for pipeline + tests](C14_one_command.md) | 鄞永力 | |

## Shared files and who touches them

| File | Tasks (section each one may edit) |
|---|---|
| `src/youbike_patterns/reporting.py` | C2 and C13b `_section_h3` (C13b after C2); C3 `_section_h1`; C4 `_section_h2`; C6 and C13c `_section_h4` (C13c after C6); C10 Data lines in `write_findings`; C11 figure captions in every section (**do C11 last**) |
| `configs/pipeline.toml` | C2 `[analysis.rain]`; C3 `[analysis.station_types]`; C4 `[analysis.commute]`; C6 `[analysis.corridors]`; C12 `[sources.stations]`; C13a a new table |
| `README.md` | C1 Quick start; C3/C4 Results rows H1/H2; C6 Results row H4; C2 Results row H3; C14 Development |
| `docs/methodology.md` | C2 H3 section; C6 H4 section; C8 Limitations |
| `src/youbike_patterns/analysis/rain.py` | C2, then C13b |
| `src/youbike_patterns/analysis/corridors.py` | C6, then C13c |
| `pyproject.toml` | C1 (lock); C2 (adds `statsmodels`). Coordinate: C2 adds the dependency, then C1 regenerates the lock |
