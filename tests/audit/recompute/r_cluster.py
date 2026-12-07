"""Independent recomputation of H1 (station usage types) and H2 (commute effects).

Auditor B. Does NOT import youbike_patterns. Reads data/raw only, writes
audit/recomputed/r_cluster.json. Intermediate counts are cached as parquet in
AUDIT_CACHE (default C:/Users/user/AppData/Local/Temp/claude/audit_cache).

Raw rules (as instructed): drop exact duplicate rows; drop duration < 30 s or > 6 h;
rent hour = timestamp hour; return hour = floor(rent_hour + 30 min + duration);
station key = NFKC name, 'YouBike2.0_' prefix and whitespace stripped (no fuzzy
matching, no aliases). Day type from DGPA calendar ('2' = day off).

Usage:  python tests/audit/recompute/r_cluster.py [--force]
        from r_cluster import load; result = load()
"""

from __future__ import annotations

import itertools
import json
import os
import re
import sys
import time
import unicodedata
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.csv as pacsv
from sklearn.cluster import AgglomerativeClustering, KMeans
from sklearn.metrics import adjusted_rand_score as ari
from sklearn.metrics import normalized_mutual_info_score as nmi
from sklearn.metrics import silhouette_score

ROOT = Path(__file__).resolve().parents[3]
RAW = ROOT / "data" / "raw"
OUT = ROOT / "audit" / "recomputed" / "r_cluster.json"
CACHE = Path(os.environ.get("AUDIT_CACHE", "C:/Users/user/AppData/Local/Temp/claude/audit_cache"))

SPLITS = {
    "learn": ("2023-01-01", "2023-06-30", 6),
    "validate": ("2023-07-01", "2023-09-30", 3),
    "test": ("2023-10-01", "2023-12-31", 3),
}
SERVICE = (6, 24)
AM, PM = range(7, 10), range(17, 20)
SEED, NINIT = 42, 25
MIN_PER_MONTH = 100
DAY_TYPES, ROLES = ("workday", "day_off"), ("departures", "arrivals")
HOURS = list(range(*SERVICE))
COLS = pd.MultiIndex.from_product([DAY_TYPES, ROLES, HOURS], names=["day_type", "role", "hour"])
CAMPUS_STRICT = ["大學", "學院", "科大", "高中", "國中", "國小"]
CAMPUS_CONFIG = [
    "大學",
    "學院",
    "科大",
    "校區",
    "高中",
    "高職",
    "國中",
    "國小",
    "中學",
    "學生活動中心",
]
R_NULL = 20  # replicates per null model
B_GAP = 10
N_BOOT = 2000

TEAMMATE = {
    "chosen_k": 4,
    "stations_typed": 1222,
    "validate_ari": 0.8971002657241774,
    "validate_persistence": 0.8986371379897785,
    "test_ari": 0.9293140129144353,
    "test_persistence": 0.9004291845493563,
    "test_stations_compared": 1165,
    "type_sizes": {
        "office": 257,
        "residential (two-way)": 320,
        "residential": 355,
        "transit hub": 290,
    },
    "selection": {  # k: (inertia, silhouette, validate_ari, validate_persistence)
        3: (116.52557216635897, 0.28990115850569337, 0.8450973068069957, 0.9327086882453152),
        4: (102.99083904534122, 0.2327188011087674, 0.8971002657241774, 0.8986371379897785),
        5: (95.26207085092847, 0.21093644483329138, 0.9085576281396056, 0.8671209540034072),
        6: (90.10618253558405, 0.1768644562984485, 0.8052500061161952, 0.8850085178875639),
        7: (85.89237465120453, 0.16897866180470866, 0.895214776518738, 0.838160136286201),
        8: (82.3863342064679, 0.16798128918488192, 0.8815243079876123, 0.8270868824531517),
    },
    "h2_test": {
        "work_effect": 0.32150356860408535,
        "home_effect": 0.3007777594178259,
        "campus_name_effect": 0.009854173653733533,
    },
}


def log(msg: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


# ------------------------------------------------------------------------------------
# 1. Raw -> counts (cached)
# ------------------------------------------------------------------------------------
def norm_name(s: str) -> str:
    s = unicodedata.normalize("NFKC", s or "")
    s = s.replace("YouBike2.0_", "")
    return re.sub(r"\s+", "", s)


def build_counts(force: bool = False) -> dict:
    CACHE.mkdir(parents=True, exist_ok=True)
    f_sh, f_dd, f_st = (
        CACHE / "station_hour.parquet",
        CACHE / "daily_dest.parquet",
        CACHE / "raw_stats.json",
    )
    if not force and f_sh.exists() and f_dd.exists() and f_st.exists():
        return {
            "station_hour": pd.read_parquet(f_sh),
            "daily_dest": pd.read_parquet(f_dd),
            "stats": json.loads(f_st.read_text(encoding="utf-8")),
        }
    cols = ["借車時間", "借車站", "還車時間", "還車站", "租借時數", "借車日期"]
    deps, arrs, dds, stats = [], [], [], []
    for path in sorted((RAW / "trips").glob("youbike_transfer_2023-*.csv")):
        t = pacsv.read_csv(
            path,
            read_options=pacsv.ReadOptions(encoding="utf-8"),
            convert_options=pacsv.ConvertOptions(column_types=dict.fromkeys(cols, pa.string())),
        )
        df = t.to_pandas()[cols]
        n = len(df)
        dups = int(df.duplicated().sum())
        df = df.drop_duplicates()
        assert df["借車時間"].str.slice(19).eq("+08:00").all(), "unexpected UTC offset"
        p = df["租借時數"].str.extract(r"^\s*(\d+):(\d\d):(\d\d)\s*$").astype(float)
        dur = p[0] * 3600 + p[1] * 60 + p[2]
        bad_dur = int(dur.isna().sum())
        short = int((dur < 30).sum())
        long_ = int((dur > 6 * 3600).sum())
        keep = dur.notna() & (dur >= 30) & (dur <= 6 * 3600)
        df, dur = df[keep], dur[keep]
        rent = pd.to_datetime(df["借車時間"].str.slice(0, 13), format="%Y-%m-%dT%H")
        ret = (rent + pd.to_timedelta(dur + 1800, unit="s")).dt.floor("h")
        names = pd.unique(pd.concat([df["借車站"], df["還車站"]]))
        nmap = {x: norm_name(x) for x in names}
        o = df["借車站"].map(nmap)
        d = df["還車站"].map(nmap)
        deps.append(
            pd.DataFrame({"station": o.values, "hour_start": rent.values})
            .value_counts()
            .rename("departures")
        )
        arrs.append(
            pd.DataFrame({"station": d.values, "hour_start": ret.values})
            .value_counts()
            .rename("arrivals")
        )
        hod = rent.dt.hour
        period = np.select(
            [hod.between(7, 9), hod.between(17, 19)], ["am_peak", "pm_peak"], "off_peak"
        )
        sel = period != "off_peak"
        dds.append(
            pd.DataFrame(
                {
                    "date": rent.dt.normalize().values[sel],
                    "period": period[sel],
                    "dest": d.values[sel],
                }
            )
            .value_counts()
            .rename("trips")
        )
        stats.append(
            {
                "file": path.name,
                "rows": n,
                "exact_duplicates": dups,
                "bad_duration": bad_dur,
                "duration_lt_30s": short,
                "duration_gt_6h": long_,
                "kept": int(keep.sum()),
            }
        )
        log(f"{path.name}: rows {n}, dups {dups}, <30s {short}, >6h {long_}")
    dep = pd.concat(deps).groupby(level=[0, 1]).sum()
    arr = pd.concat(arrs).groupby(level=[0, 1]).sum()
    sh = pd.concat([dep, arr], axis=1).fillna(0).astype("int64").reset_index()
    dd = pd.concat(dds).groupby(level=[0, 1, 2]).sum().reset_index()
    sh.to_parquet(f_sh)
    dd.to_parquet(f_dd)
    f_st.write_text(json.dumps(stats, ensure_ascii=False, indent=1), encoding="utf-8")
    return {"station_hour": sh, "daily_dest": dd, "stats": stats}


def calendar() -> pd.Series:
    cal = pd.read_csv(
        RAW / "calendar" / "dgpa_office_calendar_2023.csv", dtype=str, encoding="utf-8-sig"
    )
    dates = pd.to_datetime(cal["西元日期"], format="%Y%m%d")
    return pd.Series(
        np.where(cal["是否放假"].str.strip() == "2", "day_off", "workday"), index=dates
    )


def split_of(dates: pd.Series) -> pd.Series:
    out = pd.Series(pd.NA, index=dates.index, dtype="object")
    for s, (a, b, _) in SPLITS.items():
        out[(dates >= a) & (dates <= b)] = s
    return out


# ------------------------------------------------------------------------------------
# 2. Profiles
# ------------------------------------------------------------------------------------
class Data:
    def __init__(self, counts: dict):
        self.cal = calendar()
        sh = counts["station_hour"].copy()
        sh["date"] = sh["hour_start"].dt.normalize()
        sh["hod"] = sh["hour_start"].dt.hour
        sh = sh[sh["hod"].between(SERVICE[0], SERVICE[1] - 1)]
        sh["day_type"] = sh["date"].map(self.cal)
        sh["split"] = split_of(sh["date"])
        sh = sh.dropna(subset=["split", "day_type"])
        long = sh.melt(
            id_vars=["station", "split", "day_type", "hod"],
            value_vars=list(ROLES),
            var_name="role",
            value_name="n",
        )
        g = long.groupby(["split", "station", "day_type", "role", "hod"])["n"].sum()
        self.raw: dict[str, pd.DataFrame] = {}
        self.days: dict[str, np.ndarray] = {}
        for s, (a, b, _) in SPLITS.items():
            w = g.loc[s].unstack(["day_type", "role", "hod"], fill_value=0)
            w.columns = w.columns.set_names(["day_type", "role", "hour"])
            w = w.reindex(columns=COLS, fill_value=0).astype(float)
            self.raw[s] = w
            cal = self.cal[(self.cal.index >= a) & (self.cal.index <= b)]
            nd = cal.value_counts()
            self.days[s] = np.array([nd[dt] for dt in COLS.get_level_values("day_type")], float)
        dd = counts["daily_dest"].copy()
        dd["day_type"] = dd["date"].map(self.cal)
        dd["split"] = split_of(dd["date"])
        self.daily = dd

    def eligible(self, split: str, per_month: float) -> pd.Index:
        vol = self.raw[split].sum(axis=1)
        thr = 1 if per_month <= 0 else per_month * SPLITS[split][2]
        return vol[vol >= thr].index

    def shares(
        self, split: str, per_month: float = MIN_PER_MONTH, raw: pd.DataFrame | None = None
    ) -> pd.DataFrame:
        r = self.raw[split] if raw is None else raw
        idx = self.eligible(split, per_month) if raw is None else r.index
        per_day = r.loc[idx] / self.days[split]
        return per_day.div(per_day.sum(axis=1), axis=0)


def mass(sh: pd.DataFrame, day_type=None, role=None, hours=None) -> pd.Series:
    m = np.ones(sh.shape[1], bool)
    if day_type:
        m &= sh.columns.get_level_values("day_type") == day_type
    if role:
        m &= sh.columns.get_level_values("role") == role
    if hours is not None:
        m &= np.isin(sh.columns.get_level_values("hour"), list(hours))
    return sh.loc[:, m].sum(axis=1)


def km(X, k, n_init=NINIT, seed=SEED):
    return KMeans(n_clusters=k, n_init=n_init, random_state=seed).fit(X)


def protocol(
    sh_l: pd.DataFrame, sh_o: pd.DataFrame, k: int, n_init=NINIT, seed=SEED, model=None
) -> dict:
    """Pipeline protocol: learned model applied to other split vs independent fit there."""
    Xl, Xo = np.sqrt(sh_l.to_numpy()), np.sqrt(sh_o.to_numpy())
    m = model or km(Xl, k, n_init, seed)
    ind = km(Xo, k, n_init, seed)
    app = m.predict(Xo)
    common = sh_o.index.intersection(sh_l.index)
    ll = pd.Series(m.labels_, sh_l.index)[common]
    lo = pd.Series(app, sh_o.index)[common]
    return {
        "ari": float(ari(app, ind.labels_)),
        "nmi": float(nmi(app, ind.labels_)),
        "persistence": float((ll == lo).mean()),
        "persistence_ari": float(ari(ll, lo)),
        "stations_compared": int(len(common)),
        "learn_silhouette": float(silhouette_score(Xl, m.labels_)),
        "n_learn": int(len(sh_l)),
        "n_other": int(len(sh_o)),
    }


def summ_undef(xs) -> dict:
    """Summary over defined values only; NaN marks a run where the statistic is undefined."""
    a = np.asarray(xs, float)
    ok = a[~np.isnan(a)]
    out = {"undefined_fraction": float(np.isnan(a).mean()), "n_runs": int(len(a))}
    if len(ok):
        out.update({k: v for k, v in summ(ok).items() if k != "n"} | {"n_defined": int(len(ok))})
    return out


def summ(xs) -> dict:
    a = np.asarray(xs, float)
    return {
        "mean": float(a.mean()),
        "sd": float(a.std(ddof=1)) if len(a) > 1 else 0.0,
        "min": float(a.min()),
        "p05": float(np.percentile(a, 5)),
        "p50": float(np.median(a)),
        "p95": float(np.percentile(a, 95)),
        "max": float(a.max()),
        "n": int(len(a)),
    }


# Null generators ----------------------------------------------------------------------
def hour_shuffle(sh: pd.DataFrame, rng, perms=None) -> pd.DataFrame:
    a = sh.to_numpy()
    if perms is None:
        perms = np.argsort(rng.random(a.shape), axis=1)
    out = np.take_along_axis(a, perms[: len(a)], axis=1)
    return pd.DataFrame(out, index=sh.index, columns=sh.columns)


def multinomial_null(data: Data, split: str, rng, per_month=MIN_PER_MONTH) -> pd.DataFrame:
    """Every eligible station gets the citywide pooled count distribution and its own volume."""
    idx = data.eligible(split, per_month)
    r = data.raw[split].loc[idx]
    p = r.sum(axis=0).to_numpy()
    p = p / p.sum()
    vol = r.sum(axis=1).to_numpy().astype(np.int64)
    sim = np.vstack([rng.multinomial(v, p) for v in vol]).astype(float)
    simdf = pd.DataFrame(sim, index=idx, columns=COLS)
    return data.shares(split, raw=simdf)


def role_normalised(sh: pd.DataFrame) -> pd.DataFrame:
    dep = sh.columns.get_level_values("role") == "departures"
    out = sh.copy()
    d, a = sh.loc[:, dep].sum(axis=1), sh.loc[:, ~dep].sum(axis=1)
    out.loc[:, dep] = sh.loc[:, dep].div(d, axis=0) / 2
    out.loc[:, ~dep] = sh.loc[:, ~dep].div(a, axis=0) / 2
    return out.fillna(0.0)


# ------------------------------------------------------------------------------------
# Label rules (verbatim logic of station_types.label_types / role_group, re-typed)
# ------------------------------------------------------------------------------------
def campus_tag(names, keywords) -> pd.Series:
    pat = "|".join(map(re.escape, keywords))
    return pd.Series([bool(re.search(pat, n)) for n in names], index=names)


def label_clusters(sh: pd.DataFrame, labels: np.ndarray, keywords=CAMPUS_CONFIG) -> pd.DataFrame:
    f = pd.DataFrame(index=sh.index)
    f["type_id"] = labels
    f["departure_share"] = mass(sh, role="departures")
    f["day_off_share"] = mass(sh, day_type="day_off")
    f["am_arrival_share"] = mass(sh, "workday", "arrivals", AM)
    f["pm_arrival_share"] = mass(sh, "workday", "arrivals", PM)
    f["tag_campus"] = campus_tag(sh.index, keywords).astype(float).values
    s = f.groupby("type_id").mean()
    s.insert(0, "stations", f.groupby("type_id").size())
    s["tag_campus_lift"] = s["tag_campus"] / f["tag_campus"].mean()
    w = s["stations"] / s["stations"].sum()
    mean_off = float((s["day_off_share"] * w).sum())
    lab, grp = [], []
    for r in s.itertuples():
        if r.departure_share >= 0.65:
            L = "transit hub"
        else:
            if r.day_off_share >= mean_off * 1.3:
                L = "leisure"
            elif r.am_arrival_share >= 1.25 * r.pm_arrival_share:
                L = "campus" if r.tag_campus_lift >= 2.0 else "office"
            elif r.pm_arrival_share >= 1.25 * r.am_arrival_share:
                L = "residential"
            else:
                L = "mixed"
            if r.departure_share >= 0.25:
                L += " (two-way)"
        lab.append(L)
        base = L if L.startswith("transit") else L.split(" ")[0]
        grp.append(
            "work_or_study"
            if base in ("office", "campus")
            else "home"
            if base == "residential"
            else "other"
        )
    s["type_label"], s["role_group"] = lab, grp
    return s


# ------------------------------------------------------------------------------------
# H2 helpers
# ------------------------------------------------------------------------------------
def h2_arrays(data: Data, split: str, group: pd.Series, target: str):
    """Per workday: (AM in target, AM typed total, PM in target, PM typed total)."""
    cache = data.__dict__.setdefault("_h2cache", {})
    if split not in cache:
        d = data.daily
        d = d[(d["split"] == split) & (d["day_type"] == "workday")]
        dates, di = np.unique(d["date"].to_numpy(), return_inverse=True)
        cache[split] = (
            d["dest"].to_numpy(),
            di,
            (d["period"] == "am_peak").to_numpy(),
            d["trips"].to_numpy().astype(float),
            len(dates),
        )
    dest, di, is_am, trips, nd = cache[split]
    g = pd.Series(dest).map(group).to_numpy()
    typed = pd.notna(g)
    hit = typed & (g == target)
    out = []
    for per in (is_am, ~is_am):
        out.append(np.bincount(di[per & hit], trips[per & hit], minlength=nd))
        out.append(np.bincount(di[per & typed], trips[per & typed], minlength=nd))
    return tuple(out)


def h2_effect(arrs, first="am", boot=0, seed=SEED) -> dict:
    a_t, a_n, p_t, p_n = arrs
    sign = 1 if first == "am" else -1
    est = sign * (a_t.sum() / a_n.sum() - p_t.sum() / p_n.sum())
    out = {
        "estimate": float(est),
        "workdays": int(len(a_t)),
        "am_share": float(a_t.sum() / a_n.sum()),
        "pm_share": float(p_t.sum() / p_n.sum()),
    }
    if boot:
        rng = np.random.default_rng(seed)
        W = rng.multinomial(len(a_t), np.full(len(a_t), 1 / len(a_t)), size=boot).astype(float)
        bs = sign * ((W @ a_t) / (W @ a_n) - (W @ p_t) / (W @ p_n))
        out["ci_low"], out["ci_high"] = (
            float(np.percentile(bs, 2.5)),
            float(np.percentile(bs, 97.5)),
        )
    return out


def station_rule_groups(sh: pd.DataFrame, role="arrivals") -> pd.Series:
    """Per-station AM/PM dominance rule (ratio 1.25) without any clustering."""
    am, pm = mass(sh, "workday", role, AM), mass(sh, "workday", role, PM)
    if role == "arrivals":  # AM arrivals -> work, PM arrivals -> home
        g = np.where(am >= 1.25 * pm, "work_or_study", np.where(pm >= 1.25 * am, "home", "other"))
    else:  # AM departures -> home (people leave home), PM departures -> work
        g = np.where(am >= 1.25 * pm, "home", np.where(pm >= 1.25 * am, "work_or_study", "other"))
    return pd.Series(g, index=sh.index)


# ------------------------------------------------------------------------------------
# Main computation
# ------------------------------------------------------------------------------------
def compute(force: bool = False) -> dict:
    t0 = time.time()
    counts = build_counts(force)
    stats = counts["stats"]
    data = Data(counts)
    rng = np.random.default_rng(SEED)
    R: dict = {
        "teammate": {k: v for k, v in TEAMMATE.items() if k != "selection"},
        "teammate_selection": {
            str(k): dict(zip(["inertia", "silhouette", "validate_ari", "validate_persistence"], v))
            for k, v in TEAMMATE["selection"].items()
        },
    }
    R["raw"] = {
        "files": stats,
        "rows": sum(s["rows"] for s in stats),
        "exact_duplicates": sum(s["exact_duplicates"] for s in stats),
        "duration_lt_30s": sum(s["duration_lt_30s"] for s in stats),
        "duration_gt_6h": sum(s["duration_gt_6h"] for s in stats),
        "bad_duration": sum(s["bad_duration"] for s in stats),
        "kept": sum(s["kept"] for s in stats),
    }
    # station-list coverage of trip names (sanity only)
    sta = set()
    for f, key in (("youbike2_taipei.json", "sna"), ("youbike2_new_taipei.json", "sna")):
        sta |= {
            norm_name(x[key])
            for x in json.loads((RAW / "stations" / f).read_text(encoding="utf-8"))
        }
    names = data.raw["learn"].index
    R["raw"]["learn_station_names"] = int(len(names))
    R["raw"]["learn_names_in_station_lists"] = int(sum(n in sta for n in names))

    # ---------------- 1. features --------------------------------------------------
    log("1. features")
    sh = {s: data.shares(s) for s in SPLITS}
    X = {s: np.sqrt(sh[s].to_numpy()) for s in SPLITS}
    sums = {s: float(np.abs(sh[s].sum(axis=1) - 1).max()) for s in SPLITS}
    R["features"] = {
        "n_features": int(sh["learn"].shape[1]),
        "max_abs_rowsum_minus_1": sums,
        "stations_eligible_N100": {s: int(len(sh[s])) for s in SPLITS},
        "sqrt_row_norm_check": float(np.abs((X["learn"] ** 2).sum(1) - 1).max()),
    }
    sweep = []
    for N in (0, 50, 100, 200, 500):
        p = {s: data.shares(s, N) for s in SPLITS}
        pv = protocol(p["learn"], p["validate"], 4)
        pt = protocol(p["learn"], p["test"], 4)
        # seed check: 5 seeds (n_init 25) for learn and independent test fits
        seed_ari = [pt["ari"]] + [
            protocol(p["learn"], p["test"], 4, seed=sd)["ari"] for sd in range(4)
        ]
        sweep.append(
            {
                "N_per_month": N,
                **{f"n_{s}": int(len(p[s])) for s in SPLITS},
                "learn_silhouette": pt["learn_silhouette"],
                "validate_ari": pv["ari"],
                "test_ari": pt["ari"],
                "test_persistence": pt["persistence"],
                "test_ari_5seeds": summ(seed_ari),
            }
        )
        log(f"  N={N}: {sweep[-1]}")
    R["threshold_sweep"] = sweep

    # ---------------- 2. k selection table -------------------------------------------
    log("2. k table + gap")
    Xl = X["learn"]
    nref = 10
    rows = []
    refs_perm = [
        np.column_stack([rng.permutation(Xl[:, j]) for j in range(Xl.shape[1])])
        for _ in range(B_GAP)
    ]
    refs_row = [np.sqrt(hour_shuffle(sh["learn"], rng).to_numpy()) for _ in range(B_GAP)]
    models = {}
    for k in range(2, 9):
        m = km(Xl, k)
        models[k] = m
        pv = protocol(sh["learn"], sh["validate"], k, model=m)
        w_data = np.log(km(Xl, k, nref).inertia_)
        row = {
            "k": k,
            "inertia": float(m.inertia_),
            "silhouette": float(silhouette_score(Xl, m.labels_)),
            "validate_ari": pv["ari"],
            "validate_persistence": pv["persistence"],
            "stations_compared": pv["stations_compared"],
        }
        for name, refs in (("colperm", refs_perm), ("rowshuffle", refs_row)):
            lw = np.array([np.log(km(r, k, nref).inertia_) for r in refs])
            row[f"gap_{name}"] = float(lw.mean() - w_data)
            row[f"gap_{name}_s"] = float(lw.std(ddof=0) * np.sqrt(1 + 1 / B_GAP))
            if name == "colperm":
                row["ref_colperm_silhouette"] = float(
                    np.mean([silhouette_score(r, km(r, k, nref).labels_) for r in refs[:3]])
                )
        rows.append(row)
        log(
            f"  k={k}: sil {row['silhouette']:.3f} vARI {row['validate_ari']:.3f} gapC {row['gap_colperm']:.3f} gapR {row['gap_rowshuffle']:.3f}"
        )
    tbl = pd.DataFrame(rows)
    for name in ("colperm", "rowshuffle"):
        g, s_ = tbl[f"gap_{name}"].to_numpy(), tbl[f"gap_{name}_s"].to_numpy()
        ok = [i for i in range(len(g) - 1) if g[i] >= g[i + 1] - s_[i + 1]]
        R[f"gap_{name}_tibshirani_k"] = int(tbl["k"].iloc[ok[0]]) if ok else None
        R[f"gap_{name}_argmax_k"] = int(tbl["k"].iloc[int(np.argmax(g))])
    cand = tbl[tbl["k"] >= 3]
    best = cand["validate_ari"].max()
    R["selected_k_pipeline_rule"] = int(
        cand[cand["validate_ari"] >= best - 0.02]
        .sort_values("silhouette", ascending=False)
        .iloc[0]["k"]
    )
    R["selected_k_silhouette"] = int(tbl.loc[tbl["silhouette"].idxmax(), "k"])
    R["k_table"] = tbl.to_dict("records")

    # protocol ARI under the multinomial null at each k (does the protocol itself prefer some k?)
    nullk = []
    for k in range(2, 9):
        vals = []
        for r_ in range(R_NULL):
            nl, nv = multinomial_null(data, "learn", rng), multinomial_null(data, "validate", rng)
            vals.append(protocol(nl, nv, k, n_init=10)["ari"])
        nullk.append(
            {
                "k": k,
                **{
                    f"null_validate_ari_{kk}": v
                    for kk, v in summ(vals).items()
                    if kk in ("mean", "p95", "max", "n")
                },
            }
        )
    R["k_table_multinomial_null"] = nullk
    log(f"  null by k: {nullk}")

    # ---------------- 3. seeds ---------------------------------------------------------
    log("3. seeds")
    seeds = {}
    for ni in (1, 25):
        labs, sils, tar = [], [], []
        for sd in range(20):
            m = km(Xl, 4, ni, sd)
            labs.append(m.labels_)
            sils.append(silhouette_score(Xl, m.labels_))
            tar.append(protocol(sh["learn"], sh["test"], 4, n_init=ni, seed=sd, model=m)["ari"])
        pair = [ari(a, b) for a, b in itertools.combinations(labs, 2)]
        seeds[f"n_init_{ni}"] = {
            "pairwise_ari": summ(pair),
            "silhouette": summ(sils),
            "test_ari": summ(tar),
        }
    R["seed_sensitivity"] = seeds

    # ---------------- 4. stability + nulls -------------------------------------------
    log("4. stability + nulls")
    real_v = protocol(sh["learn"], sh["validate"], 4, model=models[4])
    real_t = protocol(sh["learn"], sh["test"], 4, model=models[4])
    real_t3 = protocol(sh["learn"], sh["test"], 3, model=models[3])
    R["stability_real"] = {"k4_validate": real_v, "k4_test": real_t, "k3_test": real_t3}
    nulls = {}
    # (a1) hour shuffle, same permutation per station across splits
    # (a2) hour shuffle, independent permutation per split
    for variant in ("a1_hour_shuffle_same_perm", "a2_hour_shuffle_indep_perm"):
        res = []
        for r_ in range(R_NULL):
            allst = sh["learn"].index.union(sh["validate"].index).union(sh["test"].index)
            perms = pd.DataFrame(np.argsort(rng.random((len(allst), 72)), axis=1), index=allst)
            if variant.startswith("a1"):
                nl = hour_shuffle(sh["learn"], rng, perms.loc[sh["learn"].index].to_numpy())
                nt = hour_shuffle(sh["test"], rng, perms.loc[sh["test"].index].to_numpy())
            else:
                nl, nt = hour_shuffle(sh["learn"], rng), hour_shuffle(sh["test"], rng)
            res.append(protocol(nl, nt, 4))
        nulls[variant] = {
            m_: summ([x[m_] for x in res])
            for m_ in ("ari", "nmi", "persistence", "persistence_ari", "learn_silhouette")
        }
        log(
            f"  {variant}: ari {nulls[variant]['ari']['mean']:.3f} sil {nulls[variant]['learn_silhouette']['mean']:.3f}"
        )
    # (b) random labels
    app = models[4].predict(X["test"])
    ind = km(X["test"], 4).labels_
    rb = [ari(rng.permutation(app), ind) for _ in range(1000)]
    sizes = np.bincount(models[4].labels_) / len(models[4].labels_)
    nulls["b_random_labels"] = {
        "ari": summ(rb),
        "expected_persistence_same_sizes": float((sizes**2).sum()),
    }
    # (c) multinomial citywide-mean null
    res = []
    for r_ in range(R_NULL):
        nl, nt = multinomial_null(data, "learn", rng), multinomial_null(data, "test", rng)
        res.append(protocol(nl, nt, 4))
    nulls["c_multinomial_citywide_mean"] = {
        m_: summ([x[m_] for x in res])
        for m_ in ("ari", "nmi", "persistence", "persistence_ari", "learn_silhouette")
    }
    log(
        f"  c: ari {nulls['c_multinomial_citywide_mean']['ari']['mean']:.3f} sil {nulls['c_multinomial_citywide_mean']['learn_silhouette']['mean']:.3f}"
    )
    R["stability_nulls"] = nulls

    # ---------------- 5. confounds ------------------------------------------------------
    log("5. confounds")
    L = sh["learn"]
    lab4 = models[4].labels_
    dep = mass(L, role="departures")
    vol = data.raw["learn"].loc[L.index].sum(axis=1)
    depq = pd.qcut(dep, 4, labels=False).to_numpy()
    volq = pd.qcut(np.log(vol), 4, labels=False).to_numpy()
    grp_mean = dep.groupby(lab4).transform("mean")
    eta2 = float(((grp_mean - dep.mean()) ** 2).sum() / ((dep - dep.mean()) ** 2).sum())
    # share of between-cluster SS (feature space) captured by a linear function of dep share
    Z = np.column_stack([np.ones(len(dep)), dep.to_numpy()])
    beta, *_ = np.linalg.lstsq(Z, Xl, rcond=None)
    Xhat = Z @ beta

    def between_ss(M, lab):
        mu = M.mean(0)
        return float(
            sum((lab == c).sum() * ((M[lab == c].mean(0) - mu) ** 2).sum() for c in np.unique(lab))
        )

    bss, bss_hat = between_ss(Xl, lab4), between_ss(Xhat, lab4)
    d1 = dep.to_numpy().reshape(-1, 1)
    km1 = km(d1, 4)
    conf = {
        "ari_kmeans_vs_depshare_quartiles": float(ari(lab4, depq)),
        "ari_kmeans_vs_logvolume_quartiles": float(ari(lab4, volq)),
        "ari_kmeans_vs_kmeans1d_depshare": float(ari(lab4, km1.labels_)),
        "eta2_depshare_by_cluster": eta2,
        "between_cluster_ss_fraction_linear_in_depshare": bss_hat / bss,
        "between_ss_over_total_ss": bss / float(((Xl - Xl.mean(0)) ** 2).sum()),
        "silhouette_1d_depshare_kmeans4": float(silhouette_score(d1, km1.labels_)),
        "silhouette_of_profile_clusters_in_1d_depshare": float(silhouette_score(d1, lab4)),
        "cluster_mean_depshare": {int(c): float(dep[lab4 == c].mean()) for c in range(4)},
    }
    # role-normalised profiles (departure-share axis removed)
    rn = {s: role_normalised(sh[s]) for s in SPLITS}
    Xr = np.sqrt(rn["learn"].to_numpy())
    rn_rows = []
    nl_rn = [role_normalised(multinomial_null(data, "learn", rng)) for _ in range(R_NULL)]
    for k in range(2, 9):
        m = km(Xr, k)
        real_s = [silhouette_score(Xr, km(Xr, k, NINIT, sd).labels_) for sd in (SEED, 0, 1, 2, 3)]
        null_s = [
            silhouette_score(np.sqrt(n.to_numpy()), km(np.sqrt(n.to_numpy()), k, 10).labels_)
            for n in nl_rn
        ]
        rn_rows.append(
            {
                "k": k,
                "silhouette": float(silhouette_score(Xr, m.labels_)),
                "silhouette_5seeds": summ(real_s),
                "null_multinomial_silhouette_max": float(max(null_s)),
                "null_multinomial_silhouette_p95": float(np.percentile(null_s, 95)),
                "null_n": len(null_s),
                "null_multinomial_silhouette_mean": float(np.mean(null_s)),
            }
        )
    conf["role_normalised_k_table"] = rn_rows
    rn_t = protocol(rn["learn"], rn["test"], 4)
    rn_null = [
        protocol(
            role_normalised(multinomial_null(data, "learn", rng)),
            role_normalised(multinomial_null(data, "test", rng)),
            4,
            n_init=10,
        )
        for _ in range(R_NULL)
    ]
    conf["role_normalised_k4_test"] = rn_t
    conf["role_normalised_k4_null"] = {
        m_: summ([x[m_] for x in rn_null]) for m_ in ("ari", "persistence", "learn_silhouette")
    }
    conf["role_normalised_k4_vs_original_ari"] = float(ari(km(Xr, 4).labels_, lab4))
    # transit hub cluster and 捷運 names
    lbl = label_clusters(L, lab4)
    hubs = [int(c) for c in lbl.index if lbl.loc[c, "type_label"] == "transit hub"]
    mrt = pd.Series(["捷運" in n for n in L.index], index=L.index)
    conf["transit_hub_clusters"] = hubs
    conf["transit_hub_mrt_name_fraction"] = float(mrt[np.isin(lab4, hubs)].mean()) if hubs else None
    conf["overall_mrt_name_fraction"] = float(mrt.mean())
    conf["mrt_named_stations_in_hub_cluster_fraction"] = (
        float(np.isin(lab4[mrt.to_numpy()], hubs).mean()) if hubs else None
    )
    R["confounds"] = conf
    R["type_summary_recomputed"] = lbl.reset_index().to_dict("records")

    # ---------------- 6. Ward ---------------------------------------------------------
    ward = AgglomerativeClustering(n_clusters=4, linkage="ward").fit(Xl)
    R["ward_vs_kmeans_ari_k4"] = float(ari(ward.labels_, lab4))
    R["ward_silhouette_k4"] = float(silhouette_score(Xl, ward.labels_))

    # ---------------- 7. H2 -------------------------------------------------------------
    log("7. H2")
    groups = pd.Series(lbl["role_group"].to_numpy()[lab4], index=L.index)
    h2 = {}
    for s in SPLITS:
        h2[f"cluster_{s}"] = {
            "work_effect": h2_effect(
                h2_arrays(data, s, groups, "work_or_study"), "am", N_BOOT if s == "test" else 0
            ),
            "home_effect": h2_effect(
                h2_arrays(data, s, groups, "home"), "pm", N_BOOT if s == "test" else 0
            ),
        }
    # (b1) per-station departure-only rule on learn; (b1') departure-only k-means
    gdep = station_rule_groups(L, "departures")
    h2["departure_rule_test"] = {
        "work_effect": h2_effect(h2_arrays(data, "test", gdep, "work_or_study"), "am", N_BOOT),
        "home_effect": h2_effect(h2_arrays(data, "test", gdep, "home"), "pm", N_BOOT),
        "group_sizes": gdep.value_counts().to_dict(),
    }
    am_a, pm_a = mass(L, "workday", "arrivals", AM), mass(L, "workday", "arrivals", PM)
    am_d, pm_d = mass(L, "workday", "departures", AM), mass(L, "workday", "departures", PM)
    okr = (am_a > 0) & (pm_a > 0) & (am_d > 0) & (pm_d > 0)
    h2["departure_rule_test"].update(
        {
            "valid_non_circular_test": False,
            "why_not_valid": (
                "Departure dominance does not encode commute roles: log(AM arr/PM arr) and "
                "log(PM dep/AM dep) correlate negatively across stations, and most arrival-'home' "
                "stations are departure-'work'. Stations are AM-busy or PM-busy in BOTH directions, "
                "so the negative sign is a property of the data, not evidence against H2."
            ),
            "corr_log_am_pm_arrival_vs_log_pm_am_departure": float(
                np.corrcoef(np.log(am_a[okr] / pm_a[okr]), np.log(pm_d[okr] / am_d[okr]))[0, 1]
            ),
            "arrival_home_stations": int(
                (garr0 := station_rule_groups(L, "arrivals")).eq("home").sum()
            ),
            "arrival_home_that_are_departure_work": int(
                (garr0.eq("home") & gdep.eq("work_or_study")).sum()
            ),
        }
    )
    # (b2) name-only campus tags (strict list and config list)
    alld = pd.Index(data.daily["dest"].unique())
    for nm, kw in (("campus_name_strict", CAMPUS_STRICT), ("campus_name_config", CAMPUS_CONFIG)):
        tag = campus_tag(alld, kw).map({True: "campus", False: "other"})
        e = h2_effect(h2_arrays(data, "test", tag, "campus"), "am", N_BOOT)
        e["stations_tagged"] = int((tag == "campus").sum())
        # null: random station sets of the same size
        nulls_ = []
        for _ in range(300):
            rt = pd.Series("other", index=alld)
            rt[rng.choice(len(alld), e["stations_tagged"], replace=False)] = "campus"
            nulls_.append(h2_effect(h2_arrays(data, "test", rt, "campus"), "am")["estimate"])
        e["random_same_size_null"] = summ(nulls_)
        h2[nm] = e
    # campus restricted to typed (eligible) destinations, like the pipeline's stations table
    # (c1) per-station AM>PM arrival rule on learn, no clustering
    garr = station_rule_groups(L, "arrivals")
    h2["c1_station_rule_no_clustering_test"] = {
        "work_effect": h2_effect(h2_arrays(data, "test", garr, "work_or_study"), "am"),
        "home_effect": h2_effect(h2_arrays(data, "test", garr, "home"), "pm"),
        "group_sizes": garr.value_counts().to_dict(),
    }
    # (c2) role groups randomly permuted across stations
    c2w, c2h = [], []
    for _ in range(200):
        pg = pd.Series(rng.permutation(groups.to_numpy()), index=groups.index)
        c2w.append(h2_effect(h2_arrays(data, "test", pg, "work_or_study"), "am")["estimate"])
        c2h.append(h2_effect(h2_arrays(data, "test", pg, "home"), "pm")["estimate"])
    h2["c2_permuted_role_groups"] = {"work_effect": summ(c2w), "home_effect": summ(c2h)}
    # (c3) random partitions of the same sizes, labelled with the same rule on learn
    c3w, c3h, c3lab = [], [], []
    for _ in range(200):
        rl = rng.permutation(lab4)
        lb = label_clusters(L, rl)
        g3 = pd.Series(lb["role_group"].to_numpy()[rl], index=L.index)
        c3lab.append(int((lb["role_group"] != "other").sum()))
        c3w.append(
            h2_effect(h2_arrays(data, "test", g3, "work_or_study"), "am")["estimate"]
            if (g3 == "work_or_study").any()
            else np.nan
        )
        c3h.append(
            h2_effect(h2_arrays(data, "test", g3, "home"), "pm")["estimate"]
            if (g3 == "home").any()
            else np.nan
        )
    h2["c3_random_partition_same_rule"] = {
        "work_effect": summ_undef(c3w),
        "home_effect": summ_undef(c3h),
        "note": "NaN/undefined = rule labelled no work (or home) cluster in that run",
        "fraction_reps_with_any_work_or_home_type": float(np.mean(np.array(c3lab) > 0)),
    }
    # (c4) clustering + rule applied to multinomial-null learn data, measured on real test
    c4w, c4h = [], []
    for _ in range(R_NULL):
        nl = multinomial_null(data, "learn", rng)
        ml = km(np.sqrt(nl.to_numpy()), 4, 10).labels_
        lb = label_clusters(nl, ml)
        g4 = pd.Series(lb["role_group"].to_numpy()[ml], index=nl.index)
        c4w.append(
            h2_effect(h2_arrays(data, "test", g4, "work_or_study"), "am")["estimate"]
            if (g4 == "work_or_study").any()
            else np.nan
        )
        c4h.append(
            h2_effect(h2_arrays(data, "test", g4, "home"), "pm")["estimate"]
            if (g4 == "home").any()
            else np.nan
        )
    h2["c4_null_world_labels_on_real_test"] = {
        "work_effect": summ_undef(c4w),
        "home_effect": summ_undef(c4h),
        "note": "NaN/undefined = rule labelled no work (or home) cluster in that run",
    }
    # (c5) the effect implied by the label-defining quantity itself, per split:
    # citywide share of AM vs PM arrivals at work-labelled stations measured from profiles
    R["h2"] = h2
    R["runtime_seconds"] = round(time.time() - t0, 1)
    return R


def _default(o):
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.floating,)):
        return float(o)
    if isinstance(o, np.ndarray):
        return o.tolist()
    return str(o)


def load(force: bool = False) -> dict:
    if OUT.exists() and not force:
        return json.loads(OUT.read_text(encoding="utf-8"))
    res = compute(force=False)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(
        json.dumps(res, ensure_ascii=False, indent=1, default=_default), encoding="utf-8"
    )
    return res


if __name__ == "__main__":
    r = load(force="--force" in sys.argv)
    print(
        json.dumps(
            {k: r[k] for k in ("features", "stability_real", "runtime_seconds")},
            indent=1,
            default=_default,
        )
    )
