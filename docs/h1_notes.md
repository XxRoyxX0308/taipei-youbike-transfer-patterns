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
