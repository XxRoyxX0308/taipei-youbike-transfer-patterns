# How the H2 test changed

**H1 types.** H1 grouped stations with k-means on 72 values describing when trips start and end. The code then named each group from its arrival times: mostly morning arrivals became "office", mostly evening arrivals became "residential" (`label_types()` in `analysis/station_types.py`).

**The first H2 test.** It asked whether morning trips end at "office" stations more than evening trips do. The result was +32 percentage points, and +30 for the evening and residential half.

**The problem.** The audit of 6 December 2026 found the test was circular. "Office" already meant "more morning arrivals", so the test measured its own definition. Three checks showed it:

| Labels used | Effect on the test split |
|---|---|
| H1 types, as first reported | +32 points |
| The naming rule alone, without clustering | +37 points |
| The same labels shuffled between stations | About 0 |

A separate check using stations named after schools gave +0.8 points, no better than random sets of stations.

**What we did.** On 7 December we withdrew H2 and gave the H1 types neutral names in the reports, such as "AM-arrival" and "PM-arrival". A replacement test had been pre-registered on 6 December, before any zoning data was opened.

**The new test.** Stations are now labelled from the city's zoning map: work/school, residential or mixed. On 15 December we drafted amendments and computed the labels without reading any trip data. The earlier results had been seen by then, and the draft says so. The new test has not been run.

**Lesson.** Labels used to test a hypothesis must come from data that is independent of the outcome.

Sources: `audit/02_findings.md` (H2-1, H2-2) and `audit/05_h2_preregistration.md` on `audit/review-v2`; commits `ec0032e`, `b1a965e` and `d6e5b12`.
