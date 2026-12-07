# 05 - H2 pre-registration: a non-circular test using land-use zoning

**Status: written before any outcome data was computed for this test. NOT RUN. Waiting for team approval.**
Written on 2026-12-06, on branch `audit/review-v2`. Any change after approval must be recorded in §11 together with its date and reason.

## 1. Why a new test

The current H2 test is circular (finding H2-1 in `02_findings.md`). Station types are *named* from their AM and PM arrival shares, and H2 then measures that same AM/PM contrast. The new test labels destinations using **only external land-use data**: no trip counts, no AM or PM shares and no clusters.

## 2. What we have already seen (disclosure)

The authors of this document have already seen these outcome results:
- the circular test's results (+32 / +30 pp);
- the rule-only results (+37 pp);
- the school-name check: +0.8 pp on test, which does not beat random station sets.

The school-name check is close in spirit to the "educational" part of this test. That is why the decision rule (§6) was fixed before any zoning data was downloaded, and why the test split is evaluated only once (§7). Nothing in this document was computed from zoning data.

## 3. Hypothesis

**H2 (restated).** On workdays, trips in the morning peak end in commercial or educational zones more often than trips in the evening peak. Evening trips end in residential zones more often than morning trips.

## 4. Data

| Input | Source | Notes |
|---|---|---|
| Zoning polygons | 臺北市都市計畫使用分區圖, Taipei City Urban Development Department, data.gov.tw dataset **156197**, SHP, two resources (全市細計 = detailed plan, 全市主計 = main plan). Licence: Open Government Data License v1.0 | Page checked on 2026-12-06. The download files **have not been opened yet**. Their CRS, field codes and geometry validity are checked in §8 before any join. The data is current to ROC 114/01 (Jan 2025), **not 2023** (limitation L1) |
| Stations | `data/processed/stations.parquet` (`latitude`, `longitude`, `city`) | Only Taipei City stations, because the zoning covers Taipei City only |
| Trips | `data/processed/trips` | Both ends matched; test split; workdays |

No new trip data and no data about people.

## 5. Station classification (no trip data used)

1. Draw a **150 m** radius buffer around each Taipei City station; 150 m is roughly a 2-minute walk from the dock. Use detailed-plan polygons, and main-plan polygons where no detailed-plan polygon covers the buffer.
2. Map each zone's `使用分區` / `分區簡稱` to one of four categories. The full code-to-category table is written and committed **before** the buffer join is run:
   - **C** commercial: 商業區 (商一 to 商四) and special commercial zones;
   - **E** educational: 學校用地, 大專用地, 文教區;
   - **R** residential: 住宅區 (住一 to 住四-1);
   - **O** other: everything else, including parks, roads, public facilities, industrial zones and MRT land.
3. Compute each category's share of the buffer area. Roads count in the denominator.
4. Label each station:
   - **CE** if C + E ≥ 0.40 **and** C + E > R;
   - **R** if R ≥ 0.40 **and** R > C + E;
   - **mixed** otherwise. Mixed stations are not in either set, but their trips stay in every denominator.
5. Freeze the labels (`audit/h2/station_zoning.csv`) and record their hash in §11 **before** any trip data is read for this test.

## 6. Metric, null and decision rule

**Trips:** test split (Oct–Dec 2023), workdays only, both ends matched, destination a Taipei City station. AM means rent hour 07–09 and PM means rent hour 17–19, matching `[periods]` in `pipeline.toml`.

**Primary metrics:**
- Δ_CE = share of AM trips ending at a CE station − share of PM trips ending at a CE station.
- Δ_R = share of PM trips ending at an R station − share of AM trips ending at an R station.

**Null: volume-matched random station sets.** For the CE set:
1. Bin Taipei City stations into deciles of **learn-split** (Jan–Jun) total trip ends over all hours and day types.
2. Draw a random set by sampling, **within each decile**, as many stations as the CE set has in that decile, without replacement, from all Taipei City stations in that decile.
3. Compute Δ for that set on test.

Do this 2,000 times with seed **20261206**. Repeat the procedure for the R set.

One-sided p = (1 + number of draws with Δ_null ≥ Δ_obs) / 2,001.

**Uncertainty:** a cluster bootstrap over test workdays (2,000 resamples with the same seed), reporting the 95% percentile interval.

**Decision rule.** The two metrics are tested together, with a Holm correction at α = 0.05.

A metric **passes** if all three conditions hold:
- its Holm-adjusted p ≤ 0.05;
- its bootstrap 95% interval excludes 0;
- the effect is at least **2.0 percentage points**, the smallest effect we would call meaningful.

The verdict is decided in this order; the first matching row wins.

| Order | Result | Verdict for Dec 14 / Jan 8 |
|---|---|---|
| 1 | Δ_CE or Δ_R is **below the 2.5th percentile** of its null **and** its bootstrap interval lies entirely below 0 (the effect runs the other way) | **H2 contradicted**, naming which half |
| 2 | Δ_CE and Δ_R both pass | **H2 supported** (an association, at zoning level) |
| 3 | Exactly one passes | **H2 partially supported**: name which half; the other half is "not supported" |
| 4 | Neither passes | **H2 not supported** |

**What falsifies H2.** H2 as a whole holds only if **both** halves pass all three conditions (Holm-adjusted p ≤ 0.05, interval excluding 0, effect ≥ 2 pp). A half fails if any one condition fails. If one half fails, H2 is only partially supported (row 3). If both fail, H2 is not supported (row 4). If either half runs the other way (row 1), H2 is contradicted.

## 7. Locked procedure

1. Commit this file, the code-to-category table and the analysis script before the run. Record the commit hash in §11.
2. The script may be debugged on the **learn** split only.
3. **Validate** is run once, as a pipeline sanity check, and its result is reported.
4. **Test** is run **once**. Its result is reported whatever it shows; a rerun is allowed only for a documented bug, and the log keeps both runs.
5. The numbers come from a fresh agent or teammate who did not write the script.

## 8. Checks before running (setup only, no outcome data)

- Download both SHP resources and record their URL, date and SHA-256 in `data/manifest.json` (through `ybp collect`).
- Check the CRS: expected TWD97 / TM2 (EPSG:3826). If it is different or missing, stop and ask.
- Check that the polygons are valid and count the stations that fall outside every polygon. If more than 5% fall outside, stop and ask.
- List every distinct zoning code and its assigned category (C/E/R/O), for a teammate to review before the labels are frozen.
- A new dependency (`geopandas` or `shapely` + `pyogrio`) is needed for the spatial join. It must be added to the lock file.

## 9. Secondary analyses (reported, but they do not change the verdict)

- **S1, MRT-proximity null.** Repeat the null, also matching on `tag_mrt` and on the learn-split departure-share tercile. If the primary result passes but S1 fails, the zoning effect cannot be separated from closeness to MRT exits (finding H1-5). This is stated in the report.
- **S2, buffer size.** Repeat with a 300 m buffer.
- **S3, labels from zoning shares directly.** Replace the CE/R labels with each station's C+E share and R share as continuous weights.

## 10. Limitations fixed in advance

- **L1:** the zoning is from 2025, the trips from 2023. Re-zoning between the two is assumed to be rare.
- **L2:** zoning is what land is *allowed* to be used for, not what it is used for.
- **L3:** destinations in New Taipei are excluded.
- **L4:** these are transfer trips only (MRT or bus, then bike), so they do not represent all bike trips.
- **L5:** any result is an association, not proof of trip purpose.

## 11. Amendment log

| Date | Change | Reason | Commit |
|---|---|---|---|
| 2026-12-06 | Created | - | `ec0032e` |
| 2026-12-06 | Decision rule made consistent: explicit order of verdicts; "contradicted" now needs the 2.5th percentile and an interval below 0; falsification paragraph matches the table; null sampling stated as within-decile. No data had been seen (verifier G confirmed no zoning file exists) | Inconsistency found by verifier G (`08_verification_g.md`) | `a8cc87d` |
| 2026-12-06 | Branch name in the text (line 4) updated to the published name `audit/review-v2`. No change to the method or the decision rule | Branch published under a different name | the commit that adds this row (`git log -- audit/05_h2_preregistration.md`) |
