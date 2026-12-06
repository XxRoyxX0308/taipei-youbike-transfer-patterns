# C7 - Offline demo rehearsal (owner: 謝尚諳, est. 2 h, ★ Dec 14)

## Goal
The live demo runs with Wi-Fi off, in under 2 minutes per script, on the machine used for the presentation.

## Files
None to change. Uses `demo/mapreduce_demo.py`, `demo/offline_map.py` and `demo/README.md` (on branch `audit/review-v2`; they reach `main` when that branch is merged).

## Steps
1. On the demo laptop, run `ybp run` once, about 40 minutes. The scripts need `data/processed/` and `reports/tables/`.
2. Turn Wi-Fi off.
3. Run `python demo/mapreduce_demo.py` and time it end to end.
4. Run `python demo/offline_map.py`, then open `demo/out/offline_map.html`. Test hover, zoom, pan and the layer toggles.
5. Rehearse the talking points:
   - the RDD path is the course's MapReduce (`map_all_jobs` → `reduceByKey`);
   - DataFrame `groupBy` gives identical results, faster;
   - why it is faster: no Python call per row.

## Acceptance test, with values to match
- **MapReduce demo.**
  - It prints `RESULT: 0 mismatched keys` and exits 0.
  - January has 593,490 trips; per-job keys are 663 / 368,676 / 140,286 / 90,882.
  - These counts were checked independently with pandas (`audit/08_verification_g.md` §1).
- **Full-year equivalence.** For reference, the full year has 0 mismatched keys in every job: `audit/recomputed/r_spark.json` → `comparisons.*.rdd_vs_df.mismatched_keys`.
- **Runtime.** It must stay under 2 minutes. The audit machine measured 41.5–59.8 s (verifiers G and H).
- **Offline map.** It shows 1,222 typed stations and 50 corridors, and makes no network request (checked by verifier G with headless Chrome and the network cut off).

## Pitfalls
- **Cold start.** The first Spark start is slow: 28 s on a cold machine (*measured by the author only; C7 rehearsal must re-measure*). Run the demo once before presenting.
- **Do not raise cores to `local[*]`.** On Windows that starts one Python worker per core; 48 shuffle partitions took 134 s (*measured by the author only; C7 rehearsal must re-measure*). Use the defaults (`--cores 4 --partitions 8`), or `--cores 8` if the laptop has them.
- **Java.** If Java is missing or older than 17, Spark does not start. Check `java -version` beforehand.
- **Use the offline map.** The folium maps in `reports/maps/` need internet. Present the offline map.
