"""Independent recomputation of H3 (rain) from data/raw.

Audit agent C. Does NOT import youbike_patterns. Reads the 12 raw trip CSVs, the
CODiS weather JSON, an independent NCHU mirror of the same station, the DGPA calendar
and the typhoon/work-suspension config files. Writes audit/recomputed/r_rain.json.

    .venv/Scripts/python tests/audit/recompute/r_rain.py [--force]

``load(force=False)`` returns the JSON dict (recomputed only if missing or forced).
Reports association only; nothing here identifies a causal effect.
"""

from __future__ import annotations

import csv
import json
import os
import sys
import unicodedata
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.csv as pacsv

ROOT = Path(__file__).resolve().parents[3]
RAW = ROOT / "data" / "raw"
OUT = ROOT / "audit" / "recomputed" / "r_rain.json"
CACHE = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "Temp" / "claude" / "audit_cache_c"
NCHU = Path(r"C:\Users\user\Documents\YouBike-Project\30_data_check\weather\nchu_466920")
YEAR = 2023
SPLITS = {
    "learn": ("2023-01-01", "2023-06-30"),
    "validate": ("2023-07-01", "2023-09-30"),
    "test": ("2023-10-01", "2023-12-31"),
}
SEED = 42
RAW_COLS = ["借車時間", "借車站", "還車時間", "還車站", "租借時數", "借車日期"]


# --------------------------------------------------------------------------- trips
def normalise_name(raw: str) -> str:
    name = unicodedata.normalize("NFKC", raw).strip()
    if name.startswith("YouBike2.0_"):
        name = name[len("YouBike2.0_") :]
    return " ".join(name.split())


def load_trips(force: bool = False) -> pd.DataFrame:
    """All raw rows with parsed fields, a full-row hash and the pipeline cleansing flag.

    Columns: month_file, rent_hour, dur_s, o_raw, d_raw (categorical raw strings),
    o, d (normalised names, categorical), row_hash, dup (exact duplicate of an earlier
    row, all 6 raw columns), pipe_keep (row survives the pipeline's cleansing rules as
    written in cleanse/trips.py, reimplemented here).
    """
    CACHE.mkdir(parents=True, exist_ok=True)
    path = CACHE / "trips_c.parquet"
    if path.exists() and not force:
        return pd.read_parquet(path)
    frames = []
    for f in sorted((RAW / "trips").glob("youbike_transfer_2023-*.csv")):
        t = pacsv.read_csv(
            f,
            read_options=pacsv.ReadOptions(encoding="utf-8"),
            convert_options=pacsv.ConvertOptions(
                column_types=dict.fromkeys(RAW_COLS, pa.string()), strings_can_be_null=True
            ),
        ).to_pandas()
        t = t[RAW_COLS]
        h = pd.util.hash_pandas_object(t.fillna("\x00"), index=False).to_numpy()
        rt = t["借車時間"].str.strip()
        wrong_off = (rt.str.slice(19) != "+08:00") & rt.notna()
        rent = pd.to_datetime(rt.str.slice(0, 19), format="%Y-%m-%dT%H:%M:%S", errors="coerce")
        parts = (
            t["租借時數"].str.strip().str.extract(r"^(\d{1,3}):([0-5]\d):([0-5]\d)$").astype(float)
        )
        dur = parts[0] * 3600 + parts[1] * 60 + parts[2]
        missing = t[["借車時間", "借車站", "還車站", "租借時數"]].isna().any(axis=1)
        same_raw = t["借車站"].str.strip() == t["還車站"].str.strip()
        keep = (
            ~missing
            & rent.notna()
            & dur.notna()
            & ~wrong_off
            & (rent.dt.year == YEAR)
            & ~(dur < 30)
            & ~(same_raw & (dur < 60))
            & ~(dur > 6 * 3600)
        )
        frames.append(
            pd.DataFrame(
                {
                    "month_file": f.stem[-7:],
                    "rent_hour": rent.dt.floor("h"),
                    "dur_s": dur.astype("float32"),
                    "o_raw": t["借車站"],
                    "d_raw": t["還車站"],
                    "row_hash": h,
                    "pipe_keep": keep.to_numpy(),
                }
            )
        )
        print("read", f.name, len(t), flush=True)
    df = pd.concat(frames, ignore_index=True)
    df["dup"] = df["row_hash"].duplicated(keep="first")
    for end in ("o", "d"):
        cat = df[f"{end}_raw"].astype("category")
        df[f"{end}_raw"] = cat
        mapping = {c: normalise_name(c) for c in cat.cat.categories}
        df[end] = cat.map(mapping).astype("category")
    df["month_file"] = df["month_file"].astype("category")
    df.to_parquet(path, index=False)
    return df


# --------------------------------------------------------------------------- weather
def parse_codis() -> pd.DataFrame:
    """CODiS records keyed by their END stamp (``stamp``); 23:59 -> next 00:00."""
    rows = []
    for f in sorted((RAW / "weather").glob("cwa_466920_2023-*.json")):
        payload = json.loads(f.read_text(encoding="utf-8"))
        for r in payload["data"][0]["dts"]:
            p = (r.get("Precipitation") or {}).get("Accumulation")
            tmp = (r.get("AirTemperature") or {}).get("Instantaneous")
            rows.append((r["DataTime"], p, tmp))
    w = pd.DataFrame(rows, columns=["raw_time", "p_raw", "t_raw"])
    ts = pd.to_datetime(w["raw_time"], format="%Y-%m-%dT%H:%M:%S")
    ts = ts.where(ts.dt.minute != 59, ts + pd.Timedelta(minutes=1))
    w["stamp"] = ts
    w["p_raw"] = w["p_raw"].astype(float)
    w["t_raw"] = w["t_raw"].astype(float)
    return w.drop_duplicates("stamp", keep="last").set_index("stamp").sort_index()


def parse_nchu() -> pd.DataFrame:
    frames = []
    for f in sorted(NCHU.glob("466920_*.csv")):
        t = pd.read_csv(f, encoding="utf-8-sig")
        t.columns = [c.lstrip("\ufeff") for c in t.columns]
        frames.append(t[["觀測時間(hour)", "降水量(mm)", "氣溫(℃)"]])
    t = pd.concat(frames, ignore_index=True)
    t.columns = ["stamp", "p_raw", "t_raw"]
    t["stamp"] = pd.to_datetime(t["stamp"])
    return t.drop_duplicates("stamp", keep="last").set_index("stamp").sort_index()


def precip_mm(raw: pd.Series) -> tuple[pd.Series, pd.Series]:
    trace = raw == -9.8
    mm = raw.where(raw >= 0)
    mm[trace] = 0.0
    return mm, trace


def weather_compare(codis: pd.DataFrame, nchu: pd.DataFrame | None) -> dict:
    out: dict = {}
    year_stamps = pd.date_range("2023-01-01 01:00", "2024-01-01 00:00", freq="h")
    c = codis.reindex(year_stamps)
    for shift in (-1, 0, 1) if nchu is not None else ():
        n = nchu.reindex(year_stamps + pd.Timedelta(hours=shift))
        n.index = year_stamps
        both = c["p_raw"].notna() & n["p_raw"].notna()
        tb = c["t_raw"].notna() & n["t_raw"].notna() & (c["t_raw"] > -50) & (n["t_raw"] > -50)
        out[f"nchu_stamp_minus_codis_stamp_{shift:+d}h"] = {
            "hours_compared": int(both.sum()),
            "precip_raw_equal_share": float((c["p_raw"][both] == n["p_raw"][both]).mean()),
            "temp_equal_share": float((np.isclose(c["t_raw"][tb], n["t_raw"][tb])).mean()),
            "temp_corr": float(np.corrcoef(c["t_raw"][tb], n["t_raw"][tb])[0, 1]),
        }
    if nchu is not None:
        n0 = nchu.reindex(year_stamps)
        diff = (c["p_raw"] != n0["p_raw"]) & c["p_raw"].notna() & n0["p_raw"].notna()
        out["precip_disagreements_same_stamp"] = [
            {"stamp": str(s), "codis": float(c.at[s, "p_raw"]), "nchu": float(n0.at[s, "p_raw"])}
            for s in c.index[diff][:20]
        ]
        out["nchu_records_in_year"] = int(n0["p_raw"].notna().sum())
    out["codis_records_in_year"] = int(c["p_raw"].notna().sum())
    out["codis_missing_stamps"] = int(c["p_raw"].isna().sum())
    out["stamp_convention"] = (
        "Both sources stamp the END of the observation hour (CODiS writes 24:00 as 23:59, NCHU "
        "as next-day 00:00). CODiS 2023-01-01T01:00 == NCHU '2023-01-01 01:00' covers 00:00-01:00."
    )
    mm, trace = precip_mm(c["p_raw"])
    vals = c["p_raw"].value_counts().sort_index()
    out["value_histogram_codis_raw"] = {
        f"{k:g}": int(v) for k, v in vals.items() if k < 3 or k == -9.8
    }
    pos = mm[mm > 0]
    out["positive_values_multiple_of_0_5_share"] = float((np.isclose((pos * 2) % 1, 0)).mean())
    out["counts_full_year"] = {
        "trace_hours": int(trace.sum()),
        "hours_ge_0_5": int((mm >= 0.5).sum()),
        "hours_ge_1_0": int((mm >= 1.0).sum()),
        "hours_between_0_and_0_5_exclusive": int(((mm > 0) & (mm < 0.5)).sum()),
        "missing_precip_hours": int(mm.isna().sum()),
        "other_negative_codes": {f"{k:g}": int(v) for k, v in vals.items() if k < 0 and k != -9.8},
    }
    if nchu is not None:
        nm, ntr = precip_mm(n0["p_raw"])
        out["counts_full_year_nchu"] = {
            "trace_hours": int(ntr.sum()),
            "hours_ge_0_5": int((nm >= 0.5).sum()),
            "hours_ge_1_0": int((nm >= 1.0).sum()),
        }
    return out


# --------------------------------------------------------------------------- calendar etc.
def calendar() -> pd.DataFrame:
    cal = pd.read_csv(
        RAW / "calendar" / "dgpa_office_calendar_2023.csv", encoding="utf-8-sig", dtype=str
    )
    cal["date"] = pd.to_datetime(cal["西元日期"], format="%Y%m%d")
    cal["day_off"] = cal["是否放假"].str.strip() == "2"
    return cal[["date", "day_off"]]


def disruption_days() -> tuple[set, set]:
    typhoon = set()
    with open(ROOT / "configs" / "typhoon_warnings.csv", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            starts = [r[k] for k in ("sea_warning_issued", "land_warning_issued") if r[k]]
            ends = [r[k] for k in ("sea_warning_lifted", "land_warning_lifted") if r[k]]
            s, e = min(pd.to_datetime(starts)).normalize(), max(pd.to_datetime(ends)).normalize()
            typhoon |= set(pd.date_range(s, e, freq="D"))
    susp = set()
    with open(ROOT / "configs" / "work_suspensions.csv", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            susp.add(pd.Timestamp(r["date"]))
    return typhoon, susp


def build_hours(trips: pd.DataFrame, codis: pd.DataFrame) -> pd.DataFrame:
    idx = pd.date_range("2023-01-01", "2024-01-01", freq="h", inclusive="left")
    h = pd.DataFrame({"hour_start": idx})
    # Pipeline alignment: hour_start = stamp - 1h (record stamped h+1 covers h..h+1).
    w = codis.copy()
    w.index = w.index - pd.Timedelta(hours=1)
    w = w.reindex(idx)
    h["p_mm"], h["trace"] = precip_mm(w["p_raw"].reset_index(drop=True))
    h["missing"] = h["p_mm"].isna()
    h["temp"] = w["t_raw"].where(w["t_raw"] > -9.0).to_numpy()
    h["date"] = h["hour_start"].dt.normalize()
    h["hour"] = h["hour_start"].dt.hour
    h["weekday"] = h["hour_start"].dt.weekday
    h["month"] = h["hour_start"].dt.month
    cal = calendar().set_index("date")["day_off"]
    h["day_off"] = h["date"].map(cal).astype(bool)
    h["day_type"] = np.where(h["day_off"], "day_off", "workday")
    # Stricter day key: weekday, but DGPA holidays on Mon-Fri are their own type and
    # make-up workdays on Sat/Sun are their own type.
    dk = h["weekday"].astype(str)
    dk = dk.where(~(h["day_off"] & (h["weekday"] < 5)), "holiday")
    dk = dk.where(~(~h["day_off"] & (h["weekday"] >= 5)), "makeup_workday")
    h["day_key"] = dk
    h["split"] = "unassigned"
    for name, (s, e) in SPLITS.items():
        h.loc[h["date"].between(pd.Timestamp(s), pd.Timestamp(e)), "split"] = name
    typhoon, susp = disruption_days()
    h["typhoon"] = h["date"].isin(typhoon)
    h["suspension"] = h["date"].isin(susp)
    wet = (h["p_mm"] > 0) | h["trace"] | h["missing"]
    h["is_rainy"] = h["p_mm"] >= 0.5
    h["is_dry"] = ~wet.rolling(3, min_periods=1).max().astype(bool)
    keep = trips[trips["pipe_keep"]]
    counts = keep.groupby("rent_hour", observed=True).size()
    h["rentals_pipe"] = h["hour_start"].map(counts)  # NaN where no trips, as the pipeline
    counts_dedup = keep[~keep["dup"]].groupby("rent_hour", observed=True).size()
    h["rentals_pipe_dedup"] = h["hour_start"].map(counts_dedup)
    h["rentals_raw"] = h["hour_start"].map(trips.groupby("rent_hour", observed=True).size())
    h["service"] = h["hour"].between(6, 23) & (h["split"] != "unassigned")
    # Pipeline zero-fills hours without trips (analysis/mapreduce.py run_counts).
    h["rentals_pipe0"] = h["rentals_pipe"].fillna(0.0)
    h["rentals_pipe_dedup0"] = h["rentals_pipe_dedup"].fillna(0.0)
    # Outage day: no rentals in any service hour (system closed, e.g. typhoon 2023-08-03).
    day_tot = h[h["hour"].between(6, 23)].groupby("date")["rentals_pipe0"].sum()
    h["outage_day"] = h["date"].isin(day_tot[day_tot == 0].index)
    return h


# --------------------------------------------------------------------------- teammate method
def match_controls(
    h, treated, control, window=14, min_controls=3, keys=("hour", "day_type", "split")
):
    keys = list(keys)
    t = h.loc[treated, [*keys, "hour_start", "date", "rentals"]]
    c = h.loc[control, [*keys, "hour_start", "date", "rentals"]]
    p = t.merge(c, on=keys, suffixes=("", "_c"))
    gap = (p["date_c"] - p["date"]).abs()
    p = p[(gap <= pd.Timedelta(days=window)) & (p["hour_start"] != p["hour_start_c"])]
    s = p.groupby("hour_start").agg(
        control_rentals=("rentals_c", "mean"), controls=("rentals_c", "size")
    )
    m = t.join(s, on="hour_start", how="inner")
    return m[m["controls"] >= min_controls].reset_index(drop=True)


def pct(m):
    if m.empty:
        return float("nan")
    return float(np.expm1(np.log((m["rentals"] + 1.0) / (m["control_rentals"] + 1.0)).mean()))


def boot_rainy_days(m, reps=2000, seed=SEED, level=0.95):
    rng = np.random.default_rng(seed)
    codes, _ = pd.factorize(m["date"])
    blocks = [np.flatnonzero(codes == c) for c in range(codes.max() + 1)]
    n = len(blocks)
    est = np.empty(reps)
    for b in range(reps):
        picked = rng.integers(0, n, size=n)
        rows = np.concatenate([blocks[i] for i in picked])
        est[b] = pct(m.iloc[rows])
    est = est[np.isfinite(est)]
    a = (1 - level) / 2
    lo, hi = np.quantile(est, [a, 1 - a])
    return float(lo), float(hi)


def teammate_replication(h: pd.DataFrame, rentals_col: str, boot: bool = True) -> dict:
    f = h.assign(rentals=h[rentals_col])
    rainy = f["service"] & f["is_rainy"]
    dry = f["service"] & f["is_dry"]
    m = match_controls(f, rainy, dry)
    pl = match_controls(f, dry, dry)
    out = {}
    for s in SPLITS:
        ms = m[m["split"] == s]
        r = {
            "rainy_hours": len(ms),
            "rainy_days": int(ms["date"].nunique()),
            "change": pct(ms),
            "mean_rentals_rainy": float(ms["rentals"].mean()),
            "mean_rentals_matched_dry": float(ms["control_rentals"].mean()),
            "placebo_hours": int((pl["split"] == s).sum()),
            "placebo_change": pct(pl[pl["split"] == s]),
        }
        if boot:
            r["ci_low"], r["ci_high"] = boot_rainy_days(ms)
        out[s] = r
    kept = ~f["typhoon"]
    mt = match_controls(f, rainy & kept, dry & kept)
    out["test_without_typhoon_days"] = {
        "rainy_hours": int((mt["split"] == "test").sum()),
        "change": pct(mt[mt["split"] == "test"]),
    }
    return out


# --------------------------------------------------------------------------- stricter matching
def strict_matched(
    h: pd.DataFrame, treated_mask: pd.Series, scope: pd.Series, reps=2000, seed=SEED, min_controls=3
) -> dict:
    """Treated hour vs dry hours with same hour, same day_key (weekday/holiday), same month.

    Day-level bootstrap: resample all dates in ``scope`` (rainy AND control days) with
    replacement; each hour is weighted by its date's multiplicity.
    """
    from scipy import sparse

    f = h[scope].copy()
    f["rentals"] = f["rentals_pipe"].fillna(0.0)
    f = f.reset_index(drop=True)
    tmask = treated_mask[scope].to_numpy()
    cmask = (f["is_dry"] & f["service"]).to_numpy()
    tmask = tmask & f["service"].to_numpy()
    t = f[tmask].reset_index().rename(columns={"index": "ti"})
    c = f[cmask].reset_index().rename(columns={"index": "ci"})
    keys = ["hour", "day_key", "month"]
    p = t[[*keys, "ti", "hour_start"]].merge(
        c[[*keys, "ci", "hour_start"]], on=keys, suffixes=("", "_c")
    )
    p = p[p["hour_start"] != p["hour_start_c"]]
    nctl = p.groupby("ti").size()
    good = nctl[nctl >= min_controls].index
    p = p[p["ti"].isin(good)]
    if p.empty:
        return {"treated_hours": 0}
    ti_codes, ti_uni = pd.factorize(p["ti"], sort=True)
    ci_codes, ci_uni = pd.factorize(p["ci"], sort=True)
    M = sparse.csr_matrix((np.ones(len(p)), (ti_codes, ci_codes)), shape=(len(ti_uni), len(ci_uni)))
    r_t = f.loc[ti_uni, "rentals"].to_numpy()
    r_c = f.loc[ci_uni, "rentals"].to_numpy()
    dates = pd.Index(f["date"].unique())
    d_t = dates.get_indexer(f.loc[ti_uni, "date"])
    d_c = dates.get_indexer(f.loc[ci_uni, "date"])

    def effect(wd):
        wt, wc = wd[d_t], wd[d_c]
        den = M @ wc
        ok = (den > 0) & (wt > 0)
        cm = (M @ (wc * r_c))[ok] / den[ok]
        lr = np.log((r_t[ok] + 1) / (cm + 1))
        return float(np.expm1(np.sum(wt[ok] * lr) / np.sum(wt[ok])))

    point = effect(np.ones(len(dates)))
    rng = np.random.default_rng(seed)
    est = np.array(
        [
            effect(
                np.bincount(rng.integers(0, len(dates), len(dates)), minlength=len(dates)).astype(
                    float
                )
            )
            for _ in range(reps)
        ]
    )
    est = est[np.isfinite(est)]
    lo, hi = np.quantile(est, [0.025, 0.975])
    return {
        "treated_hours": int(len(ti_uni)),
        "treated_days": int(len(set(d_t))),
        "median_controls": float(np.median(np.asarray(M.sum(axis=1)).ravel())),
        "change": point,
        "ci_low": float(lo),
        "ci_high": float(hi),
        "days_resampled": int(len(dates)),
    }


# --------------------------------------------------------------------------- alignment
def alignment(h: pd.DataFrame, codis: pd.DataFrame) -> dict:
    """Rentals in hour [h, h+1) joined to the gauge row stamped h+k, k = 0, 1, 2."""
    out = {}
    base = h[h["service"] & ~h["outage_day"]].copy()
    base["rentals"] = base["rentals_pipe"].fillna(0)
    base["lr"] = np.log1p(base["rentals"])
    # Residual vs hour x day_key x month cell mean (removes daily/weekly/seasonal cycle)
    base["res"] = base["lr"] - base.groupby(["hour", "day_key", "month"])["lr"].transform("mean")
    for k, label in (
        (0, "stamp_h_covers_h-1_to_h"),
        (1, "stamp_h+1_covers_h_to_h+1_PIPELINE"),
        (2, "stamp_h+2_covers_h+1_to_h+2"),
        (-1, "stamp_h-1_covers_h-2_to_h-1"),
    ):
        mm, tr = precip_mm(
            codis["p_raw"]
            .reindex(base["hour_start"] + pd.Timedelta(hours=k))
            .reset_index(drop=True)
        )
        mm.index = base.index
        rainy = mm >= 0.5
        dry = mm == 0
        dry &= ~tr.set_axis(base.index)
        out[label] = {
            "k_hours": k,
            "rainy_hours": int(rainy.sum()),
            "corr_res_vs_precip": float(
                np.corrcoef(base.loc[mm.notna(), "res"], mm[mm.notna()])[0, 1]
            ),
            "corr_res_vs_rainy_indicator": float(
                np.corrcoef(base.loc[mm.notna(), "res"], rainy[mm.notna()])[0, 1]
            ),
            "ratio_rainy_vs_dry_geomean": float(
                np.exp(base.loc[rainy, "res"].mean() - base.loc[dry, "res"].mean())
            ),
        }
    best = min(out, key=lambda key: out[key]["corr_res_vs_rainy_indicator"])
    out["strongest_negative_association"] = best
    return out


# --------------------------------------------------------------------------- NB GLM
def nb_glm(h: pd.DataFrame) -> dict:
    import statsmodels.api as sm
    import statsmodels.formula.api as smf

    # Outage day (system closed, zero rentals all day) excluded: not a rider response.
    d = h[h["service"] & h["temp"].notna() & ~h["missing"] & ~h["outage_day"]].copy()
    d["rentals"] = d["rentals_pipe"].fillna(0).astype(float)
    d["rain05"] = (d["p_mm"] >= 0.5).astype(int)
    d["rain_ge1"] = (d["p_mm"] >= 1.0).astype(int)
    d["trace_i"] = d["trace"].astype(int)
    d["wet_recent"] = (~d["is_dry"] & (d["p_mm"] == 0) & ~d["trace"]).astype(int)
    d["typh"] = d["typhoon"].astype(int)
    d["susp"] = d["suspension"].astype(int)
    d["t2"] = (d["temp"] - 25) ** 2
    out = {}

    def fit(data, rain_terms, daycol="day_type", typh=True):
        fml = (
            f"rentals ~ {' + '.join(rain_terms)} + C(hour)*C({daycol}) + C(month) + temp + t2"
            + (" + typh" if typh and data["typh"].nunique() > 1 else "")
            + (" + susp" if data["susp"].nunique() > 1 else "")
        )
        if data["month"].nunique() == 1:
            fml = fml.replace(" + C(month)", "")
        pois = smf.glm(fml, data, family=sm.families.Poisson()).fit()
        disp = float(pois.pearson_chi2 / pois.df_resid)
        from scipy.optimize import minimize_scalar

        def nll(log_a):
            return (
                -smf.glm(fml, data, family=sm.families.NegativeBinomial(alpha=float(np.exp(log_a))))
                .fit()
                .llf
            )

        opt = minimize_scalar(nll, bounds=(np.log(1e-4), np.log(5.0)), method="bounded")
        alpha = float(np.exp(opt.x))
        glm = smf.glm(fml, data, family=sm.families.NegativeBinomial(alpha=alpha)).fit(
            cov_type="cluster", cov_kwds={"groups": pd.factorize(data["date"])[0]}
        )
        res = {
            "n_hours": int(len(data)),
            "n_days": int(data["date"].nunique()),
            "alpha_nb2": alpha,
            "poisson_pearson_dispersion": disp,
            "alpha_profile_converged": bool(opt.success),
        }
        for term in rain_terms:
            b, se = glm.params[term], glm.bse[term]
            res[term] = {
                "rate_ratio": float(np.exp(b)),
                "ci_low": float(np.exp(b - 1.96 * se)),
                "ci_high": float(np.exp(b + 1.96 * se)),
                "p": float(glm.pvalues[term]),
            }
        return res

    main_terms = ["rain05"]
    rich_terms = ["rain05", "trace_i", "wet_recent"]
    scopes = {"full_year": d, **{s: d[d["split"] == s] for s in SPLITS}}
    for name, data in scopes.items():
        out[name] = {
            "rain_only": fit(data, main_terms),
            "rain_trace_wetbuffer": fit(data, rich_terms),
            "rain_only_without_typhoon_days": fit(
                data[(data["typh"] == 0) & (data["susp"] == 0)], main_terms, typh=False
            ),
        }
    out["full_year"]["rain_only_daykey_weekday_holiday"] = fit(d, main_terms, daycol="day_key")
    out["full_year"]["rain_ge1_only"] = fit(d, ["rain_ge1"])
    out["spec"] = (
        "NB2 GLM, service hours 6-23, rentals ~ rain + C(hour)*C(day_type) + C(month) + temp "
        "+ (temp-25)^2 + typhoon/suspension-day flag; separate work-suspension-day flag; alpha by profile likelihood; SE clustered by date"
    )
    return out


# --------------------------------------------------------------------------- main
def compute() -> dict:
    trips = load_trips()
    codis = parse_codis()
    nchu = parse_nchu() if NCHU.is_dir() and any(NCHU.glob("466920_*.csv")) else None
    res: dict = {"note": "audit agent C; independent recomputation from data/raw; association only"}

    tot = {
        "raw_rows": int(len(trips)),
        "exact_duplicate_rows": int(trips["dup"].sum()),
        "pipeline_kept_rows": int(trips["pipe_keep"].sum()),
        "pipeline_kept_rows_that_are_duplicates": int((trips["pipe_keep"] & trips["dup"]).sum()),
        "rows_with_rent_hour_outside_file_month": int(
            (trips["rent_hour"].dt.strftime("%Y-%m") != trips["month_file"].astype(str)).sum()
        ),
    }
    res["trips"] = tot
    if nchu is not None:
        res["weather"] = weather_compare(codis, nchu)
        res["weather"]["nchu_available"] = True
    else:
        res["weather"] = weather_compare(codis, None)
        res["weather"]["nchu_available"] = False
        res["weather"]["nchu_note"] = (
            f"NCHU mirror not found at {NCHU}; CODiS-vs-NCHU comparison skipped"
        )
    res["weather"]["nchu_independence_note"] = (
        "NCHU is a mirror of the same CWA station 466920; identical values confirm the stamp "
        "convention, not an independent measurement"
    )

    h = build_hours(trips, codis)
    svc = h[h["service"]]
    res["hourly"] = {
        "sum_rentals_raw": float(h["rentals_raw"].sum()),
        "sum_rentals_pipe": float(h["rentals_pipe"].sum()),
        "sum_rentals_pipe_dedup": float(h["rentals_pipe_dedup"].sum()),
        "service_hours": int(len(svc)),
        "service_hours_with_zero_rentals": int(svc["rentals_pipe"].isna().sum()),
        "max_abs_hourly_diff_dedup_vs_not": float(
            (h["rentals_pipe"] - h["rentals_pipe_dedup"]).abs().max()
        ),
    }
    res["hours_flags"] = {
        "rainy_service_hours_by_split": {
            s: int((svc["is_rainy"] & (svc["split"] == s)).sum()) for s in SPLITS
        },
        "dry_service_hours_by_split": {
            s: int((svc["is_dry"] & (svc["split"] == s)).sum()) for s in SPLITS
        },
        "typhoon_days_by_split": {
            s: int(h.loc[h["typhoon"] & (h["split"] == s), "date"].nunique()) for s in SPLITS
        },
    }
    res["alignment"] = alignment(h, codis)
    res["teammate_replication"] = teammate_replication(h, "rentals_pipe0")
    res["teammate_replication_dedup"] = teammate_replication(h, "rentals_pipe_dedup0", boot=False)
    res["replication_outage_hours_as_missing"] = teammate_replication(h, "rentals_pipe", boot=True)
    res["outage_definition"] = (
        "date with zero rentals in every service hour 06-23 (hours 0-5 may have trips)"
    )
    res["outage_day_rentals_hours_0_5"] = {
        str(d.date()): float(h.loc[(h["date"] == d) & (h["hour"] < 6), "rentals_pipe0"].sum())
        for d in h.loc[h["outage_day"], "date"].unique()
    }
    res["outage_days"] = sorted(str(d.date()) for d in h.loc[h["outage_day"], "date"].unique())
    od = h[h["outage_day"] & h["service"]]
    res["outage_rainy_service_hours"] = int(od["is_rainy"].sum())
    res["outage_dry_service_hours"] = int(od["is_dry"].sum())

    strict = {}
    base_scope = (h["split"] != "unassigned") & ~h["outage_day"]
    scopes = {"full_year": base_scope, **{s: base_scope & (h["split"] == s) for s in SPLITS}}
    defs = {
        "rain_ge_0_5": h["p_mm"] >= 0.5,
        "rain_ge_1_0": h["p_mm"] >= 1.0,
        "trace_only": h["trace"],
        "rain_ge_0_5_no_typhoon": (h["p_mm"] >= 0.5),
    }
    for dname, tm in defs.items():
        strict[dname] = {}
        for sname, sc in scopes.items():
            scope = sc & ~h["typhoon"] & ~h["suspension"] if dname.endswith("no_typhoon") else sc
            strict[dname][sname] = strict_matched(h, tm, scope)
    strict["rain_ge_0_5_min1control"] = {
        "full_year": strict_matched(h, h["p_mm"] >= 0.5, base_scope, min_controls=1),
        "test": strict_matched(
            h, h["p_mm"] >= 0.5, base_scope & (h["split"] == "test"), min_controls=1
        ),
    }
    strict["spec"] = (
        "outage days (zero service-hour rentals) excluded from every scope; "
        "treated hour vs dry hours with same hour-of-day, same day_key (weekday 0-6; "
        "DGPA weekday holidays and weekend make-up workdays as own types), same calendar month; "
        ">=3 controls; 2000 day-cluster bootstrap resampling all days in scope"
    )
    res["strict_matched"] = strict
    res["nb_glm"] = nb_glm(h)
    return res


def load(force: bool = False) -> dict:
    if OUT.exists() and not force:
        return json.loads(OUT.read_text(encoding="utf-8"))
    res = compute()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(res, indent=1, ensure_ascii=False, default=float), encoding="utf-8")
    return res


if __name__ == "__main__":
    r = load(force="--force" in sys.argv)
    print(json.dumps({k: r[k] for k in ("trips", "hourly")}, indent=1))
