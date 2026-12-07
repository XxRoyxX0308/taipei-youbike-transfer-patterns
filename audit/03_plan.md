# 03 - Plan to continue

This plan builds on what the repo already does. It does not ask for a rewrite.

- **Owner roles:** **DP** = data pipeline (鄞永力); **CE** = clustering and evaluation (魏提安); **SD** = Spark and demo (謝尚諳).
- **Estimates** are in focused hours.
- **Finding ids** refer to `02_findings.md`.

## 0. Decisions to take first (whole team, 30 min, before anything else)

1. **H2:** drop the circular test (H2-1). Option (a) is the cheapest honest result. Option (b) must be fully specified before anyone looks at the data, so it is not chosen after seeing results.
   - (a) Present H2 as **"not tested yet"** on Dec 14, with the reason, and replace it by Jan 8.
   - (b) Define destination roles **without** using AM/PM arrival shares, then test H2 on held-out days. Two options:
     - name tags plus district land use;
     - k-means on departure profiles only, *named* from external data.
2. **Split:** keep month blocks as the pre-registered split (they match the PDF). Add the 8/1/1 whole-day split as the stability check. See `01_repo_map.md` §6.
3. **Threshold N:** keep 100 trip ends per month. Report the sweep (H1-6) instead of searching for a "best" N.
4. **Duplicates:** keep them (DATA-2) and state why. This is a change from the proposal text ("removed").

## 1. Minimal path to an honest Dec 14 demo (8 days)

| # | Task | Owner | Est. | Depends on | Done when |
|---|---|---|---|---|---|
| D1 | Merge this audit branch after review. The only code change is the NAME-2 report fix | CE | 1 | - | `pytest` and `pytest -m audit` pass on main |
| D2 | Freeze the environment: copy `audit/env/requirements-lock.txt` to the repo root and add `pip install -r requirements-lock.txt` to the README. Pin Java 21 (as in CI) and say Java 25 also works | DP | 1 | D1 | A fresh venv installs from the lock file |
| D3 | **H3 headline = NB rate ratio.** Port the NB GLM from `tests/audit/recompute/r_rain.py` into `analysis/rain.py` as one function. Keep the matched estimate as the check | DP | 4 | D1 | `h3_rain.json` has `nb_rate_ratio`; test RR ≈ 0.44 [0.36, 0.55] |
| D4 | H3 validate: show −55.7% (outage day treated as missing) as the main value, with −70.1% in a footnote | DP | 1 | D3 | FINDINGS.md updated by the code |
| D5 | **H1 slide with nulls.** Add a null-reference function to `station_types.py` (hour-shuffled profiles; report the null ARI and silhouette next to the real ones). Present the types as "a rent/return-balance axis, strongly tied to MRT exits" (H1-5). Show the k table honestly (H1-4) | CE | 6 | D1 | `h1_station_types.json` has `null` values; slide shows real vs null |
| D6 | **H2:** apply decision 0.1. If (a), one slide: "our first test was circular; here is why; the replacement method is …". Change `commute.py` verdict text to "not tested" | CE | 2 | 0.1 | No slide claims "H2 supported" |
| D7 | **H4 slide against the gravity null at equal cell count.** One function in `corridors.py` that compares the top-k cells of the null with the same k as observed (H4-2) | SD | 3 | D1 | Slide: 78.4% vs about 72.5% |
| D8 | **MapReduce demo:** run the RDD job on one month live (about 2–3 min) next to DataFrame `groupBy`, and show that they match row by row (see SPARK-1) | SD | 3 | D1 | A demo script prints "0 mismatched keys" |
| D9 | **Offline demo:** pre-render the maps as PNG (already in `reports/figures`), or bundle the tiles. Rehearse with Wi-Fi off | SD | 2 | - | Demo runs offline |
| D10 | Slides: one per lifecycle step, and one "limits" slide covering: transfer trips only; MRT/bus → bike only; association, not causation; no inventory or net flow; one rain gauge | all | 6 | D3–D9 | Rehearsed twice |
| D11 | **Explainability drill.** Each owner explains their modules to the other two without notes (see §4) | all | 3 | D1 | Each owner answers 5 "why" questions per module |

**Minimum set if time runs out:** D1, D3, D5, D6, D7, D9, D10, D11. Total about 26 h of work, spread over 3 people and 8 days.

## 2. For the Jan 8 report

| # | Task | Owner | Est. | Depends on |
|---|---|---|---|---|
| R1 | Replacement H2 test (decision 0.1b), pre-registered in `pipeline.toml` before running, evaluated on test once | CE | 8 | D6 |
| R2 | 8/1/1 whole-day split as the stability check; ARI and NMI with nulls on both split schemes | CE | 5 | D5 |
| R3 | Ward and gap statistic in the repo, not only in the audit (H1-8) | CE | 3 | D5 |
| R4 | Pair lift with expected ≥ 5 and observed ≥ 30; a top-lift corridor table (H4-3) | SD | 3 | D7 |
| R5 | 2023 station snapshot (Wayback 2023-10-07) used first, live feed only as fallback; manual check of 安強公園 and 南京林森路口(東南側) (NAME-2/4) | DP | 5 | - |
| R6 | Rain by station type, as exploratory analysis with an FDR correction | DP + CE | 4 | D3, R1 |
| R7 | Report sentences for every deviation in `01_repo_map.md` §5 (D2–D14) | all | 3 | - |
| R8 | SPLIT-2 fix (arrivals take the split of their rent date) | CE | 1 | - |

## 3. Frozen as "future phase"

* Net flow, station emptying or filling, and rebalancing. **Not observable** in transfer-only, one-direction data. Drop from all slides.
* Gaussian mixture model, t-SNE: optional (v3 lists them as "if time permits").
* Built-environment or land-use join (would make station names meaningful).
* Multi-gauge rain (CWA automatic stations).
* FP-growth over corridors with Kulczynski (proposal item; low value given H4-4).

## 4. Explainability risk (course rule: each member explains their code)

One person wrote every line (GOV-1). The following would be hard to explain without study:

| Module | Nominal owner | What is hard to explain | Mitigation |
|---|---|---|---|
| `analysis/station_types.py` (Hellinger transform, ARI protocol, `label_types` rules) | CE (魏提安) | Why sqrt profiles; why "persistence" is weak; why naming rules make H2 circular | D5/D6; read §H1 of `02_findings.md` |
| `analysis/mappers.py`, `mapreduce.py` (multi-output MapReduce in one pass, stdlib-only mappers for Windows worker start-up) | SD (謝尚諳) | Multi-job keys; why no pandas in workers | D8 demo; walk through `map_all_jobs` |
| `analysis/corridors.py` (gravity model, tri-proportional fitting) | SD (謝尚諳) | Iterative proportional fitting, deterrence bands | Present only the result plus one sentence; the details stay with DP |
| `analysis/rules.py` (FP-growth) | SD (謝尚諳) | Low information (H4-4) | Leave it out of the demo |
| `cleanse/station_names.py` (wildcard and fuzzy matching) | DP (鄞永力) | - | Author is the owner |
| NB GLM (new, D3) | DP (鄞永力) | Overdispersion, clustered standard errors | Keep it to one formula in `rain.py`, with a docstring |
