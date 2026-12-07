# C12 - Station list from 2023 (owner: 鄞永力, est. 5 h, Jan 8)

## Goal
Match station names against a station list from **2023**, the same year as the trips, instead of the live 2026 feed. That makes the matching reproducible: the manifest hash stays the same across runs (finding NAME-4). The live feed becomes the fallback.

## Files
- `src/youbike_patterns/collect/stations.py`;
- `src/youbike_patterns/cleanse/stations.py`: parsing only, if the 2023 schema differs;
- `configs/pipeline.toml`: only `[sources.stations]`;
- `data/manifest.json`: written by `ybp collect`, never by hand.

## Steps
1. **Find a real capture.** Look for an Internet Archive (Wayback Machine) capture of the Taipei YouBike 2.0 immediate-status JSON from around October 2023. **Open the capture URL and check it returns JSON with station names and coordinates before you write it into the config.** Do not guess or construct a URL. If no capture exists, stop and tell the team; keep the live feed.
2. **New Taipei.** Do the same for the New Taipei list, or keep its live feed and document that.
3. **Download order.** Collect the snapshot first; fall back to the live feed only if it fails. Record which one was used in the manifest.
4. **Re-run and compare.** Re-run `ybp cleanse` and compare the match rates with today's.

## Acceptance test
- **Stable hash.** Two `ybp collect --source stations` runs on different days give the **same hash** for the snapshot.
- **Match rates reported.** `cleansing_report.json` gives the trip-end and both-ends match rates against the 2023 list.

## Values to compare (not to force)
- **Pipeline's current rates:** trip ends 99.13% and both ends 98.28%. Unmatched trips: `audit/recomputed/r_data.json` → `processed_trips.either_id_null` = 127,383.
- **Expected direction:** a 2023 list should match **more** 2023 names. If it matches fewer, check the parsing before believing it.
- **Stations to check by hand** (finding NAME-2/4): 安強公園 and 南京林森路口(東南側).

## Pitfalls
- **Different schema.** The 2023 JSON may differ from today's (field names, coordinate keys). Adapt `cleanse/stations.py` parsing in a backward-compatible way.
- **Robots and rate limits.** Respect the Internet Archive's robots rules and rate limits. One download is enough.
- **Shared files.** `pipeline.toml` is also edited by C2, C3, C4, C6 and C13a. Keep your diff inside `[sources.stations]` and rebase on `main` before the PR.
