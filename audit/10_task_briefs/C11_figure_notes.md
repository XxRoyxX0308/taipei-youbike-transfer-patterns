# C11 - A takeaway and a limits note for every figure (owner: 謝尚諳, est. 2 h, Jan 8)

## Goal
Every figure in `FINDINGS.md` gets two lines under it:
- one **takeaway** sentence: what to see;
- one **limits** sentence: what the figure does not show.

## Files
- `src/youbike_patterns/reporting.py`: only the figure-caption lines.

## Figures (from `reports/figures/`)

| Figure | Takeaway source | Limits note (suggested) |
|---|---|---|
| `overview_hourly_rentals.png` | Hourly pattern | Transfer trips only, not all YouBike trips |
| `h1_model_selection.png` | k table | "k = 4 is a modelling choice; silhouette prefers k = 2" (`audit/06` §3) |
| `h1_type_profiles.png` | Type profiles | The types mostly follow one rental-vs-return axis (`audit/06` §2) |
| `h1_station_type_map.png` | Map | Coordinates come from the 2026 station list |
| `h2_commute_effects.png` | - | **Must say the test is circular / withdrawn** (agree the wording with C4) |
| `h3_rain_effect.png` | Matched change | An association, not causal; one rain gauge |
| `h4_lorenz.png` | Concentration | Compare with the gravity null at equal cell count (C6) |
| `h4_corridor_map.png` | Top corridors | Short hops dominate; that is distance, not "special" corridors |

## Acceptance test
Every `![...]` image in the regenerated `FINDINGS.md` is followed by a takeaway line and a limits line. Check with a grep.

## Values to match
None new. Every number used in a caption must come from that hypothesis's metrics JSON, not be typed by hand.

## Pitfalls
- **Do this task last.** It touches the caption lines of **every** section, so it overlaps C2 and C13b (`_section_h3`), C3 (`_section_h1`), C4 (`_section_h2`), C6 and C13c (`_section_h4`) and C10 (Data). Start only after those are merged, rebase on `main`, and change only caption lines.
- **H1 and H2 wording.** The captions for these must match what 魏提安 presents. Ask him before writing them.
