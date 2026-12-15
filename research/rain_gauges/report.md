# Can H3 use the nearest rain gauge instead of one citywide gauge?

Research only, 2026-12-15. No rental data was read, and H3 and the pipeline are unchanged.

## Recommendation: GO WITH CONDITIONS

The data is good enough. CODiS has all 8,760 hourly records for 2023 at 17 gauges in or near Taipei, the worst of them 4.5% missing. Thirteen of these gauges become the nearest one for our 1,222 typed stations, and the median distance to a gauge falls from 4.6 km to 1.7 km.

It would also change something real. Outside the gauge's own area, 466920 recorded rain in only 25% to 86% of the hours when the local gauge did (Oct–Dec, service hours). It misses most of the rain in Nangang (25%) and Wenshan (41%).

**Update, 2026-12-15:** these conditions are now decided in `analysis_plan_nearest_gauge.md`. The analysis is exploratory and has not been run.

Conditions, in order of importance:

1. **Keep the current H3 as the main result.** Its test split has already been seen. Report nearest-gauge H3 as an added analysis, with its rules written down before any rentals are read.
2. **Fix the trace problem first.** Only the three manned gauges report trace rain. At 466920, ignoring trace would raise the "dry" service hours in Oct–Dec from 1,193 to 1,498. Automatic gauges will therefore count some drizzle hours as dry, which probably makes the rain effect look smaller. Use one dry rule for every gauge, and run 466920 both ways to measure the difference.
3. **Resample whole days for the whole city.** Nearby gauges record the same storms, so 13 areas are not 13 independent samples.
4. **Pool the areas for the verdict.** Single areas have only 16 to 42 rainy days. Treat per-area numbers as descriptive.
5. **Do not report C0A980 (社子) alone.** Only 4 stations use it. Pool it or merge it with a neighbour.

## 1. Which gauges exist?

**AVAILABLE.** `gauges.csv` lists 39 CWA gauges with ID, name, district, coordinates, type and active period: 33 in Taipei City and 6 in New Taipei within 2 km of a Taipei City YouBike station.

| Group | Count | 2023 hourly data on CODiS |
|---|---|---|
| Open throughout 2023, in Taipei City | 15 | AVAILABLE |
| Open throughout 2023, New Taipei within 2 km (C0AH10 永和, C0AI30 三重) | 2 | AVAILABLE |
| Closed before 2023 | 14 | Not applicable |
| Opened in 2026 (C2AA10) | 1 | Not applicable |
| In today's CWA feeds but not on the CODiS list (A0A010, A0A460, CAA010, CAA020, CAA040, CAA090, CAAH60) | 7 | NOT_FOUND |

- For those last seven, the active period is **NOT_DETERMINABLE** from the sources I opened. All seven returned 0 records on CODiS for October 2023 under all four station types I tried.
- CODiS and the CWA station table sometimes disagree on start dates by a few months. `gauges.csv` keeps both.
- Districts come from the live CWA feeds. For closed gauges they are read from the address in the CWA table.
- `gauges_other_agencies.csv` lists 52 more gauges run by the city, the Water Resources Agency and others.

Sources: [CODiS](https://codis.cwa.gov.tw/StationData) (`POST /api/station_list`), [CWA station table](https://hdps.cwa.gov.tw/static/state.html), datasets [9177](https://data.gov.tw/dataset/9177) and [9176](https://data.gov.tw/dataset/9176), read from CWA's open-data bucket ([O-A0002-001](https://cwaopendata.s3.ap-northeast-1.amazonaws.com/Observation/O-A0002-001.json), [O-A0001-001](https://cwaopendata.s3.ap-northeast-1.amazonaws.com/Observation/O-A0001-001.json), [O-A0003-001](https://cwaopendata.s3.ap-northeast-1.amazonaws.com/Observation/O-A0003-001.json)).

## 2. Can 2023 hourly rain be downloaded?

**AVAILABLE for all 17 gauges.** I downloaded all 12 months for each one, not just a sample.

- **Method:** the same request our pipeline already uses, `POST https://codis.cwa.gov.tw/api/station`, one gauge and month at a time. `stn_type` is `cwb` for 46xxxx, `auto_C0` for C0 and `auto_C1` for C1.
- **Format:** the same JSON as our current files. Rain is in `Precipitation.Accumulation`, in 0.5 mm steps at every gauge.
- **Check:** the new 466920 download matches our processed table in 8,760 of 8,760 hours.

| Code | Meaning | Where it appears in 2023 |
|---|---|---|
| -9.8 | Trace rain | Only 466910, 466920 and 466930 |
| -9.5 | Fault (per the CODiS site code) | Not seen |
| -999.5, -999.6 | No reading. CODiS does not explain them in the code I read, so this meaning is inferred | Automatic gauges, plus one hour at 466910 |

Our parser already treats every negative value except -9.8 as missing, so it would handle these codes.

Sources: [CODiS](https://codis.cwa.gov.tw/StationData) and its [site code](https://codis.cwa.gov.tw/Common/global.js), which labels -9.8 and -9.5.

## 3. How complete is 2023?

**AVAILABLE.** All 17 gauges pass the proposed bar of at least 95% valid hours in both the year and Oct–Dec.

| Gauge | Missing, 2023 | Missing, Oct–Dec |
|---|---|---|
| C0A9F0 內湖 | 396 h (4.52%) | 32 h (1.45%) |
| C0AH10 永和 | 344 h (3.93%) | 86 h (3.89%) |
| C0AC40 大屯山 | 192 h (2.19%) | 32 h (1.45%) |
| C0AC70 信義 | 117 h (1.34%) | 32 h (1.45%) |
| C0AH40 平等 | 21 h (0.24%) | 0 |
| C0AH70 松山 | 15 h (0.17%) | 0 |
| C1AI50 國三N016K | 6 h (0.07%) | 2 h (0.09%) |
| 466910 鞍部, C0A770 科教館 | 1 h each | 1 h each |
| The other 8, including 466920 | 0 | 0 |

The gaps at C0AH10 are scattered over about half the days of the year. Each missing hour also rules out the next two as "dry", so it loses more control hours than 3.9% suggests.

I also checked that the readings are believable:
- **Clock:** every lowland gauge lines up best with its neighbours at zero hours' offset.
- **Independent data:** CODiS daily totals agree with Taipei City's own gauges. At the three sites within 100 m of each other, r is 0.98 to 1.00.
- **Weakest match:** C1AI50, beside Freeway 3, against a city gauge 0.6 km away (r = 0.81). Their totals are close (2,035 and 2,180 mm), so Nangang really is wetter, but hourly timing there is less certain.

Sources: the CODiS files above, and the [city's daily archive](https://data.gov.tw/dataset/160487). Scripts: `03_analyse.py`, `04_quality_checks.py`, `05_city_daily_crosscheck.py`.

## 4. Nearest gauge for each station

**AVAILABLE.** `station_to_gauge.csv` covers all 1,222 typed stations: 1,197 in Taipei City and 25 in New Taipei.

| | Median | 90th percentile | Max |
|---|---|---|---|
| Nearest gauge | 1.72 km | 2.98 km | 6.13 km |
| 466920 only (today) | 4.56 km | 9.41 km | 16.23 km |

- 117 stations are still more than 3 km from a gauge, and one is more than 5 km away.
- No station is assigned to the four mountain gauges (466910, 466930, C0AC40, C0AH40), so mountain rain does not leak into the city.

## 5. Are there enough rainy hours in Oct–Dec?

**AVAILABLE: yes for pooled analysis, thin for single areas.** These counts use H3's own rules (at least 0.5 mm, 06:00 to 24:00, at least 3 matched dry hours). The method returns exactly 96 for 466920, as in our current result.

| Gauge | Stations | Rainy hours | Rainy days | Also rainy at 466920 |
|---|---|---|---|---|
| C0AC70 信義 | 216 | 137 | 34 | 55% |
| 466920 臺北 | 189 | 96 | 21 | 100% |
| C0AH70 松山 | 179 | 115 | 26 | 68% |
| C0A9F0 內湖 | 137 | 107 | 27 | 61% |
| C0AH10 永和 | 105 | 112 | 26 | 69% |
| C0A770 科教館 | 87 | 70 | 19 | 74% |
| C0AI30 三重 | 71 | 69 | 18 | 86% |
| C1AI50 國三N016K | 66 | 290 | 42 | 25% |
| C0AC80 文山 | 64 | 183 | 38 | 41% |
| C0AI40 石牌 | 52 | 69 | 16 | 75% |
| C0A9C0 天母 | 29 | 80 | 17 | 69% |
| C1AC50 關渡 | 23 | 84 | 17 | 70% |
| C0A980 社子 | 4 | 80 | 19 | 64% |

No area falls below the proposed flag of 30 rainy hours or 10 rainy days. That flag is my own choice, not a power calculation. Days matter more than hours here, because H3 resamples days: areas with 16 to 19 rainy days should expect wide intervals.

## 6. Taipei City's own gauges

| What | Status | Evidence |
|---|---|---|
| Locations | **AVAILABLE** | [143890](https://data.gov.tw/dataset/143890): a CSV of IDs, names and coordinates, with no rain values |
| Daily totals for 2023 | **AVAILABLE** | [160487](https://data.gov.tw/dataset/160487): 35 gauges have 2023 rows. H3 needs hours, so this only helps as a check |
| Real-time readings | **PARTIAL** | [Listed on data.taipei](https://data.taipei/dataset/detail?id=6f03a0b8-7b98-4eea-8bb9-ba6bfcdc2b8b) as current-day totals. The service did not answer when I called it |
| Hourly history for 2023 | **NOT_FOUND** | Not in any dataset I opened |
| Hourly history on the Civil IoT archive | **NOT_DETERMINABLE** | `history.colife.org.tw` and `ci.taiwan.gov.tw` have expired security certificates, and I did not bypass them |

If we want the city's denser network, the next step is to ask the Hydraulic Engineering Office for 2023 hourly data. Its contact details are on the 160487 page.

## Files

- `analysis_plan_nearest_gauge.md`: rules for the exploratory analysis, not run
- `gauges.csv`, `gauges_other_agencies.csv`: gauge lists
- `station_to_gauge.csv`: station ID, nearest gauge ID, distance in km
- `gauge_summary.csv`: every per-gauge number above
- `codis_hourly_precip_2023.csv`: hourly rain for the 17 gauges, as published
- `01_` to `05_*.py`: download and analysis scripts
