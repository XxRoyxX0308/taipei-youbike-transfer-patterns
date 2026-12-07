# H1 notes: what changed and why

Owner: 魏提安 (H1). One entry per change to the H1 code, in commit order. Each entry
says what changed, which functions do it, what it shows on the real data, and the
short answer to the question a reviewer is likely to ask.

## Gap statistic in the k table

The k table used to show only silhouette and stability. It did not say whether the
data has a natural number of types. Now `gap_statistic` in `analysis/station_types.py`
computes the gap for every k from 2 to 8. It compares each k-means fit with 10 copies
of the learn profiles in which every feature column is shuffled on its own.
`tibshirani_k` then applies the standard rule: pick the smallest k whose gap is at
least the next k's gap minus its standard error, or none. The values go into
`h1_model_selection.csv` and into a new "Model selection, k = 2..8" table in
`FINDINGS.md`, written by `_model_selection_table` in `reporting.py`. New config keys
are `gap_references = 10` and `null_n_init = 10`.

On the real data, the gap rises from 0.432 (k = 2) to 0.903 (k = 8), and the rule picks
no k.

*Question: "The gap keeps rising, so how many station types are there really?"*
There is no natural k. Most of the structure is one continuous axis, the share of
rentals in a station's trips. k = 4 is a modelling choice that cuts that axis and
splits the low-rental end by AM vs PM arrival, and k = 2 is reported next to it.

## Null reference for test ARI and silhouette

Before this, a test ARI of 0.93 and a silhouette of 0.23 had nothing to compare
against, so "the types are stable" was just an assertion. Now `null_reference` in
`analysis/station_types.py` runs the same learn → test protocol 20 times on two kinds
of data that have no shared structure.

- `hour_shuffle_null` shuffles each station's 72 values, using the same shuffle in
  learn and test. It keeps each station's own values and identity.
- `multinomial_null` gives every station the citywide average profile at its own trip
  volume.

The real values sit next to the null mean, 95th percentile and max in a new "Real vs
null" table (`_null_table` in `reporting.py`). So that the multinomial null goes
through exactly the same per-day and normalising step as real data, `Profiles` now
also keeps the raw `counts` and `days`, and that step moved into
`profiles_from_counts`. A regression check confirmed the refactor changes nothing:
k = 4 learn labels, test labels, test ARI and every share matrix are bit-identical to
main at 626eeba. The pass bars (ARI ≥ 0.5, persistence ≥ 70%) are unchanged. New
config key: `null_replicates = 20`.

On the real data:

- Test ARI 0.929 is 0.49 above the hour-shuffle null max (0.439) and 0.46 above the
  multinomial null max (0.471).
- Silhouette 0.233 is above both null 95th percentiles (0.048 and 0.142).
- Persistence 0.900 is barely above the hour-shuffle 95th percentile (0.889).

*Question: "What does each null keep fixed, and why does persistence not beat the
hour-shuffle null when ARI does?"* The hour-shuffle null keeps each station's own
values across splits, so a station "keeps its type" even with no shared timing.
Persistence therefore measures self-similarity. ARI compares two independent
partitions, so it needs structure shared across stations, which is exactly what the
nulls remove.

## Null column in the minimum-activity table

The minimum-activity table showed test ARI at five thresholds (N = 0, 50, 100, 200, 500
trip ends per month) with nothing to compare it against, and the pre-registered bars
(ARI ≥ 0.5, 70% keep their type) were read as a pass. Now `min_activity_sweep` in
`analysis/station_types.py` runs the multinomial null at each threshold
(`null_reference` with `models=("multinomial",)`). At the main threshold (N = 100) it
reuses the multinomial null from the "Real vs null" table as is, so the report never
shows two null values for the same N and k. The table in `FINDINGS.md` gains "Null
test ARI p95" and "Test ARI > null max". `_criteria_caveat` in `reporting.py` writes,
from these numbers, why passing the bars is not evidence on its own. The test-split
bullet now shows the null 95th percentile and max.

On the real data:

| N | Test ARI | Null ARI p95 | Null ARI max | Real > null max |
|---:|---:|---:|---:|---|
| 0 | 0.702 | 0.943 | 0.945 | no |
| 50 | 0.889 | 0.595 | 0.629 | yes |
| 100 | 0.929 | 0.435 | 0.471 | yes |
| 200 | 0.816 | 0.257 | 0.320 | yes |
| 500 | 0.896 | 0.071 | 0.072 | yes |

At N = 0 the null beats the real data. Without a threshold, stations with a handful of
trips are mostly zeros. k-means then groups stations by how sparse their profile is,
and that follows volume, which stays the same from learn to test. In one null draw at
N = 0, three of the four clusters had median volumes of 22, 6 and 3 trips, with 74–95%
of features at zero. At N = 100 the null clusters do not follow volume (ARI with
volume quartiles 0.04). The null ARI drops as N rises, from 0.945 to 0.072.

*Question: "If every threshold passes, what is the 0.5 bar actually testing?"* On its
own, not much. At N = 0 a no-structure null reaches 0.945, and the hour-shuffle null
keeps 89% of stations in their type. We keep the pre-registered bars for honesty and
judge structure by the margin over the null at the same threshold. That margin is
0.26 to 0.82 for N ≥ 50 and negative at N = 0, which is why the threshold is needed.

## Descriptive type names

The report called the types office, residential and transit hub. Those names claim
what is around a station, but the clustering only sees when trips start and end, and
the test that could back them (land-use zoning) has not been run. Now `describe_types`
in `analysis/station_types.py` names each type from its centroid shares only, in this
order: departures ≥ 65% of trip ends → rental-heavy; departures ≥ 25% → balanced;
workday AM-peak arrivals ≥ 1.25 × PM-peak → AM-arrival; the reverse → PM-arrival;
otherwise mixed. It reuses the thresholds `label_types` already had. `name_types` adds
the result as `type_name` to the type summary, the profile table, the station-type
parquet and the metrics, for k = 4 and k = 2. The report, both H1 figures, the README
and the methodology use `type_name`. The report shows the old names in a "Code labels"
column, with one sentence on what the names do and do not claim. `type_label` keeps
its old values, because the FP-growth rules (`analysis/rules.py`) read it.

On the real data, k = 4 gives AM-arrival (257), balanced (320), PM-arrival (355) and
rental-heavy (290), and k = 2 gives rental-heavy (414) and mixed (808). The rule was
not tuned to get these.

*Question: "If you can't call them offices and homes, what evidence would let you?"*
Labels the clustering never saw. That is the land-use zoning test, pre-registered
before any zoning data was opened. Station-name tags are too sparse for this: the
campus-name effect does not beat random sets of stations of the same size.
