# Analysis plan: H3 with the nearest rain gauge (EXPLORATORY)

**Status: written 2026-12-15, NOT RUN.** No rentals were read for this plan.

## 1. Purpose and status

This checks whether the H3 result holds when each station uses its nearest rain gauge instead of 466920.

- **The current citywide H3 stays the main result.** Nothing here can change its verdict.
- **This analysis is EXPLORATORY**, because the Oct–Dec result is already known (-62.6%, 95% interval -70.0% to -52.8%). Every table, figure, file and sentence that reports it must carry that word.
- It has no pass or fail. Only the pooled estimate supports a conclusion; per-area numbers are descriptive.

## 2. Data

| Input | Source |
|---|---|
| Hourly rain | `codis_hourly_precip_2023.csv` (17 gauges, 13 of them used) |
| Station to gauge | `station_to_gauge.csv` (1,222 typed stations) |
| Rentals | Departures in `data/processed/counts/station_hour.parquet`. **Not opened yet** |
| Hour, day type, split | `data/processed/hours.parquet` |

An **area** is the set of stations that share a nearest gauge. An area's rentals in an hour are the sum of its stations' departures, with 0 where a station has no row.

## 3. Rainy, dry and missing hours

Rules are applied to each area and hour. "Nearest" is the area's gauge.

| Type | Rule |
|---|---|
| **Missing** | Either gauge has a missing value in that hour. The hour is excluded |
| **Rainy** | Nearest gauge ≥ 0.5 mm |
| **Dry** | In that hour **and** each of the 2 hours before: nearest gauge = 0.0 mm, **and** 466920 shows no rain and no trace |
| **Neither** | Everything else. Not used |

- **Missing codes.** -9.5 is the fault code. It does not occur in our 2023 files, where gaps are coded -999.5 and -999.6. So **every negative value except -9.8**, and every blank, counts as missing.
- **Trace (-9.8)** is never dry and never rainy, at either gauge.
- **A missing value in the 2 hours before** means the hour cannot be confirmed dry, so it is not dry. A rainy hour only needs its own hour to be present.
- **Why 466920 is in the dry rule:** automatic gauges do not report trace rain, so on their own they would count drizzle as dry.

## 4. Matching

Same as the current H3, within each area: service hours 06:00 to 24:00; same hour of day, day type and split; dry hours within 14 days either side; at least 3 dry matches.

## 5. Pooled estimate

1. For each matched rainy area-hour: `log((rentals + 1) / (mean matched dry rentals + 1))`.
2. Average these within each area.
3. Average the areas, weighted by each area's share of **Jan–Jun** rentals. Report `exp(result) - 1`.

**The weights use rental volumes only, never rain outcomes.** An area's weight is its total Jan–Jun departures over all hours, divided by the total for all areas. Rainy and dry hours are not separated when computing it, and no rain effect is looked at. The same weights are used for learn, validate and test, and for versions B and C. Weighting does not change the status of this analysis: it stays **EXPLORATORY**.

Fixed weights stop wet areas from dominating. Nangang has about three times as many rainy hours as 466920's area, but far fewer stations. They also keep tiny areas such as C0A980 (4 stations) from counting as much as large ones.

**Uncertainty:** resample whole calendar dates for the whole city, keeping all areas together, 2,000 times with seed 42. Use the 95% percentile interval. If an area has no rainy hour in a resample, rescale the remaining weights. Dates are shared because nearby gauges record the same storms.

## 6. What will be reported

Three versions side by side, for learn, validate and test:

| Version | Stations | Gauge | Dry rule |
|---|---|---|---|
| A. Current H3, as published | All | 466920 | Current |
| B. Comparison | 1,222 typed | 466920 for every area | New |
| C. Nearest gauge | 1,222 typed | Nearest | New |

B and C use the same stations, weights and dry rule, so **C minus B is the effect of changing the gauge**. A minus B mixes the other changes and is not interpreted.

Also reported:
- The dry-against-dry placebo for B and C, as in the current H3.
- Validate with and without 2023-08-03. The audit found no rentals at all in that day's service hours, which looks like a system outage (finding H3-3).
- Per area, labelled descriptive: stations, rainy hours, rainy days and effect, with no verdict or ranking.

## 7. Check before running

Count the rainy hours that still have at least 3 dry matches, per area, from rain data only. The new dry rule is stricter, so some may drop out. Report the number lost. Do not loosen the rule to recover them.

## 8. Limits

- 466920 can miss drizzle that falls only in another part of the city, so some drizzle hours may still count as dry.
- 117 stations are more than 3 km from their nearest gauge.
- Rain is measured at the gauge, not at the dock.
- Any result is an association.

Any change after this plan is committed must be logged here with its date and reason.
