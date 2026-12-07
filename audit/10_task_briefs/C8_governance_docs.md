# C8 - Governance docs (owner: 鄞永力, est. 2 h, ★ Dec 14)

## Goal
Close the four documentation gaps that Part A of the plan lists for the Governing stage.

## Files
- `docs/data_governance.md`: add one section.
- `DATA_SOURCES.md` (new, at the repo root): a short pointer only.
- `docs/lineage.md` (new).
- `docs/methodology.md`: only the `## Limitations` section.

## Contents
1. **No personal data** (`data_governance.md`). Say that:
   - the trip files contain no rider identifiers, card numbers or exact timestamps (rent time is given to the hour);
   - no data about individuals is collected or derived;
   - all sources are open government data.

   Check each claim against the raw CSV headers before writing it: `借車時間, 借車站, 還車時間, 還車站, 租借時數, 借車日期`.
2. **`DATA_SOURCES.md`.** Two lines pointing to the sources table in `docs/data_governance.md`. Do not duplicate the table.
3. **`docs/lineage.md`.** One table: raw file → script (`collect/…`, `cleanse/…`, `organize/…`, `analysis/…`) → output file → figure or metric. Use `layout.py` as the list of paths.
4. **Limitations** (`methodology.md`). Add:
   - H2: the circular test was withdrawn; a non-circular test is pre-registered in `audit/05`;
   - H1: the types mostly follow one rental-vs-return axis (`audit/06`);
   - 127,383 trips (1.72%) with an unmatched station end are excluded from station-level analyses;
   - station coordinates come from the 2026 live feed, not from 2023;
   - one rain gauge (CWA 466920);
   - transfer trips only.

## Values to match
- **Unmatched trips:** `audit/recomputed/r_data.json` → `processed_trips.either_id_null` = **127,383** (origin 30,736, destination 98,288).
- **Share:** 127,383 / `year.expected_kept` 7,386,834 = 1.72%.

## Acceptance test
- Each of the four items is present.
- All relative links resolve (check by clicking through on GitHub, or with a link checker).
- No claim about the data is made without checking it against the raw files.

## Pitfalls
- **No new legal or licence claims.** Copy the licence wording from the existing sources table.
- **Shared files.** `docs/methodology.md` is also edited by C2 (H3 section) and C6 (H4 section). Keep your diff inside `## Limitations` and rebase on `main` before the PR.
