# C13a - Distance to the nearest MRT exit, as a station attribute (owner: 鄞永力, est. 5 h, Jan 8)

## Goal
H1's types mostly follow one axis: the share of a station's trip ends that are rentals. The audit reads that axis as "closeness to an MRT exit", but it only has station **names** (`tag_mrt`) to support it. This task adds the real distance, so 魏提安 can test that reading in H1. The H1 analysis itself is not part of this task.

## Files
- `src/youbike_patterns/collect/` (new collector, or extend an existing one);
- `src/youbike_patterns/organize/stations.py`: add a `dist_mrt_exit_m` column;
- `configs/pipeline.toml`: a new table, e.g. `[sources.mrt_exits]`.

## Steps
1. **Find a source.** Look for an open dataset of Taipei MRT station **exit** coordinates (e.g. on data.gov.tw or data.taipei). **Open the dataset page and the file, and check that it has exit-level coordinates, its licence and its date, before using it.** Do not guess URLs. If no exit-level data exists, station-level coordinates are a weaker fallback: say so in the docs. If neither exists, stop and tell the team.
2. **Compute the distance.** For each YouBike station, compute the haversine distance in metres to the nearest exit. Reuse `haversine_km` from `analysis/corridors.py`; do not write a second one.
3. **Record provenance.** Add the source to the manifest through `ybp collect`.

## Acceptance test
- **Coverage.** `data/processed/stations.parquet` has `dist_mrt_exit_m` for every station with coordinates.
- **Distribution.** Its median and 90th percentile are reported in the cleansing or organizing log.
- **Sanity check.** Stations whose names contain 捷運 (`tag_mrt`) should mostly be within about 200 m. Report the share rather than forcing it.

## Values for 魏提安's later check (not for this task to match)
- **η².** `audit/recomputed/r_cluster.json` → `confounds.eta2_depshare_by_cluster` = 0.868, the share of between-cluster variance explained by rental share.
- **Mean rental share per cluster.** `confounds.cluster_mean_depshare`: 0.090 / 0.342 / 0.184 / 0.771.

## Pitfalls
- **Scope.** This task adds data only. Do not run or change the clustering.
- **Coordinate systems.** The dataset may be in TWD97 (EPSG:3826), not WGS84. Convert before computing distances, and check a few known stations by hand.
- **Shared files.** `pipeline.toml` is also edited by C2, C3, C4, C6 and C12. Add only your new table, and rebase on `main` before the PR.
