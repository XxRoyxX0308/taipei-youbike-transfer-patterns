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
