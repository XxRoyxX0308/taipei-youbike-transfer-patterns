# DRAFT FOR REVIEW, NOT FINAL

# Where and When Taipei Rides: the story of the project

**Sources**

| Tag | File |
|---|---|
| [F] | `reports/FINDINGS.md` |
| [CR] | `data/interim/cleansing_report.json` |
| [C] | `configs/pipeline.toml` |
| [M] | `docs/methodology.md` |
| [D] | `docs/data.md` |
| [H3] [H4] | `reports/metrics/h3_rain.json`, `reports/metrics/h4_corridors.json` |
| [HR] | `data/processed/hours.parquet` |
| [A] | `audit/02_findings.md` on branch `origin/audit/review-v2`, with the finding number |
| [S] | `research/final_report_notes/status.md` |
| [P2] | `research/h2_landuse/preregistration_v2_DRAFT.md` (committed in `8e7d574`) |
| [H2v2] | `research/h2_landuse/results/h2_report.md` and `h2_results.json` |
| [NG] | `research/rain_gauges/results/h3_nearest_gauge_report.md` and `h3_nearest_gauge.json` |
| [EX] | `research/h2_landuse/external_checks_report.md` |
| [V] | `research/verification/independent_h2_check_output.txt` |
| [YB] | `Documents/YouBike-Project/`, with the file name |
| [UCL] | `Documents/UCL-Predictor-Project/`, with the file name |

## 1. Question and motivation

Many people in Taipei finish an MRT or bus ride on a YouBike. We wanted to know where and when these rides happen. We asked four questions:

- H1: Do stations form a few stable types?
- H2: Do morning riders go to offices and campuses, and evening riders to homes?
- H3: Do people ride less when it rains?
- H4: Do a few routes carry a large share of the trips?

We look for patterns. We do not predict anything. ([YB] `50_v3/YouBike_Proposal_OnePage.md`)

This was not our first idea. On 29 November 2026 the plan was to predict the 2026-27 Champions League ([UCL] `20_validation/repo/PROPOSAL.md`). Later that evening the first YouBike proposal was written ([YB] `00_inbox/YouBike_Term_Project_Proposal.md`).

Our files do not record why we switched. The team gives this reason: we switched to a teammate's proposal. Public Taipei data with 7.4 million records fit a team of three and the course's big-data and Spark requirements better than a one-person football prediction project. The files do show how the two ideas differed. The football plan used 31,307 matches and was written for one person ([UCL] `logs/FINAL_REPORT.md`, `10_blind/brief.md`). The YouBike data has 7,388,479 rows [F], and the project is for a team of three ([YB] `10_blind/brief.md`).

## 2. Data gathering

We used four public datasets for the main pipeline, and two more for the final H2 and the exploratory H3. All have the Open Government Data License v1.0 [D] [S].

| Dataset | What it gives | Why we need it | Size |
|---|---|---|---|
| Transfer trips 2023, data.gov.tw 169174 | Rent hour, two station names, duration | The trips themselves | 12 files, 7,388,479 rows [F] |
| YouBike 2.0 stations: Taipei (data.gov.tw 137993) and New Taipei | Station ID, name, location | To turn names into IDs and places | 3,459 stations (`data/processed/stations.parquet`) |
| Hourly weather, CWA station 466920 | Rain for each hour, with trace rain | To find rainy and dry hours | 8,760 hours [HR] |
| Government office calendar 2023, data.gov.tw 14718 | Workdays and days off | To separate commuting days from other days | 365 days, 116 of them days off [HR] |
| Taipei zoning map, data.gov.tw 156197, version of 1 April 2026 | Land-use zone of each area | To label stations as work/school, residential or mixed for H2 v2 | 15,518 polygons in the detailed plan [S] |
| CWA hourly rain, 17 gauges, from CODiS | Rain for each hour at each gauge | To give each station its nearest gauge (exploratory H3) | 204 gauge-month files [S] |

The trips contain no rider ID [D]. Every downloaded file has a SHA-256 hash in `data/manifest.json`. After the zoning and gauge files were added (`f849fc8`), `ybp verify` checked 233 of 233 files on 15 December [S].

## 3. Cleaning

We read 7,388,479 rows and kept 7,386,834 [CR].

| Rule | Rows dropped [CR] |
|---|---:|
| Missing field | 7 |
| Shorter than 30 seconds | 185 |
| Longer than 6 hours | 1,453 |
| Unreadable time or duration | 0 |
| Outside 2023 | 0 |
| Same station, under 60 seconds | 0 |

We fixed two larger problems.

**Return time.** The published return time repeats the rent hour in every row [CR]. A ride that started at 8:50 and lasted 40 minutes would still show 8:00. We rebuilt the return hour: rent hour, plus 30 minutes, plus the duration, rounded down to the hour. We add 30 minutes because the rent minute is not published, so we assume the middle of the hour [M].

**Station names.** The trips have names, not IDs. We matched 2,298 distinct names [CR]:

| Method | Names | Trip ends |
|---|---:|---:|
| Alias (a list we made by hand) | 6 | 69,872 |
| Exact | 2,253 | 14,547,644 |
| Wildcard (a character was lost as "?") | 7 | 22,621 |
| Fuzzy | 1 | 4,507 |
| Unmatched | 31 | 129,024 |

In total, 99.13% of trip ends matched, and 98.28% of trips matched at both ends. The other 127,383 trips count in city totals but not in station analysis [F].

We kept 16,699 exact duplicate rows. The audit found that they look like chance matches, because times are only given to the hour ([A] DATA-2).

## 4. Adding fields

This is one real trip from 11 January 2023. It is data row 488,456 of `data/raw/trips/youbike_transfer_2023-01.csv`, and the matching row in `data/processed/trips/month=2023-01/`.

**Before**

| 借車時間 (rent time) | 借車站 (from) | 還車時間 (return time) | 還車站 (to) | 租借時數 (duration) | 借車日期 (date) |
|---|---|---|---|---|---|
| 2023-01-11T08:00:00+08:00 | 汀州思源街口東南側 | 2023-01-11T08:00:00+08:00 | 敦化基隆路口 | 00:42:38 | 2023-01-11 |

**After**

| Field | Value | Where it comes from |
|---|---|---|
| `rent_hour` | 2023-01-11 08:00 | Raw file |
| `return_hour` | **2023-01-11 09:00** | 08:00 + 30 min + 42 min 38 s = 09:12, rounded down |
| `duration_s` | 2558 | Text turned into seconds |
| `origin_name`, `dest_name` | Same two names | Raw file |
| `origin_id` | 500106002 | Station list |
| `dest_id` | 500101123 | Station list |
| `split` | learn | Date |
| `day_type` | workday | Calendar |
| `period` | am_peak | Hour |
| `hour_of_day` | 8 | Hour |
| `precipitation_mm` | 0.0 | Weather |
| `is_rainy` | False | Weather |
| `is_dry` | False | Weather |

The last two lines look strange, but they are right. No rain was measured in this hour. The hour is still not "dry", because a dry hour needs no rain and no trace in that hour and the two hours before [M].

## 5. Four datasets into one master trip table

| Step | Join key | Result |
|---|---|---|
| Station list to trips | Station **name**, matched to a station ID. Once for the start, once for the end | `origin_id`, `dest_id` |
| Calendar to hours | **Date** | Workday or day off for each hour |
| Weather to hours | **Hour**, after moving each weather row to the hour it covers | Rain for each hour |
| Hours to trips | **Rent hour** = `hour_start`. Many trips to one hour | Split, day type, period and rain on every trip |
| Zoning labels to trips | **Station ID**, once for the start and once for the end | `origin_landuse`, `dest_landuse` (empty outside Taipei City) |
| Nearest gauge to trips | **Start station ID** to its gauge, then **gauge and rent hour** to that gauge's rain | `origin_gauge_id`, `rain_local_mm`, `is_rainy_local`, `is_dry_local` |

Sources: `src/youbike_patterns/organize/runner.py`, `organize/hours.py`, `organize/local_context.py`, `cleanse/station_names.py`, `cleanse/weather.py`. The last two joins were added in PR #2 (`352a823`). They read the committed labels and gauge assignments and do not recompute them.

The master table has 7,386,834 rows, one for each kept trip. It is stored as Parquet in 12 monthly parts (`data/processed/trips/`). Station locations stay in their own table and are joined by station ID when needed.

## 6. Spark MapReduce

We turn each trip into small key and value pairs. For example: "this station, this hour, one departure". Spark groups equal keys and adds the values. One pass over the trips gives three tables [M].

| Table | Key | Value | Rows | Used for |
|---|---|---|---:|---|
| `hourly_rentals` | Hour | Trips | 8,760 | H3 |
| `station_hour` | Station, hour | Departures, arrivals | 4,620,909 | H1 |
| `od_pairs` | Split, day type, period, start, end | Trips | 938,862 | H4 |

Row counts are from `data/processed/counts/*.parquet`. Spark itself returns 7,759 hours with rentals. We add the other 1,001 hours as 0 (`audit/recomputed/r_spark.json`).

To check the counts, we repeated them with Spark DataFrames and with pandas. There were 0 mismatched keys ([A] SPARK-1). Our RDD version is slower: 1,915 seconds against 55 for the full year ([A] SPARK-1). We kept it because it shows the map and reduce steps.

Spark ran on one computer in local mode [C]. We did not use a Hadoop cluster.

## 7. Mining and validation

We learn patterns on January to June, check them on July to September, and decide on October to December [M].

**H1: station types.** Each station has 72 numbers: 18 hours, departures and arrivals, workdays and days off. k-means groups stations with similar numbers. We used 4 groups and stations with at least 100 trip ends per month on average [M].

- Result: 1,222 stations. AM-arrival 257, balanced 320, PM-arrival 355, rental-heavy 290 [F].
- Check: we grouped October to December separately and compared. The agreement score (ARI) is 0.929, where 1 is perfect. Data with no real types reaches 0.471 at most [F].
- Second check: with whole days split 80/10/10, ARI is 0.898 [F].

**H2: morning and evening destinations.** The first test (v1) was circular, so we withdrew it. Section 8 explains why. The new test (v2) labels each Taipei City station only from the zoning map, within 150 m. The labels are 474 work/school, 526 residential and 826 mixed [P2]. The rules were committed before any trip data was read for it (`8e7d574`), and the test was run once [H2v2].

- Result: on workdays, morning trips end at work/school stations 14.03 points more often than evening trips (Delta_W). Evening trips end at residential stations 16.12 points more often than morning trips (Delta_R). This uses 1,305 stations, 255,861 morning and 311,175 evening trips [H2v2].
- Check: each half must pass four conditions. Holm-adjusted p at most 0.05 against a volume-matched null, a 95% interval above 0, at least 2 points, and above the 95th percentile of a shuffled-label null. Both halves pass all four [H2v2].
- Second check: July to September gives +14.73 and +16.48, and also passes [H2v2].
- Sensitivity: every pre-registered sensitivity analysis passes. Without the NTU main campus, Delta_W falls to +9.95 and still passes [H2v2].
- Outside check: across 12 districts, telecom day/night population agrees weakly with the labels, in the expected direction. None of the correlations is significant [EX].

**H3: rain.** We compared each rainy hour with dry hours at the same time of day and the same day type, within 14 days [M].

- Result: rentals were 62.6% lower. The 95% interval is 70.0% to 52.8% lower. This uses 96 rainy hours on 21 days [H3].
- Check: we compared dry hours with other dry hours. The difference was only -0.7% [H3].
- Second check: the audit used a negative binomial model. Rentals in rainy hours were 0.44 times those in other hours, with an interval of 0.36 to 0.55 ([A] H3-4). This model is on the audit branch, not on `main`.
- Exploratory check: each station got its nearest rain gauge instead of one gauge for the city. The pooled change is -64.0%, with an interval of -70.6% to -55.2% [NG]. We planned it after the main result was known, so it is EXPLORATORY and cannot change the verdict.

**H4: routes.** We counted trips for each pair of stations and measured the share of the busiest 10% of pairs.

- Result: they carry 78.4% of trips, over 131,803 pairs [F].
- Check 1: if starts and ends were matched at random, they would carry 47.1% [F].
- Check 2: a gravity model knows station size and distance. It gives 74.4% [F]. Size and distance therefore explain most of the pattern. About 4.0 points remain [F].

**FP-growth.** This method finds conditions that often appear together in a trip, such as day type, weather and duration.

- Result: 267 rules from January to June. 238 still hold in October to December [F].
- Example: off-peak trips between two rental-heavy stations in dry weather often last 20 minutes or more. In October to December this holds for 43% of such trips, 2.96 times the overall rate [F].
- Limit: the audit did not check these counts with separate code ([A], last table).

## 8. What we proved and what failed

| | Verdict [F] | In plain words |
|---|---|---|
| H1 | Supported | Four station patterns return in later months |
| H2 | **Supported (v2, pre-registered, zoning labels)** [H2v2] | Morning rides end more often in work and school zones, evening rides in residential zones. The first test (v1) was not valid and was withdrawn |
| H3 | Supported | Fewer transfer rides in rainy hours |
| H4 | Supported | A few routes carry most trips, mostly because of station size and short distance |

"Supported" means the pattern held in months we did not use to find it. It does not prove a cause.

**Why H2 failed.** We named a station type "office" because it had many morning arrivals. Then we asked whether morning trips end at "office" stations. The answer had to be yes.

The audit showed this with numbers ([A] H2-1):

| Labels | Work effect | Home effect |
|---|---:|---:|
| Our H1 types | +32.2 points | +30.1 points |
| The naming rule alone, no clustering | +37.2 points | +37.4 points |
| Shuffled labels, average of 200 runs (`audit/recomputed/r_cluster.json`) | 0.0 points | +0.1 points |

We first reported H2 as supported (`aec96fe`, 5 December). We withdrew it two days later (`b1a965e`, 7 December).

**How H2 v2 fixed it.** The new labels come from a source that knows nothing about trips: the city's zoning map [P2]. We wrote the rules and committed them before reading any trip data for the test (`8e7d574`, 18:07 on 15 December). A fresh agent that had not written the script ran it once, at 22:02 [H2v2]. A separate reviewer then recomputed both effects with its own script and got the same numbers [V]. The result is smaller than the circular one: +14.03 and +16.12 points, against +32.2 and +30.1 [H2v2] ([A] H2-1). It is an association at zoning level. It does not show why people ride.

## 9. Difficulties

The full list is in `difficulties.md`.

| Problem | Impact | How we handled it |
|---|---|---|
| Return time repeats the rent hour [CR] | No arrival times | Rebuilt it from the duration |
| Names instead of IDs [CR] | No locations | Alias, exact, wildcard and fuzzy matching. 0.87% of trip ends stay unmatched |
| Trace rain coded as -9.8 [HR] | Drizzle could count as dry | 806 trace hours are neither rainy nor dry |
| Holidays and make-up workdays [HR] | 17 weekdays off and 6 working weekend days | Used the official calendar |
| Spark on Windows ([YB] `40_v2_audit/spark_out/spark_smoke_results.json`) | Parquet writing failed and RDD jobs crashed | pyarrow for files, a newer PySpark, plain Python mappers |
| No natural number of types [F] | k = 4 is not given by the data | Called it our choice and showed k = 2 next to it |
| Weak pass mark for H1 [F] | Data with no types reaches 0.471, close to our 0.5 mark | Compared the result with null data |
| Circular H2 ([A] H2-1) | The first result meant nothing | Withdrew it. Pre-registered a zoning-based test and ran it once: supported [H2v2] |
| Hard zoning codes [P2] | The Dunhua corridor was classed "other". The telecom check flagged it first | A second reading of the code table moved it to commercial on the zoning regulation (A19) |
| Zoning map only from April 2026 [S] | The trips are from 2023 | Used it and listed the gap as a limit |
| OSM check blocked [EX] | The ohsome v1 API shut down, Overpass failed, and the computer ran low on memory | NOT_DETERMINABLE. Kept as future work |
| One rain gauge for the city (`research/rain_gauges/gauge_summary.csv`) | It also records rain in only 25% of Nangang's rainy hours | Ran a nearest-gauge version as exploratory: -64.0% [NG] |
| Missing config on `main` (`ba10d19`) | `main` could not rebuild its own H1 tag table | Added the four missing station-name keyword lists |
| Concentration alone proves little [F] | Random matching already gives 47.1% | Added a gravity model |
| AI tools can be wrong ([A] H2-3; `764dbad`) | Wrong numbers could enter the report | Recomputed from raw files with separate code |

## 10. What we achieved after overcoming them

- A pipeline that runs from download to report with one command, `ybp run` (`README.md`).
- A clean table of 7,386,834 trips, with every dropped row explained [CR].
- MapReduce counts that match two other methods exactly ([A] SPARK-1).
- Results that can be repeated. The audit ran the pipeline again from raw data on another day and got the same reported numbers ([A] summary).
- Four supported hypotheses, each compared with a baseline [F].
- A wrong result that we found and removed ourselves (`b1a965e`), then replaced with a pre-registered test that passed [H2v2].
- A pipeline that reproduces the final H2 and the exploratory H3 exactly, checked by a test (`d0fca54`).
- 101 tests passed, 0 failed (pytest, run on 15 December 2026, before PR #2 was merged).

## 11. Final results

October to December 2023.

| Result | Value | Baseline | Source |
|---|---|---|---|
| Trips analysed, full year | 7,386,834 | 7,388,479 read | [F] |
| H1 agreement between periods (ARI), k = 4 | 0.929 | 0.471, best of data with no types | [F] |
| H1 with k = 2 | 0.990 | NOT_DETERMINABLE. No null is reported for k = 2 | [F] |
| H2 Delta_W, work/school (v2) | +14.03 points (+13.69 to +14.36) | Shuffled-label 95th percentile +3.05 | [H2v2] |
| H2 Delta_R, residential (v2) | +16.12 points (+15.84 to +16.39) | Shuffled-label 95th percentile +2.69 | [H2v2] |
| H3 change in rainy hours | -62.6% (-70.0% to -52.8%) | -0.7%, dry against dry | [H3] |
| H3 with the nearest gauge (EXPLORATORY) | -64.0% (-70.6% to -55.2%) | -1.3%, dry against dry | [NG] |
| H4 share of the top 10% of pairs | 78.4% | 74.4% gravity, 47.1% random | [F] |
| H4 share of the top 1% of pairs | 44.9% | 35.3% gravity, 13.9% random | [H4] |
| FP-growth rules that still hold | 238 of 267 | None | [F] |

The busiest route of the year runs from MRT Jiantan Station Exit 2 to Bailing Elementary School, with 26,214 trips (`reports/tables/h4_top_corridors.csv`).

## 12. Limits and future work

**Limits**

- The data has only rides after an MRT or bus trip. It does not show all YouBike use [M].
- Return hours are estimates [M].
- Station locations come from a 2026 list, not a 2023 list [D].
- k = 4 is our choice. Without an activity threshold, H1 fails: real data gives 0.702 and data with no types gives up to 0.945 (`docs/h1_notes.md`).
- The main H3 uses one rain gauge for the whole city [M]. The nearest-gauge version is exploratory only [NG].
- The zoning map is from April 2026, while the trips are from 2023. No 2023 version was found [S].
- H2 v2 shows an association at zoning level. Zoning says what land may be used for, not what it is used for. Hospital land counts as "other" [P2].
- The telecom check of the labels is weak: 12 districts and no significant correlation [EX].
- GitHub cannot prove that the H2 v2 rules came before the run, because both were pushed together (deviation P1, publication order) [S].
- The July to September rain result (-70.1%) includes 3 August 2023, when no bikes were rented in service hours. Without that day it is -55.7% ([A] H3-3; `e6c1138`).
- The pass marks and the first results are in the same commit, `aec96fe`. Git cannot prove which came first.
- All results are associations, not causes.

**Future work**

| Work | Status [S] | What is left |
|---|---|---|
| OpenStreetMap check of the labels for 2023 | NOT_DETERMINABLE | An ohsome v2 account key, or a dated OSM extract. Write the OSM labelling rule before running the coverage gate [EX] |
| Analysis notebooks | NOT_STARTED | Write them |
| LaTeX final report | NOT_STARTED | Write it, due 8 January 2027 |
| Spark counts on the new master table | Reused in PR #2, not rerun | Rerun `ybp analyze --task counts` |

Audit suggestions that are not on `main` yet: the negative binomial rain model, a fixed list of package versions, and a measure of which routes are busier than expected [S].

## 13. Lessons learned

1. **Check the data before planning.** The return-time problem broke the first plan. We found it on the first day of data checks ([YB] `30_data_check/DATA_CHECK.md`).
2. **Labels must not come from the thing we test.** That was the H2 mistake ([A] H2-1).
3. **A pass mark needs a baseline.** Our ARI mark of 0.5 looked strict until data with no types reached 0.471 [F].
4. **Ask what a simple model would give.** The gravity model explains most of H4 [F].
5. **Write the rules first, and publish them first.** The original H2 pre-registration (`ec0032e`) was written before the zoning files were opened. The v2 amendments were written after the zoning files were opened and the zoning code table was built, but before any trip data was read for H2. Every change is logged in `research/h2_landuse/preregistration_v2_DRAFT.md`. v2 was committed at 18:07 and run at 22:02, but pushed only with the results at 22:10. Next time we push the rules before the run, so that GitHub can prove the order (deviation P1, publication order) [S].
6. **Say what is a choice.** k = 4 is useful, but the data did not choose it [F].
7. **Check AI output against the raw data.** Separate checks found errors in our own audit notes as well as in the first results ([A] H2-3; `764dbad`). We used AI coding assistants (Claude Code) to help write code and draft documents. All design decisions were made by the team, and every reported number was recomputed from the raw data with separate code. For H2 v2, one agent wrote the scripts and a fresh agent ran each once. A separate reviewer (Claude, chat assistant) recomputed Delta_W and Delta_R with its own script and got the same numbers [V].
