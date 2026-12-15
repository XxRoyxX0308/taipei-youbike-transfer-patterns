# Land-use labels for a fair H2 test

Research only, 2026-12-15. No trip data was read and no H2 effect was computed.

## Summary

- The city's zoning map works as a label source. All 1,826 Taipei City stations are labelled: **474 work/school, 526 residential, 826 mixed**. Before amendment A19 (the Dunhua corridor zones moved to commercial after the §11 review) they were 459, 526 and 841.
- The pre-registered 150 m radius, 40% thresholds and pass rule are unchanged. `preregistration_v2_DRAFT.md` adds your shuffled-label test on top.
- **The zoning is newer than we thought:** April 2026, not January 2025. I found no 2023 version to download.

**Next step:** the zoning table (§11 of the draft) was reviewed on 15 December 2026, with one change (A19). Sebastian then commits the pre-registration.

## 1. What the existing pre-registration fixes

Source: `git show origin/audit/review-v2:audit/05_h2_preregistration.md`.

| Item | Rule |
|---|---|
| Data | Taipei zoning map, data.gov.tw 156197. Detailed plan first, main plan as fallback |
| Radius | 150 m, with 300 m as a secondary check |
| Labels | Work/school if commercial + educational land is at least 40% of the buffer and more than residential. Residential if at least 40% and more than commercial + educational. Otherwise mixed |
| Measures | Morning minus evening share of trips ending at work/school stations; evening minus morning share for residential |
| Null | 2,000 random station sets matched on trip volume |
| Pass rule | Holm-adjusted p ≤ 0.05, 95% interval excluding 0, and an effect of at least 2 points. H2 is supported only if both halves pass |
| Split | Workdays in Oct–Dec 2023, run once |

## 2. Data sources

Full list in `datasets.csv`.

| Source | Status | Use |
|---|---|---|
| [Zoning map, April 2026](https://data.gov.tw/dataset/156197) | **AVAILABLE** | Used. Both files downloaded and opened |
| Zoning map, 2023 | **NOT_FOUND** | - |
| National land-use survey, [map images](https://wmts.nlsc.gov.tw/wmts?SERVICE=WMTS&REQUEST=GetCapabilities) | **PARTIAL** | Pictures only, though one layer is for 2023 |
| National land-use survey, vector data | **NOT_FOUND** as open data | A [paid product](https://law.moj.gov.tw/LawClass/LawAll.aspx?pcode=D0060114). Schools can get half price for unfunded research |
| School locations | Not pursued, as you asked | School land comes from the zoning map |

**Date mismatch.** The city replaces the file in place, so older editions disappear. The portal text still says January 2025, but the files are marked `截至1150401` (1 April 2026). Our trips are from 2023, so any rezoning in between is a limitation. City totals suggest it is small: between [June 2024](https://udd.gov.taipei/assets/jMu1Lek31VMkunUfcrPxJp/attachs/%E8%87%BA%E5%8C%97%E5%B8%82%E9%83%BD%E5%B8%82%E8%A8%88%E7%95%AB%E5%9C%9F%E5%9C%B0%E4%BD%BF%E7%94%A8%E5%88%86%E5%8D%80%E9%9D%A2%E7%A9%8D.pdf) and the [latest table](https://data.gov.tw/dataset/135467), residential land changed by -1.3%, commercial by -1.1% and industrial by -0.5%. I could not check 2023 itself, or changes near single stations.

**Coordinate system.** The files do not declare one. I tested them with 27 city rain gauges located in schools: 23 land inside a school zone under TWD97 and only 2 under the older TWD67. You approved treating them as TWD97.

**Blank streets.** 53% of stations fall outside every zone, because docks stand at the kerb and streets are not mapped. Every station is within 38 m of a zone and every 150 m buffer touches one. You approved checking buffers instead of points.

## 3. How stations are labelled

`zoning_code_table.csv` gives every zoning code a category. I wrote it from zone names before joining any station.

- **Work/school:** commercial, school and industrial zones. You added industrial land because the Neihu and Nangang tech parks are offices on industrial-zoned land.
- **School land** means every school zone. The code literally called 學校用地 covers only 23 ha, because most schools are filed under 國小用地, 國中用地, 大專用地 and similar.
- **Thresholds** are the pre-registered ones. They do not use trip data. 40% of a buffer is a large share when streets and other unzoned land already take a median of 24%.

Judgement calls for the teammate to check:

| Zone | My choice | Why it matters |
|---|---|---|
| Government land (機關用地, 行政區) | Other | v1 puts public facilities there, though they are workplaces. The Taipei City Hall station comes out mixed. Decided: it stays "other", with a sensitivity analysis that counts it as work/school |
| Dunhua corridor special zones (敦化南北路特定專用區) | Other at first. Commercial after the review (A19) | The name does not say what the land is for. The zone's control points default to 第三種商業區 rules |
| Business and office zones (特定業務區, 業務設施區, 辦公服務區) | Commercial | v1 says only "special commercial zones" |
| Mixed residential-commercial (住商混合區) | Other | It belongs to neither side |

## 4. Result: label counts

| Radius | Work/school | Residential | Mixed | Same label as 150 m |
|---|---|---|---|---|
| **150 m (primary)** | **474** | **526** | **826** | - |
| 200 m | 448 | 530 | 848 | 88.8% |
| 300 m | 368 | 482 | 976 | 75.0% |
| 500 m | 296 | 350 | 1,180 | 62.4% |

- **Industrial land matters.** Without it, work/school would have 375 stations instead of 474. All 99 of the added stations were mixed before.
- **NTU's main campus is heavily represented.** 64 of the 474 work/school stations (13.5%) are in the feed's NTU district, and 59 (12%) are inside the main campus zone itself. A sensitivity analysis leaves out those 59.
- **Government land matters too.** Counting it as work/school would give 547 work/school, 525 residential and 754 mixed stations.
- **Some labels are close calls.** 143 stations are within 3 points of the residential threshold, and 128 within 3 points of the work/school one.
- **Checks passed.** On a map, zones line up with the street grid, and the Neihu tech park, the Zhongshan and Wanhua commercial areas and NTU all show up as work/school.

## Files

- `preregistration_v2_DRAFT.md`: for your approval
- `station_landuse_labels.csv`: map-ready, with labels and land shares at all four radii
- `zoning_code_table.csv`: the category of every zoning code
- `datasets.csv`: all sources checked
- `process_note.md`: the H2 history for the final report
- `00_download_zoning.sh` and `01_` to `03_*.py`: scripts
