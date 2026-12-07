# 04 - Metrics we would show, recomputed, against a null or baseline

All values are on the **test split (Oct–Dec 2023)** unless marked, and were recomputed
from `data/raw/` by `tests/audit/recompute/`. "Beats?" asks whether the real value is
clearly outside the null or baseline.
- yes = outside the null's range or its 95% interval;
- no = inside it;
- n/a = no meaningful null exists.

| # | Metric | Repo value | Recomputed | Null / baseline | Beats? | Show it? |
|---|---|---|---|---|---|---|
| 1 | Rows; kept after cleansing | 7,388,479; 7,386,834 | same | - | n/a | Yes, as a data fact |
| 2 | Exact duplicate rows (kept) | not reported | 16,699 (0.23%) | 0-s vs 1-s collision ratio 0.506 vs chance 0.5 | consistent with chance | Yes, one line: "kept, consistent with chance collisions" |
| 3 | Trip ends matched / both ends matched | 99.13% / - | 99.13% / 98.28% | - | n/a | Yes, both. Trips lost to station-level work: 127,383 (1.72%) |
| 4 | H1 test ARI (learned types vs independent re-fit), k = 4 | 0.929 | 0.944 | hour-shuffle null max 0.449; citywide-mean multinomial null mean 0.305 / max 0.420; random labels 0.005 | **yes** | Yes, **with the null next to it** |
| 5 | H1 pre-registered bar "ARI ≥ 0.5" | passed | - | null maxima 0.42–0.66 over k = 2..8 | **no**: the bar is inside the null range | No. Replace it with "ARI vs null" (#4) |
| 6 | H1 persistence (station keeps its type) | 0.900 | 0.902 | hour-shuffle null that keeps station identity: mean 0.877, p95 0.894, max 0.902 | **no** | No. It measures self-similarity, not types |
| 7 | H1 silhouette, k = 4 | 0.233 | 0.231 | null p95 0.049 (hour-shuffle) / 0.137 (multinomial) | yes, but absolute value is weak (< 0.25) | Yes, with the null; say "weak but real structure" |
| 8 | H1 best k by silhouette / gap | k = 4 by stability rule | silhouette max at **k = 2** (0.342); gap rises to k = 8 | - | k = 4 not supported independently | Show the k table honestly |
| 9 | H1 stability vs threshold N (trip ends per month) | N = 100 only | ARI 0.70 / 0.89 / 0.94 / 0.75 / 0.90 at N = 0 / 50 / 100 / 200 / 500 | - | not robust | Yes, in the report (not on a slide) |
| 10 | H1 confound: departure-share η² across clusters | - | 0.87 | - | the types *are* mostly this axis | Yes, as the honest interpretation |
| 11 | H1 structure after removing the departure axis | - | silhouette 0.130 (k = 4); 0.203 (k = 3) | null p95 0.178 (k = 4); 0.196, max 0.219 (k = 3) | **no** at k = 4; barely at k = 3 | Yes, report text |
| 12 | Ward vs k-means agreement (k = 4) | - | ARI 0.57 | random labels ≈ 0 | moderate | Report |
| 13 | H2 work effect (AM − PM to "office" types) | +32.2 pp | +32.0 pp | **label rule alone: +37.2 pp**; permuted labels ≈ 0 | **circular**, so not a test | **No**, not as evidence for H2 |
| 14 | H2 home effect (PM − AM to "residential") | +30.1 pp | +30.1 pp | rule alone +37.4 pp | circular | No |
| 15 | H2 campus-named destinations, AM − PM share | +1.0 pp | +0.8 pp | random same-size station sets: p95 +1.8 pp | **no** | Only as "no support found" |
| 16 | H3 matched change, rainy vs dry (repo method) | −62.6% [−70.0, −52.8] | same, to 1e-6 | placebo dry vs dry −0.7% | **yes** | Yes |
| 17 | H3 stricter match (weekday × hour, holidays separate, same month, whole-day bootstrap) | - | −63.5% (test); −61.4% [−65.4, −56.3] full year | placebo ≈ 0 | **yes** | Yes, as the robustness row |
| 18 | H3 NB GLM rate ratio (rain ≥ 0.5 mm; hour × day type + month + temperature; SE clustered by date) | missing | **0.44 [0.36, 0.55]**; full year 0.47 [0.43, 0.52]; no typhoon days 0.43 [0.33, 0.56] | RR = 1 | **yes** | **Yes: this is the headline the proposal promised** |
| 19 | H3 rain ≥ 1.0 mm (matched) | - | −72.4% | placebo | yes | Report (dose–response) |
| 20 | H3 trace-only hours vs dry | - | −26.4% [−30.8, −21.7] | placebo | yes | Report |
| 21 | H3 validate split | −70.1% | −70.1%; **−55.7%** with the 2023-08-03 outage treated as missing | - | - | Show −55.7% with a footnote |
| 22 | Weather alignment: corr(rain, residual) for h / h+1 / h+2 | h+1 used | −0.55 / **−0.61** / −0.50 | - | h+1 strongest | Report (method) |
| 23 | H4 Gini over observed pairs | 0.824 | 0.823 | - | n/a | Yes |
| 24 | H4 top-10% share of pairs | 78.4% | 78.3% | independent null 47.1% (own cells), **25.0% at equal cell count**; gravity null 74.4–74.5%, **72.5% at equal cell count** | **yes vs both**; ≈ 6 pp over gravity | Yes, **against the gravity null** |
| 25 | H4 top-1% share | 44.9% | 44.9% | gravity 35.3% (repo; not recomputed) | yes (UNVERIFIED null) | Yes, mark the null source |
| 26 | H4 top-100 corridor Jaccard learn vs test | 0.695 | 0.667 | - | n/a (stability) | Report |
| 27 | H4 pair lift (expected ≥ 5, observed ≥ 30) | missing | top lifts 140–284 on 700–4,260 trips; median distance 0.52 km | lift = 1 | yes, but driven by short distance | Optional; say "short hops" |
| 28 | FP-growth rules holding in test | 238 of 267 | not recomputed | - | UNVERIFIED | No (low information) |
| 29 | Spark RDD vs DataFrame vs pandas (4 aggregates, full year) | not checked | **0 mismatched keys** of 6.7 M rows; RDD 1,915 s vs DataFrame 55 s | exact equality | equal | Yes, as the MapReduce demo |
| 30 | Pipeline determinism (run 1 vs run 2) | not checked | cleanse + organize: 36 of 36 files identical; analyze vs teammate run: identical up to float noise | content equality | equal | Report |

## What this means for each hypothesis

| | Honest status today | Metric to show |
|---|---|---|
| H1 | **Partly supported.** Stable structure, far above the nulls (#4, #7). It is one-dimensional and mostly reflects how close a station is to an MRT exit (#10, #11). k = 4 is a choice, not a finding (#8). | #4 with null, #7 with null, #10 |
| H2 | **Not tested.** The current test is circular (#13, #14), and the one non-circular check finds nothing (#15). | none yet |
| H3 | **Supported as an association.** −55% to −64% across methods, and the NB RR is 0.44 on test. | #18 headline, #16/#17 as checks |
| H4 | **Supported.** Concentration clearly beats size + distance (gravity) by about 6 pp at equal cell count (#24). | #24, #23, #25 |
