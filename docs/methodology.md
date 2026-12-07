# Methodology

Every threshold below is defined in [`configs/pipeline.toml`](../configs/pipeline.toml);
the results are in [`reports/FINDINGS.md`](../reports/FINDINGS.md). The dataset holds
every 2023 YouBike 2.0 rental in Taipei that began right after an MRT or bus ride, so
departures concentrate at MRT exits and bus stops while arrivals spread over the city.

## Learn / validate / test

| Split | Months | Used for |
|---|---|---|
| Learn | Jan-Jun 2023 | Fitting station types, FP-growth rules, the gravity null |
| Validate | Jul-Sep 2023 | Checking stability before the test |
| Test | Oct-Dec 2023 | The verdict on each hypothesis, evaluated once |

A pattern counts only if it reappears in months that played no part in finding it.
Month blocks also mix "other days" with "another season", so H1 is repeated on an
**8/1/1 whole-day split** (days shuffled within each month and day type, fixed seed).
That split is a stability check only and never decides a verdict.

## Data preparation

* **Return hour.** Rent times are published truncated to the hour, and the published
  return time repeats the rent hour. With the rent minute assumed uniform,
  `return_hour = floor(rent_hour + 30 min + duration)` is the most likely return hour.
* **Station names.** Trips name stations only in Chinese. Names are normalised and
  matched to the station lists: curated alias, exact match, wildcard for characters lost
  as `?`, then fuzzy match (similarity >= 0.90 with identical numbers).
* **Cleansing.** Rows are dropped for missing fields, unparseable values, timestamps
  outside 2023, durations under 30 s or over 6 h, and same-station returns under 60 s.
  Every dropped row is attributed to one rule.
* **Day types** come from the official office calendar (make-up workdays, bridge
  holidays). **Weather** is CWA station 466920, re-keyed to the hour it covers.

## Spark MapReduce counts

Three counting jobs share one `map -> reduceByKey` pass over the trips:
`hourly_rentals` (rent hour), `station_hour` (departures and arrivals per station and
hour) and `od_pairs` (trips per split, day type, period and station pair). The mappers
are plain Python, tested against a pure-Python reference and on Spark.

## H1 - Stations form a few stable usage types

1. **Profiles.** Per station and split: trips per day by hour (06-24), departures and
   arrivals, workdays and days off (72 values), normalised to sum to one. Stations need
   at least 100 trip ends per month of the split; 0, 50, 200 and 500 are reported next
   to it, and none of them is picked as "best".
2. **k-means** on the square root of the shares (Hellinger distance).
3. **k = 4 is a modelling choice**: the smallest k that separates the AM-arrival and
   PM-arrival ends of the low-rental stations. Silhouette and validate stability are
   highest at k = 2, which only splits rental-heavy stations from the rest, so k = 2 is
   reported next to k = 4. Stability compares the learned types, applied to another
   split, with an independent k-means fit there (ARI, NMI).
4. **Test.** H1 holds if test ARI >= 0.5 and at least 70% of stations keep their type.
5. **Naming** from the centroid shares, in order: departures >= 65% of trip ends ->
   *rental-heavy*; departures >= 25% -> *balanced*; workday AM-peak arrivals >= 1.25x
   PM-peak -> *AM-arrival*; PM >= 1.25x AM -> *PM-arrival*; otherwise *mixed*. The names
   describe when a station is used, not what is there; whether AM-arrival stations are
   workplaces is left to the pre-registered zoning test. The code keeps its older labels
   (`type_label`: transit hub, office, residential, ...), which the FP-growth rules use.

## H2 - Morning riders head to offices and campuses; evening riders to homes

The first test is **withdrawn as circular**: the station types are named from their AM
and PM arrival shares, so comparing AM and PM trips that end at those types measures the
quantity that defined the labels. The replacement labels destinations from land-use
zoning only (no trip counts, no clusters). It was pre-registered before any zoning data
was opened and is evaluated once on the test split for the Jan 8 report.

## H3 - Riding drops in rainy hours compared with similar dry hours

* **Rainy hour:** >= 0.5 mm. **Dry hour:** no rain or trace in the hour and the two
  hours before.
* **Matching:** each rainy hour (06-24) is compared with dry hours of the same hour of
  day and day type, in the same split, within +/- 14 days (at least 3 matches).
* **Effect:** `exp(mean(log((rentals + 1) / (matched dry mean + 1)))) - 1`, with a
  bootstrap over whole rainy days.
* **Placebo:** dry hours matched against other dry hours should show no change.
* **Verdict:** H3 holds if the upper 95% bound is below zero on the test split.

## H4 - A few station-to-station trips carry a large share of all trips

Ordered station pairs (origin != destination) are counted per split and summarised by
the share of trips on the busiest x% of pairs and the Gini coefficient. Two null models
redistribute the same number of trips (20 multinomial samples each):

* **independent:** P(o, d) proportional to departures(o) x arrivals(d);
* **gravity:** `T(o, d) = a(o) b(d) f(distance band)`, which keeps every station's
  departures and arrivals and a distance decay (100 m bands up to 5 km) fitted on learn.

H4 holds if the top 10% of pairs carry at least 50% of trips and more than every
independent-null sample. The independent null implies 5 km trips while transfer trips
average under 1 km, so the gravity null is the stronger reference: it explains most of
the concentration, and the remainder points at specific corridors.

## FP-growth association rules

Each trip becomes six items (period, day type, weather, origin type, destination type,
duration band). Spark MLlib FP-growth mines rules on learn (support >= 2%, confidence
>= 30%, lift >= 1.2); only rules that still meet the thresholds on test are reported.

## Limitations

* Only transfer rentals are published: the results describe the first or last mile of
  transit riders, not all YouBike use.
* Hour-level timestamps blur the peak edges, and return hours are estimates.
* Station coordinates come from a current snapshot; stations closed since 2023 cannot
  be placed (their trips still count in city-level totals).
* One weather station describes the whole city, and Taipei's rain can be local.
* k = 2 next to k = 4, the activity sweep and the whole-day split were added after the
  first test-split evaluation; they are reported next to the verdicts and do not change
  them.
