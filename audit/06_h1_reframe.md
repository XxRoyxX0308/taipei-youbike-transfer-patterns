# 06 - H1 reframed: what the station types are, and what they are not

The numbers come from `audit/recomputed/r_cluster.json` and `reports/tables/h1_type_summary.csv`, recomputed from raw data (`02_findings.md` H1-1 to H1-8). No new analysis was run for this file.

## 1. The claim we can defend

> **H1 (reframed).** YouBike transfer stations fall into a small number of **stable usage types**. These types sit mainly along **one axis: how much of a station's traffic is rentals versus returns**. That axis is strongly linked to **closeness to an MRT exit**. The types keep their shape when they are re-fitted on held-out months.

The original wording claimed more. It said stations form "office, campus, residential …" types, as if those were discovered functions. The data does not support that wording (see §4).

## 2. Evidence for the reframed claim

| What | Value | Null or reference | Reading |
|---|---|---|---|
| Stability: test ARI, learned types vs an independent test-period fit, k = 4 | **0.944** (repo 0.929) | hour-shuffle null max 0.449; citywide-mean multinomial null mean 0.305, max 0.420; random labels 0.005 | The types are real, repeatable structure |
| Separation: silhouette, k = 4 | **0.231** | null 95th percentiles 0.049 (hour-shuffle) and 0.137 (multinomial) | Above the null but weak in absolute terms (< 0.25): the types overlap |
| Seeds | pairwise ARI ≥ 0.987 (n_init 25); test ARI 0.903–0.954 over 20 seeds | - | Not an artefact of one seed |
| What the axis is | rental share of trip ends explains **η² = 0.87** of between-cluster variance | - | The types are mostly one dimension |
| Link to MRT | "transit hub" type: 56% MRT-named stations (base rate 14%); 93% of MRT-named stations fall in it | - | The rental-heavy end of the axis is MRT exits |
| After removing the axis (rentals and returns normalised separately) | silhouette 0.130 at k = 4; 0.203 at k = 3 | null p95 0.178 (k = 4); 0.196, max 0.219 (k = 3) | **Little structure is left** beyond the axis: k = 4 is below the null, k = 3 only just above its p95 (still below the null max), k = 5 just above its p95 in all 5 seeds |
| Volume | ARI vs log-volume quartiles 0.07 | - | The types are not just busy vs quiet stations |

The four types in order along the axis, with the share of trip ends that are rentals:

| Type id | Repo label | Stations | Rental share | AM arrival share | PM arrival share |
|---|---|---|---|---|---|
| 2 | residential | 355 | 0.09 | 0.07 | 0.21 |
| 0 | office | 257 | 0.18 | 0.27 | 0.08 |
| 1 | residential (two-way) | 320 | 0.34 | 0.08 | 0.12 |
| 3 | transit hub | 290 | 0.77 | 0.03 | 0.04 |

Types 0 and 2 are both low-rental (0.18 and 0.09) and differ mainly in *when* bikes arrive (AM vs PM). That is the main part of the structure that is not the rental/return axis, and it comes from AM/PM arrival timing. That is exactly why H2 cannot use these labels (H2-1).

## 3. k = 4 is a choice, not a discovery

**Correction to the requested framing.** The request said "k = 4 justified by gap/silhouette". The recomputed numbers say otherwise, so this file does not use that wording.

| k | Silhouette | Gap (column-permutation reference) | Validate ARI (audit) | Validate ARI null p95 |
|---|---|---|---|---|
| 2 | **0.342** (max) | 0.428 | **0.954** | 0.624 |
| 3 | 0.288 | 0.623 | 0.836 | 0.460 |
| 4 | 0.231 | 0.720 | 0.898 | 0.468 |
| 5 | 0.210 | 0.782 | 0.894 | 0.430 |
| 6 | 0.176 | 0.828 | 0.769 | 0.423 |
| 7 | 0.169 | 0.867 | 0.787 | 0.387 |
| 8 | 0.168 | 0.901 | 0.861 | 0.374 |

- **Silhouette** picks k = 2. The repo's candidate list starts at 3, so k = 2 was never considered.
- **Gap statistic** keeps rising up to k = 8 for both reference distributions, so the Tibshirani rule picks no k in 2..8.
- **Validate ARI** beats its null for every k. It cannot single out a k.
- The repo chose k = 4 through a stability rule with a 0.02 tie tolerance plus silhouette. In its own table, k = 5 had the highest validate ARI (0.909).

**What we say instead.** "We use k = 4 because it is the smallest k that separates the AM-arrival and PM-arrival ends of the low-rental stations, and because it is stable on held-out months (ARI 0.94, far above the null). Silhouette prefers k = 2 and the gap statistic does not settle on a k, so the exact number of types is a modelling choice. We report results for k = 2 and k = 4."

## 4. Labels are descriptive, not claims

| Repo label | What it actually means | Use this wording |
|---|---|---|
| office | low rental share, arrivals peak in the AM | "AM-arrival stations" |
| residential | low rental share, arrivals peak in the PM | "PM-arrival stations" |
| residential (two-way) | medium rental share, weak peaks | "balanced stations" |
| transit hub | high rental share (bikes leave from here) | "rental-heavy stations (mostly at MRT exits)" |

- **Not tested:** whether "AM-arrival" stations are workplaces, or "PM-arrival" stations are homes. Testing that needs external data, such as the zoning test pre-registered in `05_h2_preregistration.md`.
- **Never say:** "we discovered office and residential stations". Say "we found stable rental-heavy vs return-heavy types, and among return-heavy stations an AM- vs PM-arrival split".
- The labels can stay in the code (`label_types` in `station_types.py`), but slides and the report use the descriptive names above, or both.

## 5. Known weaknesses to state in the report

- **H1-3:** the pre-registered pass bars are uninformative. "ARI ≥ 0.5" lies inside the null range (null maxima 0.42–0.66), and persistence 0.902 equals the maximum of the null (0.902; p95 0.894). Report ARI against the null instead.
- **H1-6:** results depend on the eligibility threshold. Test ARI is 0.70 / 0.89 / 0.94 / 0.75 / 0.90 at N = 0 / 50 / 100 / 200 / 500 trip ends per month. Keep N = 100 as pre-registered and show the sweep.
- **H1-7:** Ward vs k-means at k = 4 give ARI 0.57. The exact borders between types depend on the method; the axis does not.
- The data covers MRT/bus-to-bike transfers only, so "rental-heavy" partly reflects how the dataset was built.

## 6. Changes this implies (none applied yet; see the plan)

1. `station_types.py`: add a null reference (hour-shuffle and multinomial) and report the null's ARI and silhouette next to the real values (plan D5).
2. Add k = 2 to `k_candidates` and report the k table as above (plan D5).
3. Report text and slides: use the descriptive names (§4) and the "choice, not a discovery" sentence (§3).
4. Report the rental-share axis and the η² explicitly. That is the main finding of H1, not a weakness to hide.
