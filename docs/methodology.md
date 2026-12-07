# Methodology

This document explains how each hypothesis is tested and why the tests are designed the
way they are. Every threshold mentioned here is defined in
[`configs/pipeline.toml`](../configs/pipeline.toml); the generated results are in
[`reports/FINDINGS.md`](../reports/FINDINGS.md).

## Scope: patterns, not predictions

The dataset contains every 2023 YouBike 2.0 rental in Taipei that began shortly after
the rider tapped out of the MRT or a bus (a "transfer" rental). The project describes
where and when these trips happen and checks four hypotheses about them. It does not
build forecasting models.

Because every trip starts right after public transport, departures concentrate at MRT
exits and bus stops, while arrivals are spread over the city. Several design choices
below follow from this.

## Learn / validate / test

| Split | Months | Used for |
|---|---|---|
| Learn | Jan-Jun 2023 | Fitting: station types, FP-growth rules, the matching design |
| Validate | Jul-Sep 2023 | Choosing between options (e.g. the number of station types) |
| Test | Oct-Dec 2023 | The final verdict on each hypothesis, evaluated once |

Pattern mining is prone to finding structure that is really noise. Splitting by time
guards against that: a pattern counts only if it reappears in months that played no
part in finding it. Hypothesis verdicts are decided on the test split with criteria
that were fixed in the configuration beforehand.

**Stability check: whole-day split.** Month blocks mix two things: other days and
another season. Validate (Jul-Sep) holds the summer break and most typhoons. As a
check, H1 is repeated on an **8/1/1 whole-day split**. Within every month and day type,
whole days are shuffled with the project seed and cut 80 / 10 / 10%, so every part
covers every season and the trips of one day stay together. This split never decides
a verdict (`[day_split]` in the configuration).

## Data preparation

**Return hour.** Rent times are published truncated to the hour, and the published
return time simply repeats the rent hour (it equals the rent hour on every row). The
proposal therefore derives the return hour from the duration. With the rent minute
unknown and assumed uniform within the hour, the most likely return hour is

```
return_hour = floor(rent_hour + 30 min + duration)
```

A 20-minute trip most likely ends in the rent hour and a 40-minute trip in the next
hour. Using `floor(rent_hour + duration)` would place returns systematically too early.

**Station names.** Trips identify stations only by Chinese name. Names are normalised
(Unicode NFKC, `臺`/`台`, `-`/`_`, whitespace) and matched to the YouBike 2.0 station
lists in this order: curated alias, exact match, wildcard for characters lost as `?` in
the source files, fuzzy match (similarity >= 0.90 and identical lane/house numbers), then
unmatched. The station lists are current snapshots, so stations closed or renamed since
2023 can remain unmatched. Matching statistics are written to
`data/interim/cleansing_report.json` and `data/interim/station_name_map.csv`.

**Cleansing rules.** Rows are dropped for missing fields, unparseable times or
durations, timestamps outside 2023, durations under 30 s, same-station returns under
60 s (docking retries) and durations over 6 h. Every dropped row is attributed to
exactly one rule, and the counts must add up to the rows read.

**Day types.** Workdays and days off come from the official DGPA government office
calendar, which handles make-up workdays and bridge holidays that a weekday/weekend
split would get wrong.

**Weather.** CWA station 466920 (Taipei) reports hourly precipitation labelled by the
*end* of the hour; each record is re-keyed to the hour it covers. A trace of rain
(`-9.8`) is recorded as 0 mm with a trace flag.

## Spark MapReduce counts

Four counting jobs run on Spark (local mode, CPU) in explicit `map -> reduceByKey`
form, and their outputs feed every analysis:

| Job | Key | Value |
|---|---|---|
| `hourly_rentals` | rent hour | rentals |
| `station_hour` | (station, hour) | (departures, arrivals) |
| `od_pairs` | (split, day type, period, origin, destination) | trips |
| `daily_destinations` | (date, period, destination) | trips |

The mapper functions are plain Python and are unit-tested against a pure-Python
reference implementation as well as on Spark.

## H1 - Stations form a few stable usage types

1. **Profiles.** For each station and split: average trips per day by hour (06:00-24:00),
   for departures and arrivals, on workdays and days off (72 values). The profile is
   normalised to sum to one, so it captures *how* a station is used rather than how
   busy it is. Stations need at least 100 trip ends per month of the split. This
   threshold was fixed before any sweep. The results at 0, 50, 200 and 500 are reported
   next to it, and none of them is picked as "best".
2. **Transform.** Square root of the shares (Hellinger), so Euclidean k-means compares
   distributions properly.
3. **k = 4 is a modelling choice, not a discovery.** It is the smallest k that separates
   the AM-arrival and PM-arrival ends of the low-rental stations. Both silhouette and
   validate stability are highest at k = 2, and the gap statistic does not settle on any
   k, so k = 2 is reported next to k = 4. k = 2 only splits transit hubs from all other
   stations, which does not describe the usage types H1 is about. For every k from 2 to 8, the table shows the learn silhouette and the
   stability on Jul-Sep. Stability means the types learned on Jan-Jun are applied to
   Jul-Sep profiles and compared with an independent k-means fit on Jul-Sep (adjusted
   Rand index, ARI, and NMI). The first version chose k by the highest validate ARI,
   with near-ties going to the higher silhouette. That rule was dropped because k = 4
   won only through the tie tolerance.
4. **Test.** On Oct-Dec, H1 holds if ARI >= 0.5 and at least 70% of stations keep their
   learned type. The same comparison on the whole-day split is reported as a stability
   check.
5. **Naming.** Types are named from their centroids: departure-dominated ->
   *transit hub*; day-off-heavy -> *leisure*; workday AM arrivals >= 1.25x PM arrivals
   -> *office* (or *campus* when school-named stations are over-represented 2x);
   PM arrivals >= 1.25x AM arrivals -> *residential*; otherwise *mixed*. Types other
   than transit hubs with at least 25% departures get a *(two-way)* qualifier (e.g.
   residential areas next to an MRT exit). The name tags (campus, MRT, park, hospital,
   market) come from station names only, so they are an independent check on the
   clustering.

## H2 - Morning riders head to offices and campuses; evening riders to homes

**Status: the first test is withdrawn as circular.** The station types are *named* from
their AM and PM arrival shares (see H1, step 5). H2 then measures that same AM/PM
contrast, so a positive result is built into the labels. Fixing the types on Jan-Jun and
testing on Oct-Dec does not remove this. A replacement test labels destinations from
land-use zoning only, using no trip counts and no clusters. It was pre-registered
before any zoning data was opened, and it is evaluated once on the test split. Until then, the verdict is "withdrawn". The first test is
described below because its numbers are still computed as a description.

On workdays, among AM-peak (07-10) and PM-peak (17-20) trips whose destination has a type
from the learn split:

* **work effect** = share of AM trips ending at office/campus types - same share for PM;
* **home effect** = share of PM trips ending at residential types - same share for AM.

Intervals come from a bootstrap over whole workdays. H2 holds if both effects have a
lower 95% bound above zero on the test split.

A third contrast uses **school-named stations**, a label that ignores ridership
entirely. On the test split it is about +1 pp, against about +30 pp for the type-based
effects.

## H3 - Riding drops in rainy hours compared with similar dry hours

* **Rainy hour:** >= 0.5 mm precipitation in the hour.
* **Dry hour:** no rain or trace in the hour and in the two hours before it.
* **Matching:** each rainy hour (06:00-24:00) is compared with dry hours of the same hour
  of day and day type, in the same split, within +/- 14 days (at least 3 matches).
* **Effect:** `exp(mean(log((rentals + 1) / (matched dry mean + 1)))) - 1`, with a
  bootstrap that resamples whole rainy days.
* **Placebo:** dry hours matched against other dry hours should show no change. This
  checks that the matching design itself is unbiased.
* **Verdict:** H3 holds if the upper 95% bound is below zero on the test split. Results
  are also broken down by rain intensity, period and day type.

**Sensitivity: typhoon days** (added after the first test-split evaluation; the verdict
is unchanged). Typhoons bring wind, warnings and closures as well as rain. On a
work-suspension day YouBike service is usually suspended too, yet the office calendar
still lists the day as a workday. The estimate is therefore repeated twice, each time
leaving some days out both as rainy hours and as dry controls:

* **without work-suspension days:** days on which Taipei City suspended work and
  classes (`configs/work_suspensions.csv`; in 2023 only 3 August, Typhoon Khanun, when
  the whole city logged 9 rentals);
* **without typhoon days:** every calendar day with a CWA sea or land typhoon warning
  in effect (`configs/typhoon_warnings.csv`, six typhoons and 26 days in 2023).

The test-split estimate barely moves (-62.6% to -63.6%). The validate estimate was
inflated by the suspension day: without it the change is -55.7% instead of -70.1%, and
the interval narrows from 37 to 16 percentage points.

## H4 - A few station-to-station trips carry a large share of all trips

Ordered station pairs (origin != destination) are counted per split. Concentration is
summarised by the share of trips carried by the busiest x% of pairs, the Gini
coefficient and the Lorenz curve.

Concentration could simply mean that some stations are busy. A **null model** therefore
redistributes the same number of trips with origin and destination chosen independently
(P(o, d) proportional to departures(o) x arrivals(d), no round trips), and computes the
same statistics on 20 multinomial samples. H4 holds on the test split if the top 10% of
pairs carry at least 50% of trips *and* more than every null sample. Stability across
splits is reported as the Jaccard overlap of the top-100 corridors and the Spearman
correlation of all pair counts.

**Robustness: gravity null** (added after the first test-split evaluation; the verdict
is unchanged). The independent null ignores distance: its trips average about 5 km,
while transfer trips average under 1 km. Beating it therefore shows mostly that people
ride short distances. A stronger null is a doubly constrained gravity model:

```text
T(o, d) = a(o) * b(d) * f(band(o, d))      (o != d)
```

* `a` and `b` make every station's departures and arrivals match the observed ones;
* `f` is a step function of straight-line distance over 100 m bands up to 5 km (one
  open band beyond), fitted on the learn split by tri-proportional fitting so the model
  reproduces the learn trip-length distribution, then held fixed;
* on validate and test only `a` and `b` are refitted, by iterative proportional fitting.

The gravity null reproduces the test trip-length distribution (mean 0.98 km against
0.96 km observed) and explains most of the concentration: the top 10% of pairs carry
74% of its trips against 78% observed. The difference is largest among the busiest
pairs (top 1%: 35% against 45%). These are specific corridors that carry more trips
than station sizes and distance alone predict.

## FP-growth association rules

Each trip becomes a transaction of six categorical items: period, day type, weather
(rain / dry / damp), origin type, destination type and duration band. Spark MLlib
FP-growth mines rules on the learn split (support >= 2%, confidence >= 30%, lift >= 1.2).
The rules are then re-scored on the test split, and only those that still meet the
thresholds are reported. The rules provide a data-driven cross-check of H2 and H3.

## Limitations

* **Selection.** Only transfer rentals are published, so the results describe transit
  riders' first or last mile, not all YouBike use.
* **Time resolution.** Hour-level timestamps blur the exact peak edges, and return hours
  are estimates.
* **Station list drift.** Coordinates come from a 2026 snapshot. Stations closed since
  2023 cannot be placed on maps (their trips still count in city-level totals).
* **Single weather station.** One station describes the whole city, and Taipei's
  rainfall can be local.
* **Typhoons and events.** Typhoon days stay in the main analyses; H3 reports a
  sensitivity analysis without them. Other events (concerts, marathons, MRT
  disruptions) are not modelled.
* **Post-hoc checks.** The H3 typhoon sensitivity and the H4 gravity null were added
  after the first test-split evaluation. They are reported next to the pre-registered
  verdicts and do not change them. The same holds for the H1 changes: k = 2 next to
  k = 4, the minimum-activity sweep and the whole-day split.
* **H2.** The first H2 test is withdrawn as circular. The pre-registered replacement
  uses zoning data current to January 2025, not 2023.
