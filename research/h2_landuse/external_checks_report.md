# External checks on the H2 land-use labels

**Status: DRAFT, validation only.** Written 2026-12-15. Updated the same day after amendment A19, which moved the three Dunhua corridor codes from other to commercial on the zoning regulation. Part B was rerun with the new labels, and the results before A19 are kept next to them. No trip data was read. H2 and the nearest-gauge H3 were not run. Nothing here labels a station or changes a label rule.

| Part | Check | Status |
|---|---|---|
| B | District telecom day/night population against the zoning labels | Done. Agreement is weak and not significant |
| A | OpenStreetMap labels as of 2023-07-01 | NOT_DETERMINABLE. Not run. Future work |

## Part B: telecom day and night population

### Datasets

| Item | Source | Status |
|---|---|---|
| District day population, November 2020 | data.gov.tw [162907](https://data.gov.tw/dataset/162907), 全國各鄉鎮市區電信信令人口統計資料日間活動人口, 內政部統計處. Licence: Open Government Data License v1.0. Free | AVAILABLE |
| District night population, November 2020 | data.gov.tw [162908](https://data.gov.tw/dataset/162908), 全國各鄉鎮市區電信信令人口統計資料夜間停留人口. Same publisher and licence | AVAILABLE |
| District data, November 2023 | SEGIS, [112年11月行政區電信信令人口統計資料_鄉鎮市區](https://segis.moi.gov.tw/STATCloud/QueryInterfaceView?COL=zVTg8Fn91RUFg2R9uBdHTA%3D%3D). Listed as public, no application needed, CSV and SHP | PARTIAL: listed, but not downloadable by script |
| District figures, November 2023 | Taipei City 主計處, 市政統計週報 [No. 1308](https://www-ws.gov.taipei/001/Upload/367/relfile/46908/9308177/ca76a58f-00a7-40f5-9dfb-3d225048b036.pdf). Cites MOI as its source. Rounded to 1,000 people | AVAILABLE (used for 2023) |
| County level only | data.gov.tw [160179](https://data.gov.tw/dataset/160179) (night) and [160180](https://data.gov.tw/dataset/160180) (day) | Opened, not used: county level |
| 21 sample villages | data.gov.tw [166178](https://data.gov.tw/dataset/166178), 選定21村里樣本結果 | Opened, not used: a sample, not all districts |
| District boundaries | data.gov.tw [7441](https://data.gov.tw/dataset/7441), 鄉鎮市區界線(TWD97經緯度), NLSC, file TOWN_MOI_1140318 | AVAILABLE |

**Fields used.**
- 162907: COUNTY, TOWN and DAY_WORK (weekday daytime total). The file also splits the weekday into 7:00~13:00 and 13:00~19:00 and has weekend columns, which were not used.
- 162908: 縣市名稱, 鄉鎮市區名稱 and 平日夜間停留人數_統計 (weekday night).
- Weekly report 1308: weekday night and weekday day population for the 12 districts, in units of 10,000 people. The figures were typed by hand into `external_data/taipei_weekly_1308_telecom_2023-11.csv`.

**Months.** data.gov.tw has only 109Y11M (November 2020) for districts. The month closest to 2023 that could be used is November 2023, from weekly report 1308. Both months are reported.

**Checks on the inputs.**
- 162907 has two CSV files that disagree. The first sums Taipei to 3,426,708. The second sums to 3,508,242, which matches MOI's published total of 3,508,241. The second file was used. Why the two differ is NOT_DETERMINABLE.
- The 162908 night total for Taipei is 2,789,957. MOI's summary gives 2,789,958.
- For the typed 2023 values, day minus resident population matches the difference bars printed in report 1308 for all 12 districts. The night figures sum to 261.1 (×10,000).
- The SEGIS CSV button needs a request code (請求碼) that only its web page creates. Its open JSON service returned 0 rows. A third-party mirror is behind an anti-bot page, which was not bypassed. Anyone with a browser can download the official CSV and replace the typed numbers.

### Definitions

From MOI's 電信信令人口統計編製摘要說明, section 6(二) ([PDF](https://ws.moi.gov.tw/Download.ashx?u=LzAwMS9VcGxvYWQvNDAwL3JlbGZpbGUvOTAwOS8yMjA5NDAvMjZhODViZTktNjA4ZC00Yjk3LTg1NTYtNjlmMmQ4MGNjY2ZiLnBkZg%3D%3D&n=MTEwMDcwOOmZhOS7tiDpm7vkv6Hkv6Hku6Tkurrlj6PntbHoqIjnt6joo73mkZjopoHoqqrmmI4ucGRm)), which describes the November 2020 edition:

- Daytime population: people whose most frequent location between 07:00 and 19:00 is in the area.
- Night population: people whose most frequent location between 19:00 and 07:00 is in the area.
- Weekday: the 21 working days of the month. Holiday: the 9 other days.

Report 1308 uses the same idea (最常出現之點位) but does not print the hours. We assume the 2023 edition uses the same hours.

### Paid data

Village (村里) and smallest statistical area (最小統計區) data are paid. The fee is NT$2,000 per unit for a natural person (NT$500 service plus NT$1,500 royalty) and NT$9,500 per unit for a legal person. Source: [內政部電信信令人口統計資料收費標準](https://law.moj.gov.tw/LawClass/LawAll.aspx?pcode=D0010123), Article 2, amended 2022-07-27. MOI's summary, section 8, says county and district data are free on SEGIS. So only district data was used.

### District fixes

Stations were matched to official districts with the NLSC boundaries, not with the district in `stations.parquet`.

- 65 stations are listed under "臺大公館校區", which is not a district. 59 fall in 大安區 and 6 in 中正區.
- 11 more stations move district. For example, 3 move from 大同區 to 中山區.
- No station falls outside a district.

The result is in `station_official_district.csv`.

### District table

Shares are the share of each district's stations with that label at 150 m, after A19. A19 changed only 松山 (work/school 0.0648 before) and 大安 (0.4659 before); with government as work, 0.0741 and 0.4839 before. Ratio is weekday day population divided by weekday night population. Full columns, with both label sets and both months, are in `telecom_district_check.csv`.

| District | Stations | Work/school share | Residential share | Work/school share, government as work | Ratio 2023-11 | Ratio 2020-11 |
|---|---:|---:|---:|---:|---:|---:|
| 中正 | 143 | 0.1888 | 0.2448 | 0.3497 | 1.7222 | 1.8170 |
| 中山 | 214 | 0.2757 | 0.1682 | 0.3084 | 1.4573 | 1.5023 |
| 松山 | 108 | 0.1389 | 0.3981 | 0.1481 | 1.4378 | 1.4302 |
| 大安 | 279 | 0.4910 | 0.1685 | 0.5054 | 1.4320 | 1.4236 |
| 南港 | 123 | 0.3171 | 0.1707 | 0.4390 | 1.3983 | 1.3741 |
| 信義 | 130 | 0.1923 | 0.4385 | 0.2231 | 1.3739 | 1.3901 |
| 內湖 | 228 | 0.2939 | 0.3596 | 0.3202 | 1.3657 | 1.3267 |
| 大同 | 82 | 0.3902 | 0.1707 | 0.3902 | 1.1570 | 1.1691 |
| 北投 | 134 | 0.1418 | 0.3284 | 0.1493 | 1.0043 | 1.0020 |
| 士林 | 158 | 0.1139 | 0.3481 | 0.1456 | 0.9922 | 0.9807 |
| 萬華 | 100 | 0.2100 | 0.3200 | 0.2400 | 0.8629 | 0.8731 |
| 文山 | 127 | 0.1181 | 0.4724 | 0.1496 | 0.8354 | 0.8247 |

With government land as work/school, the residential shares are the same except 文山 (0.4646).

### Correlations

Spearman rho between the district day/night ratio and each station share, n = 12 districts. The p-value is two-sided, from 100,000 shuffles with seed 20261206. Source: `telecom_district_correlations.csv`.

| Labels | Month | Share | rho after A19 | p after A19 | rho before A19 | p before A19 |
|---|---|---|---:|---:|---:|---:|
| Primary | 2023-11 | Work/school | 0.315 | 0.32 | 0.203 | 0.53 |
| Primary | 2023-11 | Residential | -0.459 | 0.13 | -0.459 | 0.13 |
| Primary | 2020-11 | Work/school | 0.287 | 0.37 | 0.175 | 0.59 |
| Primary | 2020-11 | Residential | -0.406 | 0.19 | -0.406 | 0.19 |
| Government as work (A8) | 2023-11 | Work/school | 0.406 | 0.19 | 0.357 | 0.25 |
| Government as work (A8) | 2023-11 | Residential | -0.459 | 0.14 | -0.459 | 0.14 |
| Government as work (A8) | 2020-11 | Work/school | 0.364 | 0.25 | 0.315 | 0.32 |
| Government as work (A8) | 2020-11 | Residential | -0.406 | 0.19 | -0.406 | 0.19 |

The CSV holds the values after A19. The values before A19 come from the first run of the same script on the earlier labels.

**Reading.**
- All correlations point the expected way. Districts with more work/school stations have higher day/night ratios, and districts with more residential stations have lower ones.
- None is significant, and the agreement is weak.
- After A19 the work/school rho rises from 0.203 to 0.315 (2023-11). It is still not significant. A19 rests on the zoning regulation, not on this result.
- Counting government land as work/school raises the work/school rho to 0.406 (2023-11; 0.357 before A19). This is reporting only. The primary labels do not change.
- This is a coarse check. There are only 12 districts. District population counts everyone in the district, while the labels describe 150 m around each dock. Telecom data counts phones, not land use.

**Two districts that stand out.**
- 中正區 has the highest ratio (1.72) but only 19% work/school stations. Government land is "other" in the primary labels (A8). With government land as work/school, its share rises to 35%.
- 松山區 has a ratio of 1.44 but had only 6.5% work/school stations. The 敦化南北路特定專用區 zones along the Dunhua corridor were classed "other" in §11 of the pre-registration draft. The §11 review moved them to commercial (A19), on the zone's control points, which default to 第三種商業區 rules. 松山區 now has 13.9% work/school stations.

These two points were flagged for the review of the code table. Government land stays other (A8 sensitivity only). The Dunhua change was decided on the regulation, not on the correlation.

## Part A: OpenStreetMap labels, NOT_DETERMINABLE

Part A was stopped on 2026-12-15. No coverage gate was computed, no OSM label was made, and no S-OSM amendment was added. It is future work.

**Reasons.**
1. **ohsome is not usable.** The ohsome v1 API now redirects to the [v2 migration guide](https://docs.ohsome.org/ohsome-api/v2/migration_guide.html), which says v1 was shut down on 30 November 2026. v2 needs an account API key. No account was created.
2. **Public Overpass failed.** Overpass "attic" queries with `[date:"2023-07-01T00:00:00Z"]` were tried at `https://overpass-api.de/api/interpreter`. 1 of 9 areas downloaded (12,114 elements). The others kept failing with 502 and 504 errors. Other public Overpass servers gave runtime errors or 504.
3. **The download stopped for low memory.** A retry with smaller tiles was stopped by Claude Code because the computer was low on memory.
4. **Geofabrik was not used.** Its [Taiwan index](https://download.geofabrik.de/asia/taiwan.html) has dated extracts for 2023-01-01 and 2024-01-01, but none for 2023-07-01. The download ran at about 10 KB/s and was stopped.

**Scripts kept, marked "not run".**
- `05_osm_fetch_overpass.py`: the Overpass fetch. Stopped after 1 of 9 tiles. Its output was not used.
- `06_osm_coverage_gate.py`: the coverage gate. Never run.

The gate they would test, per district: at least 80% of 150 m buffers contain a usable feature, and at least 50% of building footprint area has a usable tag. If it is done later, the OSM labelling rule must be written before the gate is run. Note that the requested "1.5x dominance" differs from the primary zoning rule, which only needs the group to be larger than the other.

**Attribution.** The one downloaded tile is OpenStreetMap data, © OpenStreetMap contributors, ODbL 1.0. It is kept outside the repo and was not used for any result.

## Files

| File | What it is |
|---|---|
| `04_telecom_district_check.py` | Part B script. Run with the NLSC boundary zip as its argument |
| `telecom_district_check.csv` | District table, both label sets and both months |
| `telecom_district_correlations.csv` | The eight correlations above, after A19 |
| `station_official_district.csv` | Station ID, listed district and official district |
| `external_data/` | The two data.gov.tw CSVs, the report 1308 PDF and the typed 2023 figures |
| `05_osm_fetch_overpass.py`, `06_osm_coverage_gate.py` | Part A scripts, not run |

`osm_coverage_by_district.csv`, `station_osm_labels.csv` and `zoning_vs_osm_agreement.csv` were not made, because Part A was not run.
