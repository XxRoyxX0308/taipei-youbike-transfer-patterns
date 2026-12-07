"""Independent recomputation of the data-layer facts (audit agent A, DATA).

Reads data/raw/ directly and does NOT import youbike_patterns. Compares with the
pipeline outputs in data/interim/ and data/processed/ (trips, hours.parquet).

Usage:  python tests/audit/recompute/r_data.py   (writes audit/recomputed/r_data.json)
        from r_data import load; facts = load()
"""

from __future__ import annotations

import json
import re
import sys
import tomllib
import unicodedata
from collections import Counter
from pathlib import Path

import pandas as pd
import pyarrow as pa
import pyarrow.csv as pacsv
import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parents[3]
RAW = ROOT / "data" / "raw"
OUT = ROOT / "audit" / "recomputed" / "r_data.json"
MONTHS = [f"2023-{m:02d}" for m in range(1, 13)]
COLS = ["借車時間", "借車站", "還車時間", "還車站", "租借時數", "借車日期"]
EN = ["rent_time", "rent_station", "return_time", "return_station", "duration", "rent_date"]
DUR_RE = r"^(\d{1,3}):([0-5]\d):([0-5]\d)$"
PREFIX = "YouBike2.0_"
_WS = re.compile(r"\s+")


# ---------------------------------------------------------------- helpers
def norm(name: str) -> str:
    """Auditor's own normalisation: NFKC, strip prefix, 臺->台, drop whitespace."""
    s = unicodedata.normalize("NFKC", str(name)).strip()
    if s.startswith(PREFIX):
        s = s[len(PREFIX) :]
    return _WS.sub("", s.replace("臺", "台"))


def read_month(month: str) -> pd.DataFrame:
    t = pacsv.read_csv(
        RAW / "trips" / f"youbike_transfer_{month}.csv",
        read_options=pacsv.ReadOptions(encoding="utf-8"),
        convert_options=pacsv.ConvertOptions(
            column_types=dict.fromkeys(COLS, pa.string()), strings_can_be_null=True
        ),
    )
    df = t.to_pandas()
    assert list(df.columns) == COLS, df.columns
    df.columns = EN
    return df


def station_names_2026() -> set[str]:
    names = set()
    for f in ("youbike2_taipei.json", "youbike2_new_taipei.json"):
        for r in json.loads((RAW / "stations" / f).read_text(encoding="utf-8")):
            names.add(norm(r["sna"]))
    return names


def i(x) -> int:
    return int(x)


# ---------------------------------------------------------------- main recompute
def recompute() -> dict:
    stations = station_names_2026()
    res: dict = {"months": {}, "notes": []}
    kept_chunks: dict[str, list[pd.DataFrame]] = {}  # rent month -> [chunks in file order]
    name_vol_o: Counter = Counter()
    name_vol_d: Counter = Counter()
    dup_hour_hist: Counter = Counter()
    all_hour_hist: Counter = Counter()
    dup_mult: Counter = Counter()
    dup_dates: Counter = Counter()
    ret_dist: Counter = Counter()  # (rent_month, return_hour iso) -> count (kept rows)
    tot = Counter()

    for m in MONTHS:
        df = read_month(m)
        r: dict = {"rows": len(df)}
        r["null_any_field"] = i(
            df[["rent_time", "rent_station", "return_station", "duration"]].isna().any(axis=1).sum()
        )
        # --- a. duplicates
        dup = df.duplicated(keep="first")
        r["exact_dup_rows"] = i(dup.sum())
        r["unique_rows"] = len(df) - r["exact_dup_rows"]
        sizes = df[df.duplicated(keep=False)].groupby(EN, dropna=False).size()
        dup_mult.update(Counter(sizes.astype(int).tolist()))
        rent = pd.to_datetime(
            df["rent_time"].str.slice(0, 19), format="%Y-%m-%dT%H:%M:%S", errors="coerce"
        )
        hod = rent.dt.hour
        dup_hour_hist.update(hod[dup].value_counts().to_dict())
        all_hour_hist.update(hod.value_counts().to_dict())
        dup_dates.update(rent[dup].dt.strftime("%Y-%m-%d").value_counts().to_dict())
        same_raw = df["rent_station"].str.strip() == df["return_station"].str.strip()
        r["dup_same_station_share"] = round(float(same_raw[dup].mean()), 6) if dup.any() else None
        r["all_same_station_share"] = round(float(same_raw.mean()), 6)

        # --- c. durations
        parts = df["duration"].str.strip().str.extract(DUR_RE).astype("float64")
        dur = parts[0] * 3600 + parts[1] * 60 + parts[2]
        # near-duplicate test: within (rent_time, rent, return) groups, adjacent sorted
        # durations equal (diff 0) vs differing by exactly 1 s. Random coincidences give
        # roughly diff1 ~ 2 x diff0; double logging gives diff0 >> diff1.
        g = pd.DataFrame(
            {"t": df["rent_time"], "o": df["rent_station"], "d": df["return_station"], "s": dur}
        ).dropna()
        g = g.sort_values(["t", "o", "d", "s"])
        same_grp = (g[["t", "o", "d"]] == g[["t", "o", "d"]].shift()).all(axis=1)
        diff = g["s"].diff()
        r["adjacent_diff0"] = i((same_grp & (diff == 0)).sum())
        r["adjacent_diff1"] = i((same_grp & (diff == 1)).sum())
        r["adjacent_diff2"] = i((same_grp & (diff == 2)).sum())
        # all-pairs counts within (rent_time, origin, dest), plus how often each pair's two
        # rows are neighbours in raw file order (double logging -> twins adjacent)
        g = g.assign(idx=g.index.values)
        for lag, key in ((0, "pairs_diff0"), (1, "pairs_diff1")):
            other = g.assign(s=g["s"] - lag)
            pr = g.merge(other, on=["t", "o", "d", "s"], suffixes=("_a", "_b"))
            if lag == 0:
                pr = pr[pr["idx_a"] < pr["idx_b"]]
            r[key] = len(pr)
            r[key + "_file_adjacent"] = i(((pr["idx_a"] - pr["idx_b"]).abs() == 1).sum())
            r[key + "_median_row_gap"] = (
                float((pr["idx_a"] - pr["idx_b"]).abs().median()) if len(pr) else None
            )
        del g

        r["dur_unparseable"] = i(dur.isna().sum() - df["duration"].isna().sum())
        r["dur_null"] = i(df["duration"].isna().sum())
        r["dur_zero"] = i((dur == 0).sum())
        r["dur_negative_text"] = i(df["duration"].str.contains("-", na=False).sum())
        r["dur_lt30"] = i((dur < 30).sum())
        r["dur_lt60_same_station"] = i(((dur < 60) & same_raw).sum())
        r["dur_30_60_same_station"] = i(((dur >= 30) & (dur < 60) & same_raw).sum())
        r["dur_gt4h"] = i((dur > 4 * 3600).sum())
        r["dur_gt6h"] = i((dur > 6 * 3600).sum())
        r["dur_gt24h"] = i((dur > 24 * 3600).sum())
        r["same_station_trips"] = i(same_raw.sum())

        # --- b. reported return time
        r["return_time_eq_rent_time_str"] = round(
            float((df["return_time"] == df["rent_time"]).mean()), 6
        )
        rr = pd.to_datetime(
            df["return_time"].str.slice(0, 19), format="%Y-%m-%dT%H:%M:%S", errors="coerce"
        )
        r["return_time_eq_rent_time_parsed"] = round(float((rr == rent).mean()), 6)
        r["rent_time_not_on_hour"] = i((rent != rent.dt.floor("h")).sum())
        r["rent_date_mismatch"] = i((df["rent_date"] != df["rent_time"].str.slice(0, 10)).sum())
        r["wrong_offset"] = i((df["rent_time"].str.slice(19) != "+08:00").sum())
        r["rent_outside_2023"] = i((rent.dt.year != 2023).sum())
        r["rent_outside_file_month"] = i((rent.dt.strftime("%Y-%m") != m).sum())

        # --- pipeline-equivalent filter (configs/pipeline.toml thresholds)
        nul = df[["rent_time", "rent_station", "return_station", "duration"]].isna().any(axis=1)
        keep = ~nul & rent.notna() & dur.notna()
        keep &= df["rent_time"].str.slice(19) == "+08:00"
        keep &= rent.dt.year == 2023
        keep &= ~(dur < 30)
        keep &= ~(same_raw & (dur < 60))
        keep &= ~(dur > 6 * 3600)
        r["expected_kept"] = i(keep.sum())
        r["expected_kept_dedup"] = i((keep & ~dup).sum())
        r["dups_among_kept"] = i((keep & dup).sum())

        # --- d. return hour
        rh = rent[keep].dt.floor("h")
        d = pd.to_timedelta(dur[keep], unit="s")
        ret30 = (rh + d + pd.Timedelta(minutes=30)).dt.floor("h")
        ret0 = (rh + d).dt.floor("h")
        r["ret30_after_rent_hour_share"] = round(float((ret30 > rh).mean()), 6)
        r["ret0_after_rent_hour_share"] = round(float((ret0 > rh).mean()), 6)
        r["ret30_ne_ret0"] = i((ret30 != ret0).sum())
        r["cross_midnight_ret30"] = i((ret30.dt.normalize() != rh.dt.normalize()).sum())
        r["cross_midnight_ret0"] = i((ret0.dt.normalize() != rh.dt.normalize()).sum())
        r["into_2024_ret30"] = i((ret30.dt.year == 2024).sum())
        r["into_2024_ret0"] = i((ret0.dt.year == 2024).sum())
        rmon = rh.dt.strftime("%Y-%m")
        ret_dist.update(Counter(zip(rmon, ret30.dt.strftime("%Y-%m-%dT%H"))))

        # --- e. station names (kept rows)
        o = df.loc[keep, "rent_station"]
        de = df.loc[keep, "return_station"]
        uniq = pd.unique(pd.concat([o, de]))
        nm = {n: norm(n) for n in uniq}
        mo = o.map(nm).isin(stations)
        md = de.map(nm).isin(stations)
        r["kept_rent_names"] = i(o.nunique())
        r["kept_return_names"] = i(de.nunique())
        r["kept_all_names"] = len(uniq)
        r["match_rent_side"] = round(float(mo.mean()), 6)
        r["match_return_side"] = round(float(md.mean()), 6)
        r["match_trip_ends"] = round(float((mo.sum() + md.sum()) / (2 * len(o))), 6)
        r["match_both_ends"] = round(float((mo & md).mean()), 6)
        r["raw_rent_stations"] = i(df["rent_station"].nunique())
        r["raw_all_names"] = i(pd.concat([df["rent_station"], df["return_station"]]).nunique())
        name_vol_o.update(o.value_counts().to_dict())
        name_vol_d.update(de.value_counts().to_dict())
        tot.update(
            {
                "ends": 2 * len(o),
                "ends_matched": i(mo.sum() + md.sum()),
                "rent_matched": i(mo.sum()),
                "ret_matched": i(md.sum()),
                "both": i((mo & md).sum()),
                "trips": len(o),
            }
        )

        chunk = pd.DataFrame(
            {
                "rent_hour": rh.values.astype("datetime64[us]"),
                "return_hour": ret30.values.astype("datetime64[us]"),
                "duration_s": dur[keep].astype("int32").values,
                "rmon": rmon.values,
            }
        )
        for rm, part in chunk.groupby("rmon", sort=True):
            kept_chunks.setdefault(rm, []).append(part.drop(columns="rmon"))
        res["months"][m] = r
        print(m, r["rows"], r["exact_dup_rows"], r["expected_kept"], flush=True)
        del df, rent, rr, dur, parts

    M = res["months"]
    year = {
        k: sum(M[m][k] for m in MONTHS)
        for k in (
            "rows",
            "exact_dup_rows",
            "unique_rows",
            "null_any_field",
            "dur_unparseable",
            "dur_zero",
            "dur_negative_text",
            "dur_lt30",
            "dur_lt60_same_station",
            "dur_30_60_same_station",
            "dur_gt4h",
            "dur_gt6h",
            "dur_gt24h",
            "expected_kept",
            "expected_kept_dedup",
            "dups_among_kept",
            "cross_midnight_ret30",
            "cross_midnight_ret0",
            "into_2024_ret30",
            "into_2024_ret0",
            "ret30_ne_ret0",
            "pairs_diff0",
            "pairs_diff1",
            "pairs_diff0_file_adjacent",
            "pairs_diff1_file_adjacent",
            "adjacent_diff0",
            "adjacent_diff1",
            "adjacent_diff2",
            "rent_time_not_on_hour",
            "rent_outside_2023",
            "rent_outside_file_month",
            "wrong_offset",
        )
    }
    year["pairs_ratio_0_to_1"] = round(year["pairs_diff0"] / year["pairs_diff1"], 6)
    year["dup_twins_file_adjacent_share"] = round(
        year["pairs_diff0_file_adjacent"] / year["pairs_diff0"], 6
    )
    year["onesec_pairs_file_adjacent_share"] = round(
        year["pairs_diff1_file_adjacent"] / year["pairs_diff1"], 6
    )
    year["ret30_moves_later_than_ret0"] = year["ret30_ne_ret0"]
    year["return_time_eq_rent_time_all_months"] = min(
        M[m]["return_time_eq_rent_time_parsed"] for m in MONTHS
    )
    year["match_trip_ends"] = round(tot["ends_matched"] / tot["ends"], 6)
    year["match_rent_side"] = round(tot["rent_matched"] / tot["trips"], 6)
    year["match_return_side"] = round(tot["ret_matched"] / tot["trips"], 6)
    year["match_both_ends"] = round(tot["both"] / tot["trips"], 6)
    year["trips_with_unmatched_end_own_norm"] = tot["trips"] - tot["both"]
    res["year"] = year
    res["dup_multiplicity"] = {str(k): v for k, v in sorted(dup_mult.items())}
    res["dup_hour_of_day"] = {str(h): i(dup_hour_hist[h]) for h in range(24)}
    res["dup_share_by_hour_of_day"] = {
        str(h): round(dup_hour_hist[h] / all_hour_hist[h], 6) if all_hour_hist[h] else None
        for h in range(24)
    }
    res["dup_top_dates"] = dict(dup_dates.most_common(15))
    res["dup_days_with_any"] = len(dup_dates)

    # ------------------------------------------------------------ pipeline comparison
    rep = json.loads((ROOT / "data" / "interim" / "cleansing_report.json").read_text("utf-8"))
    pipe = {
        "rows_read": rep["totals"]["rows_read"],
        "rows_kept": rep["totals"]["rows_kept"],
        "dropped": rep["totals"]["dropped"],
        "trip_end_match_rate": rep["station_matching"]["trip_end_match_rate"],
        "distinct_names": rep["station_matching"]["distinct_names"],
        "files": {
            f["file"][-11:-4]: {
                "rows_read": f["rows_read"],
                "rows_kept": f["rows_kept"],
                "dropped": f["dropped"],
                "reported_return_equals_rent_hour": f["reported_return_equals_rent_hour"],
                "derived_return_after_rent_hour": f["derived_return_after_rent_hour"],
            }
            for f in rep["files"]
        },
    }
    res["pipeline_report"] = pipe

    # processed trips: row-level comparison of rent_hour / return_hour / duration
    proc: dict = {"months": {}}
    row_mismatch = {"rent_hour": 0, "return_hour": 0, "duration_s": 0}
    proc_dist: Counter = Counter()
    null_o = null_d = null_any = total = 0
    into2024_proc = 0
    split_by_month: dict[str, list] = {}
    for rm in MONTHS:
        f = ROOT / "data" / "processed" / "trips" / f"month={rm}" / "part-0.parquet"
        t = pq.read_table(
            f, columns=["rent_hour", "return_hour", "duration_s", "origin_id", "dest_id", "split"]
        ).to_pandas()
        mine = pd.concat(kept_chunks.get(rm, []), ignore_index=True)
        pm = {"rows": len(t), "mine": len(mine)}
        if len(t) == len(mine):
            for c in row_mismatch:
                a = t[c].values.astype(mine[c].values.dtype)
                row_mismatch[c] += i((a != mine[c].values).sum())
            pm["row_level"] = True
        else:
            pm["row_level"] = False
        proc_dist.update(Counter(zip([rm] * len(t), t["return_hour"].dt.strftime("%Y-%m-%dT%H"))))
        pm["origin_id_null"] = i(t["origin_id"].isna().sum())
        pm["dest_id_null"] = i(t["dest_id"].isna().sum())
        pm["either_id_null"] = i((t["origin_id"].isna() | t["dest_id"].isna()).sum())
        into2024_proc += i((t["return_hour"].dt.year == 2024).sum())
        split_by_month[rm] = sorted(t["split"].astype(str).unique().tolist())
        null_o += pm["origin_id_null"]
        null_d += pm["dest_id_null"]
        null_any += pm["either_id_null"]
        total += len(t)
        proc["months"][rm] = pm
    proc["total_rows"] = total
    proc["row_level_mismatches"] = row_mismatch
    proc["return_hour_dist_equal"] = proc_dist == ret_dist
    proc["return_hour_dist_cells_differ"] = sum(
        1 for k in set(proc_dist) | set(ret_dist) if proc_dist.get(k, 0) != ret_dist.get(k, 0)
    )
    proc["origin_id_null"] = null_o
    proc["dest_id_null"] = null_d
    proc["either_id_null"] = null_any
    proc["either_id_null_share"] = round(null_any / total, 6)
    proc["into_2024_return_hour"] = into2024_proc
    proc["split_values_by_rent_month"] = split_by_month
    res["processed_trips"] = proc

    # ------------------------------------------------------------ e. name map comparison
    nmap = pd.read_csv(ROOT / "data" / "interim" / "station_name_map.csv", dtype=str)
    for c in ("origin_trips", "dest_trips", "trip_ends"):
        nmap[c] = nmap[c].astype(int)
    nmap["own_exact"] = nmap["raw_name"].map(norm).isin(stations)
    # pipeline map keys are NFKC display names; aggregate my raw-name volumes the same way
    disp = lambda s: _WS.sub(
        " ", unicodedata.normalize("NFKC", s).strip().removeprefix(PREFIX)
    ).strip()
    vo: Counter = Counter()
    vd: Counter = Counter()
    for k, v in name_vol_o.items():
        vo[disp(k)] += v
    for k, v in name_vol_d.items():
        vd[disp(k)] += v
    nmap["own_origin"] = nmap["raw_name"].map(vo).fillna(0).astype(int)
    nmap["own_dest"] = nmap["raw_name"].map(vd).fillna(0).astype(int)
    res["name_map"] = {
        "rows": len(nmap),
        "methods_names": nmap["method"].value_counts().to_dict(),
        "methods_trip_ends": {
            k: i(v) for k, v in nmap.groupby("method")["trip_ends"].sum().items()
        },
        "volume_mismatch_names": i(
            (
                (nmap["own_origin"] != nmap["origin_trips"])
                | (nmap["own_dest"] != nmap["dest_trips"])
            ).sum()
        ),
        "pipeline_exact_but_not_own_exact": nmap.loc[
            (nmap["method"] == "exact") & ~nmap["own_exact"], "raw_name"
        ].tolist(),
        "own_exact_but_pipeline_not_exact": nmap.loc[
            (nmap["method"] != "exact") & nmap["own_exact"], ["raw_name", "method"]
        ].values.tolist(),
        "unmatched": nmap.loc[
            nmap["method"] == "unmatched", ["raw_name", "trip_ends"]
        ].values.tolist(),
        "unmatched_trip_ends": i(nmap.loc[nmap["method"] == "unmatched", "trip_ends"].sum()),
        "unmatched_origin_trips": i(nmap.loc[nmap["method"] == "unmatched", "origin_trips"].sum()),
        "unmatched_dest_trips": i(nmap.loc[nmap["method"] == "unmatched", "dest_trips"].sum()),
        "non_exact_top20": nmap.loc[
            nmap["method"].isin(["fuzzy", "wildcard", "alias"]),
            ["raw_name", "method", "candidate_name", "score", "trip_ends"],
        ]
        .head(20)
        .values.tolist(),
        "ambiguous": nmap.loc[
            nmap["ambiguous"] == "True", ["raw_name", "station_id", "trip_ends"]
        ].values.tolist(),
        "names_with_qmark": nmap.loc[
            nmap["raw_name"].str.contains(r"\?|�", regex=True), ["raw_name", "method", "trip_ends"]
        ].values.tolist(),
    }
    allnames = set(name_vol_o) | set(name_vol_d)
    q = [n for n in allnames if "?" in n or "�" in n]
    res["qmark_names_raw"] = {
        "count": len(q),
        "trip_ends": sum(name_vol_o[n] + name_vol_d[n] for n in q),
        "fffd_count": sum("�" in n for n in allnames),
    }

    # ------------------------------------------------------------ f. calendar / day type
    cal = pd.read_csv(
        RAW / "calendar" / "dgpa_office_calendar_2023.csv", dtype=str, encoding="utf-8-sig"
    )
    cal["date"] = pd.to_datetime(cal["西元日期"], format="%Y%m%d")
    cal["off"] = cal["是否放假"].str.strip() == "2"
    cal["wd"] = cal["date"].dt.dayofweek
    cal["note"] = cal["備註"].fillna("")
    wk_off = cal[(cal["wd"] < 5) & cal["off"]]
    we_work = cal[(cal["wd"] >= 5) & ~cal["off"]]
    hours = pd.read_parquet(ROOT / "data" / "processed" / "hours.parquet")
    hours["d"] = hours["hour_start"].dt.normalize()
    per_day = hours.groupby("d").agg(
        day_type=("day_type", "unique"),
        split=("split", "unique"),
        typ=("is_typhoon_day", "max"),
        ws=("is_work_suspension_day", "max"),
        n=("hour_start", "size"),
    )
    expected_type = cal.set_index("date")["off"].map({True: "day_off", False: "workday"})
    multi = per_day["day_type"].map(len) != 1
    got = per_day["day_type"].map(lambda a: a[0])
    dt_mismatch = [str(d.date()) for d in per_day.index if got[d] != expected_type.get(d)]
    # typhoon days from warnings CSV (any day a warning was in effect)
    tw = pd.read_csv(ROOT / "configs" / "typhoon_warnings.csv", dtype=str).fillna("")
    tdays = set()
    for _, row in tw.iterrows():
        ts = [
            pd.Timestamp(row[c])
            for c in (
                "sea_warning_issued",
                "land_warning_issued",
                "sea_warning_lifted",
                "land_warning_lifted",
            )
            if row[c]
        ]
        tdays |= {str(x.date()) for x in pd.date_range(min(ts).normalize(), max(ts).normalize())}
    ws = pd.read_csv(ROOT / "configs" / "work_suspensions.csv", dtype=str)["date"].tolist()
    res["calendar"] = {
        "days": len(cal),
        "days_off": i(cal["off"].sum()),
        "weekday_days_off": [[str(d.date()), n] for d, n in zip(wk_off["date"], wk_off["note"])],
        "weekend_workdays": [[str(d.date()), n] for d, n in zip(we_work["date"], we_work["note"])],
        "hours_rows": len(hours),
        "hours_days": len(per_day),
        "hours_min": str(hours["hour_start"].min()),
        "hours_max": str(hours["hour_start"].max()),
        "days_with_multiple_day_types": i(multi.sum()),
        "day_type_mismatch_dates": dt_mismatch,
        "days_not_24h": [str(d.date()) for d in per_day.index[per_day["n"] != 24]],
        "typhoon_days_own": sorted(tdays),
        "typhoon_days_pipeline": sorted(str(d.date()) for d in per_day.index[per_day["typ"]]),
        "work_suspension_config": ws,
        "work_suspension_pipeline": sorted(str(d.date()) for d in per_day.index[per_day["ws"]]),
        "work_suspension_day_type": {d: got.get(pd.Timestamp(d)) for d in ws},
    }

    # ------------------------------------------------------------ g. splits
    cfg = tomllib.loads((ROOT / "configs" / "pipeline.toml").read_text("utf-8"))["splits"]

    def exp_split(d):
        hits = [k for k, (a, b) in cfg.items() if pd.Timestamp(a) <= d <= pd.Timestamp(b)]
        return hits

    multi_split = per_day["split"].map(len) != 1
    got_split = per_day["split"].map(lambda a: a[0])
    split_mismatch = [str(d.date()) for d in per_day.index if exp_split(d) != [got_split[d]]]
    sizes = got_split.value_counts().to_dict()
    month_splits = got_split.groupby(got_split.index.strftime("%Y-%m")).unique().map(list).to_dict()
    res["splits"] = {
        "config": cfg,
        "days_per_split": {k: i(v) for k, v in sizes.items()},
        "days_in_multiple_splits": i(multi_split.sum()),
        "dates_mismatching_config": split_mismatch,
        "unassigned_days": i((got_split == "unassigned").sum()),
        "splits_per_month": month_splits,
        "month_blocks": all(len(v) == 1 for v in month_splits.values()),
        "config_overlap": any(
            pd.Timestamp(cfg[a][0]) <= pd.Timestamp(cfg[b][1])
            and pd.Timestamp(cfg[b][0]) <= pd.Timestamp(cfg[a][1])
            for a in cfg
            for b in cfg
            if a < b
        ),
    }

    # arrivals at hours outside the hour table (inner-joined away in station_types.py:107)
    hour_set = set(hours["hour_start"].dt.strftime("%Y-%m-%dT%H"))
    res["arrivals_outside_hours_table"] = sum(
        v for (rm, h), v in ret_dist.items() if h not in hour_set
    )
    # arrivals assigned to a different split than the rent hour
    hs = dict(zip(hours["hour_start"].dt.strftime("%Y-%m-%dT%H"), hours["split"]))
    rs = {pd.Timestamp(d).strftime("%Y-%m"): s for d, s in got_split.items()}
    res["arrivals_split_differs_from_rent_split"] = sum(
        v for (rm, h), v in ret_dist.items() if h in hs and hs[h] != rs[rm]
    )
    return res


def load(force: bool = False) -> dict:
    if force or not OUT.exists():
        OUT.parent.mkdir(parents=True, exist_ok=True)
        data = recompute()
        OUT.write_text(
            json.dumps(data, ensure_ascii=False, indent=1, default=str), encoding="utf-8"
        )
    return json.loads(OUT.read_text(encoding="utf-8"))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    d = load(force=True)
    print(json.dumps(d["year"], indent=1))
