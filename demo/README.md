# Demo (Dec 14)

`python demo/mapreduce_demo.py [--month 2023-10]` runs the pipeline's own RDD MapReduce on
one month, then the same aggregates with DataFrame `groupBy`, and compares them key by
key. It prints `RESULT: 0 mismatched keys` (about 1-2 min). Run `ybp run` first; no
internet needed. Maps of station types and corridors are in `reports/figures/`.
