# Demo scripts (Dec 14)

Both scripts read the pipeline's processed data, so run `ybp run` (or `ybp organize` and
`ybp analyze`) first. Neither one needs internet.

| Script | What it shows | Runtime on the audit machine (20 cores, Windows 11, Java 25) |
|---|---|---|
| `python demo/mapreduce_demo.py` | The pipeline's own RDD MapReduce (`map_all_jobs` → `reduceByKey`) on **one month**, then the same 4 aggregates with DataFrame `groupBy`, compared key by key. Prints `RESULT: 0 mismatched keys` | 58.7 s total with the defaults (`local[4]`, 8 partitions); 48.4 s with `--cores 8`. RDD 26.2 s vs DataFrame 6.3 s |
| `python demo/offline_map.py` | `demo/out/offline_map.html`: station types (descriptive names, `audit/06_h1_reframe.md`) and the top 50 corridors, as one self-contained file with no external references. Scroll to zoom, drag to pan, hover for details | 0.4–2.0 s to build; 251 KiB |

Options: `--month 2023-10` (MapReduce demo), `--top 100` (number of corridors on the map).

Rehearse with Wi-Fi off. The folium maps in `reports/maps/` need internet to load Leaflet
and the basemap tiles. This offline map draws all stations as grey dots instead of a basemap.
