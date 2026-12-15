# H2 pre-registration v2: DRAFT

**Status: DRAFT, NOT APPROVED, NOT RUN.** No trip data was opened and no H2 result was computed for this document. Last updated 2026-12-15.

This draft amends `audit/05_h2_preregistration.md` on branch `audit/review-v2` (called "v1" below). Anything in v1 that is not listed in the changelog still applies.

## Changelog: every difference from v1

**What we knew when making these changes.** We had already seen the circular H2 results (+32 / +30 points), the naming-rule result (+37) and the school-name check (+0.8). None of them used zoning data. A1 to A6 were written after the zoning files were opened but before any station was labelled. A7 to A17 were written after we had seen the label counts, but no trip data. A18 and A19 were written after the telecom check, still with no trip data.

### Amendments

| # | v1 | v2 | Reason | Effect on the verdict |
|---|---|---|---|---|
| A1 | Industrial land is "other" | Industrial land counts as work/school | The Neihu and Nangang tech parks are office employment on industrial-zoned land. This does not depend on any result | Changes the primary labels: 99 stations move from mixed to work/school |
| A2 | One extra radius, 300 m | Three: 200, 300 and 500 m. 150 m stays primary | Better check on the buffer size | None |
| A3 | One null: volume-matched station sets | A shuffled-label null is added, and both must be beaten | Checks that the effect needs these particular labels | Stricter |
| A4 | Zoning dated January 2025 | Zoning dated 1 April 2026 | The publisher replaced the files in place, and no 2023 edition was found | Larger date gap (L1) |
| A5 | Stop and ask if the coordinate system is missing | It is missing. The files are treated as TWD97 / TM2 (EPSG:3826) | 23 of 27 city rain gauges located in schools land inside a school zone under TWD97, against 2 of 27 under TWD67. Approved by Sebastian | None: it is the system v1 expected |
| A6 | Stop and ask if more than 5% of stations fall outside every polygon | Stop and ask if more than 5% of 150 m buffers touch no zone (now 0%) | Streets are blank in the files and docks stand at the kerb, so 53% of stations fall outside every zone. All are within 38 m of one. Approved by Sebastian | None on the pass rule, but a weaker data check |
| A7 | No shuffled-label null, so no population for it | Labels are shuffled only among stations with at least one trip end in the test split | Stations with no trips add nothing to the trip-weighted effect and only dilute the null. The rule does not use the labels | Expected to be small: a station with no trips adds exactly zero to both shares |
| A8 | No test of government land, which is "other" | It stays "other". One sensitivity analysis counts it as work/school | Government offices are workplaces, but v1 groups public facilities under "other" | None |
| A9 | No test of campus influence | One sensitivity analysis leaves out the NTU main campus | 59 of the 474 work/school stations (12%) are inside that one zone | None |
| A17 | The volume-matched null draws from all Taipei City stations, and v1 does not say how to split ties between deciles | It draws from the same stations as the shuffled-label null (A7). Ties in trip volume are put in random order with `project.random_seed` | Both nulls then describe the same stations, and stations with no Jan–Jun trips no longer leave the deciles undefined. The rule does not use the labels | Changes a v1 null. Whether it makes the test slightly easier or harder is not known in advance; no trip data was used to choose it |
| A18 (V-TEL, DRAFT) | No outside check of the labels | District check against MOI telecom day/night population, as external validation only. For each of the 12 districts, the weekday day/night ratio (November 2023 and November 2020) is compared with the share of work/school and residential stations at 150 m, by Spearman rho. Reported for the primary labels and the A8 labels. Results and sources are in `external_checks_report.md` | An independent source on where people are by day and by night. It was computed before any trip data was read. If agreement is weak, it is reported in the limitations (L7). It is never used to change a label or a group | None |
| A19 | The three Dunhua corridor codes 敦化專用區A, 敦化專用區B and 敦化專用A遷 (敦化南北路特定專用區(A區), (B區) and (A區)(遷)) are "other" | They are commercial, so work/school | 臺北市敦化南北路特定專用區土地及建築物使用管制要點, point 9: anything the control points do not set follows the rules for 第三種商業區. Source: Taipei City legal interpretation [FE213597](https://laws.gov.taipei/law/Interpretation/Content/FE213597). This zone was first flagged by the telecom check (A18). The decision rests on the zoning regulation, not on the correlation. No trip data was read. | Changes the primary labels: 15 stations move from mixed to work/school (8 in 松山區 and 7 in 大安區, by official district). No station leaves work/school or residential |

### Clarifications and procedure

| # | v1 | v2 | Reason |
|---|---|---|---|
| A10 | Names example zones for each category | Lists all 269 codes with their group | v1 asks for a full table. Its examples leave many codes open, such as 國小用地 and 特定業務區 |
| A11 | Group called "CE" | Called "work/school" | It now includes industrial land |
| A12 | Interval must "exclude 0" | Interval must lie entirely above 0 | Same meaning for a passing effect, but clearer |
| A13 | The category table is reviewed before the labels are frozen | Labels were computed before the review, so they are provisional | Draft labels were wanted for this review. If it changes a code, rerun the labels and update the hashes in §10 before approval |
| A14 | Zoning files recorded in `data/manifest.json` through `ybp collect`, and the spatial library added to the lock file | Not done yet | This stage may not change the pipeline. Both must be done before the run |
| A15 | Labels saved as `audit/h2/station_zoning.csv` | Saved as `research/h2_landuse/station_landuse_labels.csv` | Work is limited to untracked folders for now |
| A16 | The continuous-share analysis (v1 S3) uses C + E | Uses C + E + I | Follows from A1 |

**Not changed:** the 150 m primary radius, the 40% thresholds, the volume-matched null apart from its station population and tie rule (A17), the Holm correction, the 2-point minimum effect, the order of verdicts, the test split, the single test run, and v1's MRT-proximity analysis (S1).

**Rejected:** an earlier proposal used a 300 m primary radius and dropped the 2-point minimum, the Holm correction and the volume-matched null.

## 1. Hypothesis

On workdays, morning-peak trips end in work/school zones more often than evening-peak trips do. Evening-peak trips end in residential zones more often than morning-peak trips do.

## 2. Data

| Input | Source |
|---|---|
| Zoning | 臺北市都市計畫使用分區圖, Taipei City Department of Urban Development, [data.gov.tw 156197](https://data.gov.tw/dataset/156197), Open Government Data License v1.0. Two SHP files, marked `截至1150401` (as of 1 April 2026) |
| Main plan file | SHA-256 `7abe625f329454e1079bc449d3c71f54c7e58eeafecdb71eb2e64f88f3c7f146` |
| Detailed plan file | SHA-256 `d89e3ab3dcdc60de2b2b83987c0774d87ae3037d53af2adf5a28f47b3a44a21b` |
| Stations | `data/processed/stations.parquet`: ID, names, city, district, latitude and longitude only. All Taipei City stations |
| Trips | `data/processed/trips`. **Not opened until this document is approved** |

Station labels are never filtered by the 1,222 typed stations or by `used_in_2023`, because both come from trip data.

## 3. Station labels (no trip data)

1. Draw a **150 m** buffer around each Taipei City station.
2. Use the detailed plan. Use the main plan only for a buffer that no detailed-plan zone touches. No station needed this.
3. Give each zone its group from the table in §11.
4. Each group's share is its area divided by the **whole buffer area**. Roads, rivers and unzoned land stay in the denominator.
5. Label the station, where C, E, I and R are the commercial, school, industrial and residential shares:
   - **work/school** if C + E + I ≥ 0.40 **and** C + E + I > R;
   - **residential** if R ≥ 0.40 **and** R > C + E + I;
   - **mixed** otherwise. Mixed stations are in neither set, but their trips stay in every denominator.
6. Freeze the labels and record their hash in §10 before any trip file is opened.

Counts at 150 m: 474 work/school, 526 residential, 826 mixed (1,826 stations). Before A19 they were 459, 526 and 841.

## 4. Measures

Test split only (Oct–Dec 2023), workdays, both trip ends matched, destination a Taipei City station. Morning is rent hours 07 to 09 (07:00–10:00). Evening is rent hours 17 to 19 (17:00–20:00).

- **Δ_W** = share of morning trips ending at work/school stations − the same share for evening trips.
- **Δ_R** = share of evening trips ending at residential stations − the same share for morning trips.

## 5. Nulls and uncertainty

- **Station population for both nulls (A7, A17).** Taipei City stations with **at least one trip end in the test split**. A trip end is one departure or one arrival, at any hour and on any day from 1 October to 31 December 2023. This population is not computed until approval.
- **Volume-matched null (v1, A17).** Sort this population by learn-split (Jan–Jun) trip ends and cut it into ten equal-sized groups (deciles). Stations with the same volume, including those with no Jan–Jun trips, are put in random order using `project.random_seed` (42 in `configs/pipeline.toml`). Draw random station sets with the same number per decile as the real set, 2,000 times. One-sided p = (1 + draws with Δ_null ≥ Δ_obs) / 2,001.
- **Shuffled-label null (A3, A7).** Shuffle the three labels among the same population 1,000 times, keeping the number of each label. Compute both measures each time.
- **Uncertainty (v1).** Resample whole test workdays 2,000 times and report the 95% percentile interval.
- Seed for the draws, shuffles and resamples: 20261206 (v1). Only the tie order uses `project.random_seed`.

## 6. Decision rule

A measure **passes** only if all four conditions hold:

1. its Holm-adjusted p from the volume-matched null is ≤ 0.05 (v1);
2. its 95% bootstrap interval lies entirely above 0 (v1);
3. its effect is at least 2.0 percentage points (v1);
4. it is above the 95th percentile of the shuffled-label null (A3).

The first matching row gives the verdict:

| Order | Result | Verdict |
|---|---|---|
| 1 | Either measure is below the 2.5th percentile of its volume-matched null **and** its interval lies entirely below 0 | **H2 contradicted**, naming which half |
| 2 | Both measures pass | **H2 supported** (an association, at zoning level) |
| 3 | Exactly one passes | **H2 partially supported**, naming which half |
| 4 | Neither passes | **H2 not supported** |

**What counts as failure:** a half fails if any one of the four conditions fails. H2 as a whole is supported only if both halves pass.

## 7. Sensitivity analyses: they cannot change the verdict

Each one repeats §4 and §5 and is reported next to the main result, whichever way it points.

| Analysis | What changes |
|---|---|
| Radius (A2) | Labels from 200, 300 and 500 m buffers |
| Government land as work/school (A8) | The 18 codes marked "Government" in §11 join work/school. These are the zones whose name contains 機關 or 行政. Counts become 547 work/school, 525 residential and 754 mixed |
| Without the NTU main campus (A9) | Leave out the 59 stations inside the 87.1 ha 台灣大學用地 zone in the main plan, and every trip ending there, from all shares and nulls. All 59 are labelled work/school |
| MRT proximity (v1 S1) | The volume-matched null also matches on `tag_mrt` and the learn-split departure share |
| Continuous shares (v1 S3) | Uses each station's C + E + I and R shares instead of labels |

If the main result passes but the MRT analysis fails, the report must say that the zoning effect cannot be separated from closeness to MRT exits (v1).

## 8. Procedure

v1's locked procedure stands: commit this document, the code table, the labels and the script first; debug on learn only; run validate once; run **test once** and report whatever it shows. A rerun is allowed only for a documented bug, and the log keeps both runs. Someone who did not write the script runs it.

## 9. Limitations

- **L1, date gap.** The zoning is from April 2026 and the trips are from 2023. No 2023 version was found for download. City totals moved little over the part we can see: from June 2024 to the end of 2025, residential land changed by -1.3%, commercial by -1.1% and industrial by -0.5%. Totals can hide changes near single stations.
- **L2.** Zoning is what land may be used for, not what it is used for.
- **L3.** Trips ending in New Taipei are excluded.
- **L4.** These are transfer trips only, not all YouBike trips.
- **L5.** Any result is an association, not proof of trip purpose.
- **L6.** The station list is a recent snapshot, so it may include stations that did not exist in 2023.
- **L7, weak external agreement (A18).** Across the 12 districts, the day/night ratio agrees only weakly with the labels. With the labels after A19, November 2023, Spearman rho is 0.315 for the work/school share (p = 0.32) and -0.459 for the residential share (p = 0.13). Before A19 the work/school rho was 0.203 (p = 0.53); the residential rho did not change. The directions are as expected, but none is significant. With government land as work/school, the work/school rho is 0.406 (p = 0.19), against 0.357 (p = 0.25) before A19. This is a coarse check with 12 points, and it does not show that the labels are wrong. Full table: `external_checks_report.md`.
- **L8, medical land.** Hospital and medical land (醫療用地, 醫院用地, 醫療專用區, 醫療及衛生用地; about 84 ha in the detailed plan and 72 ha in the main plan) is a workplace but is classed as other.

## 10. Frozen files and log

| File | SHA-256 |
|---|---|
| `station_landuse_labels.csv` | `f501e59f6f112cec680829a0560fdc5b5236e27693ad37f74d003fd56529ef5f` |
| `zoning_code_table.csv` | `c9ac5c17a7775cdb8bba941a68d7195c5f98effcee316540386c6a3082f031a5` |

| Date | Change | Commit |
|---|---|---|
| 2026-12-06 | v1 created and corrected (see v1 §11) | `ec0032e`, `a8cc87d` |
| 2026-12-15 | A1 to A6 drafted, before any station was labelled | Not committed |
| 2026-12-15 | A7 to A16 added, after seeing label counts but no trip data. Primary labels unchanged | Not committed |
| 2026-12-15 | A17 added and the open point on the volume-matched null closed. No trip data opened | Not committed |
| 2026-12-15 | A18 (V-TEL) and L7 added. The telecom check was computed before any trip data was read. No label or group changed. An OSM check was planned but is NOT_DETERMINABLE, so no OSM amendment was added | Not committed |
| 2026-12-15 | §11 reviewed. A19 and L8 added. Code table and labels rerun, counts and hashes updated, telecom check rerun (L7). No trip data was read | Not committed |

**Closed point: the volume-matched null.** Decided by Sebastian on 2026-12-15 (A17), before any trip data was opened:

- It uses the same stations as the shuffled-label null: those with at least one trip end in the test split (Oct–Dec 2023).
- Deciles come from Jan–Jun trip volume within that population.
- Ties are broken by a random order from `project.random_seed`.

No open points remain in the rules. §11 was reviewed on 15 December 2026 (see §11).

## 11. Zoning code table

All 269 codes, from `zoning_code_table.csv`. Groups were assigned from zone names only, by the rules in `01_zoning_code_table.py`; 9 names that a keyword would misread, or that mix uses, were set by hand and are marked. The 3 Dunhua corridor codes were set by A19 and are marked. Areas are in hectares, and a code can appear in one plan and not the other.

**Review.** Reviewed on 15 December 2026: second reading by Claude (chat assistant, separate from the agent that built the table), approved by Sebastian Vallejos (魏提安). One change (A19). Open points kept as they are: hospital and medical land stays O (listed as a limitation), generic 文教區 stays E (no source found that it allows housing), generic 特定專用區, 聯合開發區 and 會展特定專用區 stay O.

**Telecom check (A18).** It flags 中正區, where government land is "other", and the Dunhua corridor zones classed as "other", in 松山區. Judge these codes on their zoning meaning, not on the correlation. The review moved the Dunhua codes to commercial on the regulation (A19). Government land stays other, with its sensitivity analysis (A8).

### Commercial (work/school): 26 codes

| # | Code | Zone name | Detailed plan, ha | Main plan, ha | Note |
|---|---|---|---|---|---|
| 1 | 商三特 | 第三種商業區(特) | 331.82 | 0.0 |  |
| 2 | 商3 | 第三種商業區 | 163.95 | 0.0 |  |
| 3 | 商四特 | 第四種商業區(特) | 86.91 | 0.0 |  |
| 4 | 商4 | 第四種商業區 | 68.56 | 0.0 |  |
| 5 | 商 | 商業區 | 54.62 | 969.01 |  |
| 6 | 商1 | 第一種商業區 | 36.3 | 0.0 |  |
| 7 | 商一特 | 第一種商業區(特) | 34.75 | 0.0 |  |
| 8 | 敦化專用區A | 敦化南北路特定專用區(A區) | 26.79 | 0.0 | A19: control points, point 9, default to 第三種商業區 rules (FE213597) |
| 9 | 商二特 | 第二種商業區(特) | 23.69 | 0.0 |  |
| 10 | 敦化專用區B | 敦化南北路特定專用區(B區) | 23.25 | 0.0 | A19: control points, point 9, default to 第三種商業區 rules (FE213597) |
| 11 | 特業 | 特定業務區 | 22.26 | 0.0 |  |
| 12 | 特商 | 特定商業區 | 18.34 | 0.0 |  |
| 13 | 商2 | 第二種商業區 | 17.84 | 0.0 |  |
| 14 | 業務 | 業務設施區 | 17.79 | 0.0 |  |
| 15 | 特(二) | 特定專用區(供一般商業使用) | 10.75 | 0.0 |  |
| 16 | 一般商業區 | 一般商業區 | 7.24 | 0.0 |  |
| 17 | 特(一) | 特定專用區(供特定商業使用) | 6.06 | 0.0 |  |
| 18 | 觀商 | 特定觀光商業專用區 | 5.81 | 7.52 |  |
| 19 | 商用 | 商業用地 | 5.55 | 0.0 |  |
| 20 | 辦(一) | 辦公服務區(一) | 4.81 | 0.0 |  |
| 21 | 辦(二) | 辦公服務區(二) | 4.31 | 0.0 |  |
| 22 | 商三特(遷) | 第三種商業區(特)(遷) | 4.01 | 0.0 |  |
| 23 | 展 | 工商服務展售區 | 2.39 | 0.0 |  |
| 24 | 金融專用區 | 金融服務專用區 | 1.78 | 1.78 |  |
| 25 | 金資 | 金融資訊專用區 | 0.31 | 0.31 |  |
| 26 | 敦化專用A遷 | 敦化南北路特定專用區(A區)(遷) | 0.03 | 0.0 | A19: control points, point 9, default to 第三種商業區 rules (FE213597) |

### School (work/school): 38 codes

| # | Code | Zone name | Detailed plan, ha | Main plan, ha | Note |
|---|---|---|---|---|---|
| 27 | 國小 | 國小用地 | 278.87 | 262.95 |  |
| 28 | 大專 | 大專用地 | 199.75 | 66.62 |  |
| 29 | 國中 | 國中用地 | 154.11 | 149.27 |  |
| 30 | 文教 | 文教區 | 105.2 | 105.08 |  |
| 31 | 政治大學 | 政治大學用地 | 95.55 | 108.25 |  |
| 32 | 高中 | 高中用地 | 88.89 | 90.11 |  |
| 33 | 國立陽明大學 | 國立陽明大學用地 | 50.19 | 50.19 |  |
| 34 | 藝術大學 | 國立臺北藝術大學用地 | 35.8 | 34.93 |  |
| 35 | 高職 | 高職用地 | 32.93 | 33.08 |  |
| 36 | 文 | 學校用地 | 22.96 | 20.57 |  |
| 37 | 大學用地 | 大學用地 | 14.39 | 14.36 |  |
| 38 | 警校 | 警察學校用地 | 14.38 | 14.36 |  |
| 39 | 師專 | 師專用地 | 10.3 | 17.51 |  |
| 40 | 文教 | 文教區(供臺北城市科技大學使用) | 7.56 | 7.56 |  |
| 41 | 文化大學 | 私立文化大學用地 | 6.49 | 6.27 |  |
| 42 | 文教 | 文教區(供德明財經科技大學使用) | 3.66 | 0.0 |  |
| 43 | 中國海專 | 私立中國海專用地 | 3.44 | 3.44 |  |
| 44 | 文教 | 文教區(供私立東山高中使用)(二) | 3.41 | 0.0 |  |
| 45 | 復興劇校 | 復興劇校學校用地 | 2.83 | 2.82 |  |
| 46 | 台灣大學 | 台灣大學用地 | 2.6 | 87.37 |  |
| 47 | 文教用地 | 文教用地 | 2.16 | 2.42 |  |
| 48 | 文教 | 文教區(供臺北市私立道明外僑學校使用) | 1.51 | 0.0 |  |
| 49 | 西湖工商 | 私立西湖工商學校用地 | 1.5 | 1.52 |  |
| 50 | 啟明學校 | 市立啟明學校用地 | 1.47 | 1.47 |  |
| 51 | 文教 | 文教區(供馬偕醫護管理專科學校使用) | 1.45 | 1.45 |  |
| 52 | 文教 | 文教區(供幼華高級中學使用) | 1.44 | 1.44 |  |
| 53 | 啟智學校 | 市立啟智學校用地 | 1.43 | 1.43 |  |
| 54 | 文德女中 | 私立文德女中學校用地 | 1.0 | 1.0 |  |
| 55 | 文教 | 文教區(供私立東山高中使用)(一) | 0.91 | 0.0 |  |
| 56 | 文教 | 文教區(供私立薇閣中小學使用) | 0.83 | 0.88 |  |
| 57 | 文教 | 文教區(供奎山實驗高級中等學校使用) | 0.7 | 0.7 |  |
| 58 | 學校郵政 | 學校及郵政用地 | 0.36 | 0.37 |  |
| 59 | 大專 | 陽明醫學院用地 | 0.14 | 0.0 |  |
| 60 | 文教(特) | 文教區(特)(供私立薇閣中小學使用) | 0.06 | 0.0 |  |
| 61 | 台北工專 | 台北工專用地 | 0.0 | 9.31 |  |
| 62 | 師範大學 | 師範大學用地 | 0.0 | 21.19 |  |
| 63 | 德明商專 | 私立德明商專學校用地 | 0.0 | 3.66 |  |
| 64 | 文教 | 文教區(供私立東山高中使用) | 0.0 | 4.32 |  |

### Industrial (work/school): 25 codes

| # | Code | Zone name | Detailed plan, ha | Main plan, ha | Note |
|---|---|---|---|---|---|
| 65 | 工3 | 第參種工業區 | 112.04 | 0.0 |  |
| 66 | 科工A | 科技工業區(A區) | 68.79 | 0.0 |  |
| 67 | 科工 | 科技工業區 | 60.78 | 0.0 |  |
| 68 | 科工C | 科技工業區(C區) | 42.15 | 0.0 |  |
| 69 | 工2 | 第貳種工業區 | 36.77 | 0.0 |  |
| 70 | 科專 | 科技產業專用區 | 24.96 | 29.8 |  |
| 71 | 科工D | 科技工業區(D區) | 23.74 | 0.0 |  |
| 72 | 科工B | 科技工業區(B區) | 16.82 | 0.0 |  |
| 73 | 策工 | 策略型工業區 | 14.07 | 0.0 |  |
| 74 | 工(軟) | 軟體工業園區（供軟體工業使用） | 8.21 | 0.0 |  |
| 75 | 工(汽) | 汽車修護展售工業區 | 5.18 | 0.0 |  |
| 76 | 資產專用區 | 資訊產業專用區 | 4.76 | 4.61 |  |
| 77 | 產服 | 產業服務區 | 3.9 | 3.9 |  |
| 78 | 工商 | 工商混合區 | 3.78 | 0.0 | Decided by hand: industrial + commercial: both are in the work/school group |
| 79 | 產業支援 | 產業支援設施用地 | 3.74 | 2.23 |  |
| 80 | 產業專用 | 產業支援專用區 | 2.01 | 2.01 |  |
| 81 | 影專 | 影視音產業專用區 | 1.41 | 0.0 |  |
| 82 | 生技專用 | 生技產業特定專用區 | 1.36 | 0.0 |  |
| 83 | 商務產業 | 商務產業專用區 | 1.32 | 2.47 |  |
| 84 | 產專一(工) | 產業特定專用區(一)(工) | 0.65 | 0.0 |  |
| 85 | 科工B(特) | 科技工業區(B區)(特) | 0.44 | 0.0 |  |
| 86 | 工(汽特) | 汽車修護展售工業區(特) | 0.23 | 0.0 |  |
| 87 | 產專(一) | 產業特定專用區(一) | 0.19 | 0.0 |  |
| 88 | 產專二(工) | 產業特定專用區(二)(工) | 0.18 | 0.0 |  |
| 89 | 工 | 工業區 | 0.0 | 436.21 |  |

### Residential: 29 codes

| # | Code | Zone name | Detailed plan, ha | Main plan, ha | Note |
|---|---|---|---|---|---|
| 90 | 住3 | 第三種住宅區 | 2013.06 | 0.0 |  |
| 91 | 住2 | 第二種住宅區 | 534.51 | 0.0 |  |
| 92 | 住 | 住宅區 | 519.39 | 4636.1 |  |
| 93 | 住4 | 第四種住宅區 | 132.89 | 0.0 |  |
| 94 | 住3-2 | 第三之二種住宅區 | 97.89 | 0.0 |  |
| 95 | 住3-1 | 第三之一種住宅區 | 93.74 | 0.0 |  |
| 96 | 住1 | 第一種住宅區 | 85.48 | 0.0 |  |
| 97 | 住3(特) | 第三種住宅區(特) | 61.38 | 0.0 |  |
| 98 | 住用 | 住宅用地 | 58.5 | 0.0 |  |
| 99 | 特住 | 特定住宅區 | 43.11 | 0.0 |  |
| 100 | 住3-1(特) | 第三之一種住宅區(特) | 16.17 | 0.0 |  |
| 101 | 住2類 | 第貳類住宅用地 | 14.38 | 0.0 |  |
| 102 | 住3(特)(遷) | 第三種住宅區(特)(遷) | 13.12 | 0.0 |  |
| 103 | 住3-2(特) | 第三之二種住宅區(特) | 11.64 | 0.0 |  |
| 104 | 住4-1 | 第四之一種住宅區 | 9.89 | 0.0 |  |
| 105 | 專住 | 專案住宅區 | 9.26 | 0.0 |  |
| 106 | 住3類 | 第參類住宅用地 | 7.74 | 0.0 |  |
| 107 | 住4-1(特) | 第四之一種住宅區(特) | 6.9 | 0.0 |  |
| 108 | 特(三) | 特定專用區(三)(供住宅使用) | 6.59 | 0.0 |  |
| 109 | 住(特) | 住宅區(特) | 6.48 | 0.0 |  |
| 110 | 住1(特) | 第一種住宅區(特) | 4.64 | 0.0 |  |
| 111 | 市住 | 市民住宅區 | 4.55 | 0.0 |  |
| 112 | 住1類 | 第壹類住宅用地 | 4.36 | 0.0 |  |
| 113 | 住2(特) | 第二種住宅區(特) | 2.76 | 0.0 |  |
| 114 | 住2-1(特) | 第二之一種住宅區(特) | 2.64 | 0.0 |  |
| 115 | 特(四) | 特定專用區(四)(供河濱住宅使用) | 2.63 | 0.0 |  |
| 116 | 住4(特) | 第四種住宅區(特) | 2.0 | 0.0 |  |
| 117 | 住2-1 | 第二之一種住宅區 | 0.5 | 0.0 |  |
| 118 | 住2-2 | 第二之二種住宅區 | 0.33 | 0.0 |  |

### Other: 149 codes

| # | Code | Zone name | Detailed plan, ha | Main plan, ha | Note |
|---|---|---|---|---|---|
| 119 | 保 | 保護區 | 7007.79 | 7052.93 |  |
| 120 | 陽明山公園 | (blank) | 4804.57 | 0.0 | No zone name in the file |
| 121 | 河川區 | 河川區 | 2005.56 | 1668.19 |  |
| 122 | 公 | 公園用地 | 1144.56 | 998.72 |  |
| 123 | 機 | 機關用地 | 544.25 | 528.73 | Government: work/school in A8 |
| 124 | 農 | 農業區 | 526.64 | 547.77 |  |
| 125 | 高速公路 | 高速公路用地 | 312.33 | 315.41 |  |
| 126 | 機場 | 機場用地 | 235.75 | 237.84 |  |
| 127 | 風 | 風景區 | 185.18 | 189.56 |  |
| 128 | 交 | 交通用地 | 169.98 | 150.72 |  |
| 129 | 動物園 | 動物園用地 | 164.28 | 164.41 |  |
| 130 | 墓 | 公墓用地 | 149.0 | 150.46 |  |
| 131 | 垃圾處理場 | 垃圾處理場用地 | 113.17 | 112.82 |  |
| 132 | 綠 | 綠地用地 | 91.6 | 41.5 |  |
| 133 | 堤 | 堤防用地 | 91.25 | 91.48 |  |
| 134 | 行水 | 行水區 | 88.65 | 19.65 |  |
| 135 | 醫療 | 醫療用地 | 69.17 | 62.3 |  |
| 136 | 行政 | 行政區 | 66.97 | 70.02 | Government: work/school in A8 |
| 137 | 娛 | 娛樂區 | 55.12 | 60.16 |  |
| 138 | 遊 | 遊樂區 | 52.47 | 52.5 |  |
| 139 | 特 | 特定專用區 | 41.55 | 452.18 |  |
| 140 | 垃圾掩埋場 | 垃圾掩理場用地 | 39.48 | 39.47 |  |
| 141 | 市 | 市場用地 | 36.9 | 7.53 |  |
| 142 | 體育場 | 體育場用地 | 30.73 | 29.34 |  |
| 143 | 自來水廠 | 自來水廠用地 | 26.14 | 26.16 |  |
| 144 | 中正紀念堂 | 中正紀念堂用地 | 24.94 | 24.93 |  |
| 145 | 污 | 污水處理場用地 | 24.57 | 23.7 |  |
| 146 | 河道 | 河道用地 | 24.41 | 31.73 |  |
| 147 | 軍人公墓 | 軍人公墓用地 | 23.58 | 25.5 |  |
| 148 | 軍事機關 | 軍事機關用地 | 22.72 | 15.63 | Government: work/school in A8 |
| 149 | 停 | 停車場用地 | 20.14 | 4.92 |  |
| 150 | 休閒 | 特定休閒旅館住宅專用區 | 19.69 | 35.11 | Decided by hand: mixes hotel and residential |
| 151 | 廣場 | 廣場用地 | 19.58 | 13.04 |  |
| 152 | 抽 | 抽水站用地 | 18.88 | 15.57 |  |
| 153 | 變 | 變電所用地 | 15.83 | 10.66 |  |
| 154 | 住商 | 住商混合區 | 14.73 | 0.0 | Decided by hand: mixes residential and commercial |
| 155 | 保存 | 保存區 | 14.48 | 14.24 |  |
| 156 | 批 | 批發市場用地 | 14.08 | 14.34 |  |
| 157 | 電信 | 電信用地 | 13.17 | 11.08 |  |
| 158 | 社教機構 | 社教機構用地 | 12.97 | 11.63 |  |
| 159 | 露營專用 | 露營場專用區 | 11.67 | 11.67 |  |
| 160 | 鐵 | 鐵路用地 | 11.59 | 10.81 |  |
| 161 | 社福機關 | 社福及機關用地 | 10.65 | 10.25 | Government: work/school in A8 |
| 162 | 車站 | 車站用地 | 10.26 | 10.36 |  |
| 163 | 行專 | 行政專用區 | 10.26 | 10.45 | Government: work/school in A8 |
| 164 | 人行步道 | 人行步道用地 | 10.09 | 1.3 |  |
| 165 | 排水溝 | 排水溝用地 | 9.55 | 7.72 |  |
| 166 | 調節池 | 防洪調節池用地 | 9.46 | 9.24 |  |
| 167 | 護坡 | 護坡用地 | 8.74 | 9.2 |  |
| 168 | 交廣 | 交通廣場用地 | 8.65 | 7.76 |  |
| 169 | 電力 | 電力設施用地 | 8.32 | 8.1 |  |
| 170 | 特(一) | 特定專用區(一) | 8.23 | 0.0 |  |
| 171 | 創文專用區 | 創意文化專用區 | 7.22 | 7.26 |  |
| 172 | 捷運機廠 | 捷運機廠用地 | 7.11 | 0.0 |  |
| 173 | 溫特區 | 溫泉產業特定專用區 | 6.92 | 6.93 | Decided by hand: hot-spring leisure, not industry |
| 174 | 隧道 | 隧道用地 | 6.65 | 7.2 |  |
| 175 | 公服專 | 公共服務特定專用區 | 6.4 | 0.0 |  |
| 176 | 聯合開發 | 聯合開發區 | 6.18 | 4.99 |  |
| 177 | 會專 | 會展特定專用區 | 6.04 | 0.0 |  |
| 178 | 社福 | 社會福利設施用地 | 5.64 | 4.26 |  |
| 179 | 醫院 | 醫院用地 | 5.43 | 3.04 |  |
| 180 | 水 | 自來水事業用地 | 5.27 | 3.01 |  |
| 181 | 特(二) | 特定專用區(二) | 5.21 | 0.0 |  |
| 182 | 醫專 | 醫療專用區 | 5.13 | 3.03 |  |
| 183 | 公綠 | 公園綠地 | 5.05 | 5.49 |  |
| 184 | 郵 | 郵政用地 | 4.69 | 3.2 |  |
| 185 | 轉運站 | 轉運站用地 | 4.67 | 2.55 |  |
| 186 | 自 | 自來水用地 | 4.63 | 3.27 |  |
| 187 | 社教 | 社教用地 | 4.3 | 4.3 |  |
| 188 | 道路護坡 | 道路護坡用地 | 4.29 | 1.16 |  |
| 189 | 文特 | 文化特定專用區 | 4.11 | 4.12 |  |
| 190 | 油 | 加油站用地 | 4.09 | 1.03 |  |
| 191 | 醫療衛生 | 醫療及衛生用地 | 4.08 | 3.94 |  |
| 192 | 煤氣 | 煤氣公用事業用地 | 3.82 | 4.54 |  |
| 193 | 社福及機關 | 社福及機關用地 | 3.09 | 2.14 | Government: work/school in A8 |
| 194 | 殯葬設施 | 殯葬設施用地 | 3.06 | 3.06 |  |
| 195 | 污抽 | 污水抽水站用地 | 3.05 | 0.54 |  |
| 196 | 公調 | 公車調度站用地 | 2.74 | 3.07 |  |
| 197 | 寺專 | 寺廟專用區 | 2.72 | 2.68 |  |
| 198 | 娛樂 | 娛樂設施區 | 2.7 | 0.0 |  |
| 199 | 社福機關 | 社福及機關用地(供本府及相關單位公務使用) | 2.69 | 0.55 | Government: work/school in A8 |
| 200 | 衛福 | 衛生及社會福利設施用地 | 2.65 | 2.65 |  |
| 201 | 調 | 調度站用地 | 2.23 | 0.38 |  |
| 202 | 休特 | 休閒農業特定專用區 | 2.15 | 2.15 |  |
| 203 | 殯 | 殯儀館用地 | 2.13 | 2.13 |  |
| 204 | 歷史聚落專用 | 歷史聚落風貌特定專用區 | 2.13 | 2.13 |  |
| 205 | 博特 | 博物館特定專用區 | 1.58 | 1.59 |  |
| 206 | 宗教專用 | 宗教特定專用區 | 1.57 | 1.58 |  |
| 207 | 捷 | 捷運系統用地 | 1.51 | 1.51 |  |
| 208 | 水利設施 | 水利設施用地 | 1.5 | 1.17 |  |
| 209 | 國際公共服務 | 國際事務及公共服務特定專用區 | 1.4 | 1.4 |  |
| 210 | 兒 | 兒童遊樂場用地 | 1.37 | 0.0 |  |
| 211 | 捷運開發 | 捷運開發區 | 1.31 | 1.41 |  |
| 212 | 電信社福 | 電信及社會福利專用區 | 1.3 | 1.3 |  |
| 213 | 服務中心 | 服務中心用地 | 1.18 | 1.18 |  |
| 214 | 機場專區 | 機場邊緣特定專用區 | 1.16 | 1.17 |  |
| 215 | 電信專用 | 電信專用區 | 1.08 | 1.08 |  |
| 216 | 郵電 | 郵政電信用地 | 1.03 | 1.04 |  |
| 217 | 蓄水池 | 防洪蓄水池用地 | 1.0 | 1.0 |  |
| 218 | 機(兼社福) | 機關用地兼供社會福利設施使用 | 0.96 | 0.96 | Government: work/school in A8 |
| 219 | 衛福機關 | 衛福及機關用地 | 0.95 | 0.95 | Government: work/school in A8 |
| 220 | 聚落專用 | 聚落風貌保存專用區 | 0.93 | 0.93 |  |
| 221 | 社福及機 | 社福及機關用地(供本府及相關單位公務使用) | 0.91 | 0.0 | Government: work/school in A8 |
| 222 | 瓦斯站 | 瓦斯站用地 | 0.82 | 0.0 |  |
| 223 | 公園廣場 | 公園廣場用地 | 0.81 | 0.85 |  |
| 224 | 糧倉 | 糧倉專用區 | 0.78 | 0.76 |  |
| 225 | 公共建築 | 公共建築用地 | 0.73 | 0.0 |  |
| 226 | 公共服務 | 公共服務設施用地 | 0.73 | 0.0 |  |
| 227 | 自來水工程 | 自來水工程用地 | 0.73 | 0.45 |  |
| 228 | 機關社福 | 機關及社會福利設施用地 | 0.69 | 0.56 | Government: work/school in A8 |
| 229 | 文觀專用區 | 文化觀光專用區 | 0.65 | 0.66 |  |
| 230 | 沉砂池 | 沉砂池用地 | 0.61 | 0.61 |  |
| 231 | 社福機關 | 社會福利設施及機關用地 | 0.48 | 0.48 | Government: work/school in A8 |
| 232 | 社福及機關 | 社福及機關用地(供本府及相關單位公務使用) | 0.47 | 0.48 | Government: work/school in A8 |
| 233 | 產專一(住) | 產業生活特定專用區(一)(住) | 0.46 | 0.0 | Decided by hand: mixes industry and residential |
| 234 | 機 | 機關用地(供中央機關使用) | 0.45 | 0.45 | Government: work/school in A8 |
| 235 | 消防 | 消防用地 | 0.42 | 0.42 |  |
| 236 | 擋土牆護坡 | 擋土牆護坡用地 | 0.42 | 0.42 |  |
| 237 | 使館住專 | 駐華使領館辦公暨住宅專用區 | 0.39 | 0.0 | Decided by hand: mixes office and residential |
| 238 | 加壓站 | 自來水加壓站用地 | 0.35 | 0.09 |  |
| 239 | 古保 | 古蹟保存區用地 | 0.33 | 0.0 |  |
| 240 | 人行步道 | 人行步道(無遮簷) | 0.32 | 0.82 |  |
| 241 | 機關及社福 | 機關及社會福利設施用地 | 0.29 | 0.0 | Government: work/school in A8 |
| 242 | 古蹟 | 古蹟用地 | 0.27 | 0.25 |  |
| 243 | 道 | 道路用地 | 0.27 | 0.27 |  |
| 244 | 水溝 | 水溝用地 | 0.27 | 0.16 |  |
| 245 | 綠帶 | 綠帶用地 | 0.25 | 0.0 |  |
| 246 | 市民運動中心 | 市民運動中心用地 | 0.25 | 0.25 |  |
| 247 | 自設 | 自來水設備用地 | 0.22 | 0.22 |  |
| 248 | 電路鐵塔 | 電路鐵塔用地 | 0.22 | 0.12 |  |
| 249 | 文廣 | 文化廣場用地 | 0.17 | 0.17 |  |
| 250 | 警察機關 | 警察機關用地 | 0.15 | 0.15 | Government: work/school in A8 |
| 251 | 圖書館 | 圖書館及托兒所用地 | 0.13 | 0.0 | Decided by hand: library and childcare |
| 252 | 社福機關 | 社福及機關用地(供中央機關使用) | 0.13 | 0.0 | Government: work/school in A8 |
| 253 | 軍事會館 | 中央各軍事學校同學會館建築用地 | 0.12 | 0.12 | Decided by hand: alumni hall, not a school |
| 254 | 捷(兼道) | 捷運系統用地(兼供道路使用) | 0.12 | 0.12 |  |
| 255 | 機 | 機關用地(供本府及相關單位公務使用) | 0.1 | 0.0 | Government: work/school in A8 |
| 256 | 幼及托 | 幼稚園及托兒所用地 | 0.1 | 0.0 | Decided by hand: childcare, not a school zone |
| 257 | 警所 | 警所用地 | 0.09 | 0.0 |  |
| 258 | 橋樑用地 | 橋樑用地 | 0.08 | 0.09 |  |
| 259 | 高壓鐵塔 | 高壓鐵塔用地 | 0.07 | 0.0 |  |
| 260 | 古蹟區 | 古蹟保存區 | 0.06 | 2.04 |  |
| 261 | 警察局 | 警察局用地 | 0.04 | 0.0 |  |
| 262 | 溝渠 | 溝渠用地 | 0.02 | 0.02 |  |
| 263 | 甬道 | 甬道 | 0.01 | 0.0 |  |
| 264 | (blank) | (blank) | 0.0 | 0.34 | No zone name in the file |
| 265 | 國家公園 | 陽明山國家公園區 | 0.0 | 4812.32 |  |
| 266 | 河川 | 河川用地 | 0.0 | 0.44 |  |
| 267 | 綠(苗) | 綠地(苗圃) | 0.0 | 6.8 |  |

### Plan outlines (not zones, ignored): 2 codes

| # | Code | Zone name | Detailed plan, ha | Main plan, ha | Note |
|---|---|---|---|---|---|
| 268 | 規劃範圍 | (blank) | 154797.47 | 154797.47 |  |
| 269 | 細部計畫範圍 | (blank) | 77398.73 | 77398.73 |  |
