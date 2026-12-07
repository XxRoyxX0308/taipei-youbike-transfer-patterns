# Data dictionary

All derived tables are Parquet (zstd) and readable by pandas, pyarrow and Spark.
Timestamps are naive local time (Asia/Taipei, UTC+8) and stored as `TIMESTAMP_NTZ`.

## Raw (`data/raw/`)

| File | Content |
|---|---|
| `trips/youbike_transfer_YYYY-MM.csv` | One row per rental; Chinese headers: 借車時間 (rent time), 借車站 (rent station), 還車時間 (return time), 還車站 (return station), 租借時數 (duration `HH:MM:SS`), 借車日期 (rent date) |
| `stations/youbike2_taipei.json` | Taipei YouBike 2.0 live feed (`sno`, `sna`, `snaen`, `sarea`, `latitude`, `longitude`, ...) |
| `stations/youbike2_new_taipei.json` | New Taipei YouBike 2.0 API, all pages merged (`sno`, `sna`, `lat`, `lng`, ...) |
| `weather/cwa_466920_YYYY-MM.json` | CODiS hourly observations for one month |
| `calendar/dgpa_office_calendar_2023.csv` | 西元日期 (date), 星期 (weekday), 是否放假 (2 = day off, 0 = workday), 備註 (note) |

## Interim (`data/interim/`)

**`trips/month=YYYY-MM/from-YYYY-MM.parquet`**: cleansed trips

| Column | Type | Description |
|---|---|---|
| `rent_hour` | timestamp | Rent hour (published truncated to the hour) |
| `return_hour` | timestamp | Derived: `floor(rent_hour + 30 min + duration)` |
| `return_hour_reported` | timestamp | Published return time (audit only; repeats the rent hour) |
| `duration_s` | int32 | Rental duration in seconds |
| `origin_name`, `dest_name` | string | Normalised station names |
| `origin_id`, `dest_id` | string | Matched YouBike station ID (`sno`); null if unmatched |

**`stations.parquet`**: `station_id`, `name`, `name_en`, `city`, `district`,
`district_en`, `address`, `latitude`, `longitude`, `capacity`, `active`.

**`weather_hourly.parquet`**: `hour_start`, `precipitation_mm`, `is_trace`,
`precipitation_hours`, `temperature_c`, `relative_humidity`, `wind_speed_ms`, `is_missing`.

**`calendar.parquet`**: `date`, `is_day_off`, `note_zh`.

**`station_name_map.csv`**: every distinct raw name, its match (`station_id`, `method`,
`score`, `candidate_name`, `ambiguous`) and trip volumes. Use it to curate
`configs/station_aliases.csv`.

**`cleansing_report.json`**: row accounting per file and in total, and station-matching
coverage: the trip-end match rate, the both-ends match rate and `unmatched_trips` (trips
whose origin, destination or either end has no station ID; station-level analyses skip
them).

## Processed (`data/processed/`)

**`hours.parquet`**: one row per hour of 2023

| Column | Description |
|---|---|
| `hour_start`, `date`, `month`, `hour_of_day`, `weekday` | Time keys |
| `is_day_off`, `day_type` | From the DGPA calendar: `workday` / `day_off` |
| `split` | `learn` / `validate` / `test` |
| `period` | `am_peak` (07-10), `pm_peak` (17-20), `off_peak` |
| weather columns | As in `weather_hourly.parquet` |
| `is_rainy` | precipitation >= 0.5 mm |
| `is_dry` | no rain or trace in this hour and the 2 hours before |
| `rain_intensity` | `0.5-2 mm`, `2-5 mm`, `5-10 mm`, `>=10 mm`, or empty |
| `is_typhoon_day` | a CWA sea or land typhoon warning was in effect at some time that day |
| `is_work_suspension_day` | Taipei City suspended work and classes that day |

**`trips/month=YYYY-MM/part-0.parquet`**: interim trips joined with the rent-hour
context (`split`, `day_type`, `period`, `hour_of_day`, `precipitation_mm`, `is_rainy`,
`is_dry`) and station districts (`origin_district`, `dest_district`).

**`stations.parquet`**: station attributes, 2023 `departures` / `arrivals`,
`used_in_2023`, and name tags `tag_campus`, `tag_mrt`, `tag_park`, `tag_hospital`,
`tag_market`.

**`counts/*.parquet`**: Spark MapReduce outputs (see the methodology):
`hourly_rentals`, `station_hour`, `od_pairs`, `daily_destinations`.

**`station_types.parquet`**: H1 output per station: `type_id`, `type_label`,
`role_group` (`work_or_study` / `home` / `other`), `learn_trip_ends`, `test_type_id`,
`keeps_type_in_test`, coordinates and names.

## Reports (`reports/`)

| Path | Content |
|---|---|
| `FINDINGS.md` | Generated summary with verdicts, tables and figures |
| `metrics/*.json` | Machine-readable results per analysis |
| `tables/*.csv` | Table view behind every figure |
| `figures/*.png` | Static figures |
| `maps/*.html` | Interactive Leaflet maps (station types, corridors) |
