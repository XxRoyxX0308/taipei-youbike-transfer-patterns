"""Independent recomputation of H4 (corridor concentration) from data/raw.

Audit agent C. Does NOT import youbike_patterns. Pairs are directed (origin, dest)
of normalised raw station names (NFKC, 'YouBike2.0_' stripped, whitespace collapsed),
same-station pairs excluded, exact duplicate rows removed, both ends required.
Writes audit/recomputed/r_corridors.json.

    .venv/Scripts/python tests/audit/recompute/r_corridors.py [--force]
"""

from __future__ import annotations

import json
import sys
import unicodedata
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
from r_rain import RAW, ROOT, load_trips

OUT = ROOT / "audit" / "recomputed" / "r_corridors.json"
SPLIT_MONTHS = {"learn": range(1, 7), "validate": range(7, 10), "test": range(10, 13)}
FRACTIONS = (0.001, 0.01, 0.05, 0.10, 0.20)
SEED = 42


def gini(values) -> float:
    x = np.sort(np.asarray(values, dtype=float))
    n = len(x)
    cum = np.cumsum(x)
    return float((n + 1 - 2 * (cum / cum[-1]).sum()) / n)


def top_share(values, fraction: float) -> float:
    x = np.sort(np.asarray(values, dtype=float))[::-1]
    k = max(1, int(np.ceil(fraction * len(x))))
    return float(x[:k].sum() / x.sum())


def top_k_share(values, k: int) -> float:
    x = np.sort(np.asarray(values, dtype=float))[::-1]
    return float(x[:k].sum() / x.sum())


def concentration(values) -> dict:
    v = np.asarray(values)
    return {
        "pairs": int(len(v)),
        "trips": int(v.sum()),
        "gini": gini(v),
        "top_shares": {f"{f:g}": top_share(v, f) for f in FRACTIONS},
    }


def match_key(name: str) -> str:
    tr = str.maketrans({"臺": "台", "－": "-", "—": "-", "_": "-", "‧": "·", "・": "·"})
    return "".join(name.translate(tr).split()).lower()


def station_keys() -> set[str]:
    keys = set()
    for f in (RAW / "stations").glob("*.json"):
        data = json.loads(f.read_text(encoding="utf-8"))
        for r in data:
            nm = r.get("sna")
            if nm:
                n = unicodedata.normalize("NFKC", nm).strip()
                if n.startswith("YouBike2.0_"):
                    n = n[len("YouBike2.0_") :]
                keys.add(match_key(n))
    return keys


def station_coords() -> dict[str, tuple[float, float]]:
    out: dict[str, tuple[float, float]] = {}
    for f in sorted((RAW / "stations").glob("*.json")):
        for r in json.loads(f.read_text(encoding="utf-8")):
            nm = r.get("sna")
            lat = r.get("latitude", r.get("lat"))
            lon = r.get("longitude", r.get("lng"))
            if not nm or lat in (None, "") or lon in (None, ""):
                continue
            n = unicodedata.normalize("NFKC", nm).strip()
            if n.startswith("YouBike2.0_"):
                n = n[len("YouBike2.0_") :]
            out.setdefault(match_key(n), (float(lat), float(lon)))
    return out


def haversine_km(lat1, lon1, lat2, lon2):
    lat1, lon1, lat2, lon2 = (np.radians(v) for v in (lat1, lon1, lat2, lon2))
    h = (
        np.sin((lat2 - lat1) / 2) ** 2
        + np.cos(lat1) * np.cos(lat2) * np.sin((lon2 - lon1) / 2) ** 2
    )
    return 2 * 6371.0088 * np.arcsin(np.sqrt(h))


BAND_EDGES = np.append(np.linspace(0.0, 5.0, 51), np.inf)  # 0.1 km bands to 5 km + open band


def od_table(counts: pd.Series, coords: dict):
    o = counts.index.get_level_values(0).astype(str)
    d = counts.index.get_level_values(1).astype(str)
    ok = np.array([match_key(x) in coords for x in o]) & np.array(
        [match_key(x) in coords for x in d]
    )
    o, d, v = o[ok], d[ok], counts.to_numpy(float)[ok]
    st = pd.Index(sorted(set(o) | set(d)))
    ll = np.array([coords[match_key(x)] for x in st])
    dist = haversine_km(ll[:, 0][:, None], ll[:, 1][:, None], ll[:, 0][None, :], ll[:, 1][None, :])
    band = (np.digitize(dist, BAND_EDGES[1:-1])).astype(np.int16)
    np.fill_diagonal(band, -1)
    obs = np.zeros((len(st), len(st)))
    obs[st.get_indexer(o), st.get_indexer(d)] = v
    return obs, band, dist, int(ok.sum()), int(v.sum())


def fit_gravity_c(obs, band, weights=None, max_iter=3000, tol=1e-6):
    """Doubly constrained gravity T = a(o) b(d) f(band); f fitted (tri-proportional) when None."""
    nb = len(BAND_EDGES) - 1
    cells = band >= 0
    bidx = np.where(cells, band, 0)
    dep, arr = obs.sum(1), obs.sum(0)
    target = np.bincount(band[cells], weights=obs[cells], minlength=nb)
    fit_w = weights is None
    w = np.ones(nb) if fit_w else np.asarray(weights, float)
    b = np.ones(len(dep))
    safe = lambda num, den: np.divide(num, den, out=np.zeros_like(den, dtype=float), where=den > 0)
    for it in range(1, max_iter + 1):
        base = np.where(cells, w[bidx], 0.0)
        a = safe(dep, base @ b)
        b = safe(arr, a @ base)
        E = a[:, None] * base * b[None, :]
        err = 0.5 * np.abs(E.sum(1) - dep).sum() / dep.sum()
        if fit_w:
            fb = np.bincount(band[cells], weights=E[cells], minlength=nb)
            err += 0.5 * np.abs(fb - target).sum() / target.sum()
        if err < tol:
            break
        if fit_w:
            w = w * safe(target, fb)
    return E, w / max(w.max(), 1e-300), it, float(err)


def gravity_analysis(learn: pd.Series, test: pd.Series, reps: int, rng) -> dict:
    coords = station_coords()
    obs_l, band_l, _, _, _ = od_table(learn, coords)
    _, w, it_l, err_l = fit_gravity_c(obs_l, band_l)
    obs, band, dist, kept_pairs, kept_trips = od_table(test, coords)
    E, _, it_t, err_t = fit_gravity_c(obs, band, weights=w)
    T = int(obs.sum())
    observed = obs[obs > 0]
    k_obs = int(np.ceil(0.10 * len(observed)))
    p = (E / E.sum()).ravel()
    own, at_k, npairs = [], [], []
    for _ in range(reps):
        s = rng.multinomial(T, p)
        nz = s[s > 0]
        own.append(top_share(nz, 0.10))
        at_k.append(top_k_share(nz, k_obs))
        npairs.append(len(nz))
    return {
        "scope": "test split; pairs with both ends matched to station-list coordinates by exact name key",
        "pairs": int(len(observed)),
        "trips": T,
        "pairs_dropped_no_coords_share": float(1 - kept_pairs / len(test)),
        "trips_dropped_no_coords_share": float(1 - kept_trips / test.sum()),
        "learn_fit_sweeps": it_l,
        "learn_fit_error": err_l,
        "test_fit_sweeps": it_t,
        "test_fit_error": err_t,
        "observed_mean_trip_km": float((obs * dist).sum() / T),
        "gravity_mean_trip_km": float((E * dist).sum() / E.sum()),
        "observed_top10pct": top_share(observed, 0.10),
        "null_pairs_mean": float(np.mean(npairs)),
        "null_top10pct_of_null_nonempty_mean": float(np.mean(own)),
        "K_equal_10pct_of_observed_pairs": k_obs,
        "null_topK_share_mean": float(np.mean(at_k)),
        "null_topK_share_max": float(max(at_k)),
        "spec": "doubly constrained, 0.1 km bands to 5 km + open band, deterrence fitted on learn, held fixed on test; 20 multinomial samples",
    }


def pair_counts(t: pd.DataFrame) -> pd.Series:
    t = t[t["o"].notna() & t["d"].notna() & (t["o"].astype(str) != "") & (t["d"].astype(str) != "")]
    t = t[t["o"].astype(str) != t["d"].astype(str)]
    c = t.groupby(["o", "d"], observed=True).size()
    c = c[c > 0]
    return c.sort_values(ascending=False, kind="mergesort")


def null_analysis(counts: pd.Series, reps: int, rng) -> dict:
    o = counts.index.get_level_values(0).astype(str)
    d = counts.index.get_level_values(1).astype(str)
    st = pd.Index(sorted(set(o) | set(d)))
    oi, di = st.get_indexer(o), st.get_indexer(d)
    n = len(st)
    obs = np.zeros((n, n))
    obs[oi, di] = counts.to_numpy(float)
    T = int(obs.sum())
    exp = np.outer(obs.sum(1), obs.sum(0))
    np.fill_diagonal(exp, 0.0)
    exp *= T / exp.sum()
    p = (exp / exp.sum()).ravel()
    k_obs = int(np.ceil(0.10 * len(counts)))
    possible = n * (n - 1)
    shares, shares_k, pairs, ginis = [], [], [], []
    for _ in range(reps):
        s = rng.multinomial(T, p)
        nz = s[s > 0]
        shares.append(top_share(nz, 0.10))
        shares_k.append(top_k_share(nz, k_obs))
        pairs.append(len(nz))
        ginis.append(gini(nz))
    lift = counts.to_numpy(float) / exp[oi, di]
    lift_df = pd.DataFrame(
        {
            "origin": o,
            "dest": d,
            "observed": counts.to_numpy(int),
            "expected": exp[oi, di],
            "lift": lift,
        }
    )
    return {
        "stations": n,
        "trips": T,
        "possible_cells": possible,
        "null_pairs_mean": float(np.mean(pairs)),
        "null_gini_mean": float(np.mean(ginis)),
        "null_top10pct_of_null_nonempty_mean": float(np.mean(shares)),
        "null_top10pct_range": [float(min(shares)), float(max(shares))],
        "observed_top10pct": top_share(counts.to_numpy(), 0.10),
        "K_equal_10pct_of_observed_pairs": k_obs,
        "null_topK_share_mean": float(np.mean(shares_k)),
        "null_topK_share_max": float(max(shares_k)),
        "note": (
            "independent null is the easy null (ignores distance); the like-for-like figure is "
            "null_topK_share_* (same NUMBER of top cells as the observed top 10%)"
        ),
    }, lift_df


def lift_tables(lift_df: pd.DataFrame) -> dict:
    coords = station_coords()

    def km(o, d):
        a, b = coords.get(match_key(o)), coords.get(match_key(d))
        return float(haversine_km(a[0], a[1], b[0], b[1])) if a and b else float("nan")

    lift_df = lift_df.copy()
    cols = ["origin", "dest", "observed", "expected", "lift", "km"]
    raw = lift_df.sort_values(["lift", "observed"], ascending=[False, False]).head(20)
    flt = lift_df[(lift_df["expected"] >= 5) & (lift_df["observed"] >= 30)]
    flt = flt.sort_values("lift", ascending=False).head(20).copy()
    raw = raw.copy()
    raw["km"] = [km(o, d) for o, d in zip(raw["origin"], raw["dest"])]
    flt["km"] = [km(o, d) for o, d in zip(flt["origin"], flt["dest"])]
    w = lift_df.sample(min(len(lift_df), 20000), random_state=0)
    w_km = np.array([km(o, d) for o, d in zip(w["origin"], w["dest"])])
    trip_weighted_median_km = float(pd.Series(w_km).repeat(w["observed"].to_numpy()).median())
    return {
        "top20_filtered_median_km": float(flt["km"].median()),
        "trip_weighted_median_km_sample": trip_weighted_median_km,
        "distance_note": (
            "filtered top-lift pairs are mostly short hops (MRT exit to a nearby school/park; "
            "median km in top20_filtered_median_km vs trip-weighted median in "
            "trip_weighted_median_km_sample); the independent null ignores distance, so these "
            "lifts mostly reflect short distances, not a corridor effect beyond distance"
        ),
        "top20_unfiltered": raw[cols].round(4).to_dict("records"),
        "top20_unfiltered_median_observed": float(raw["observed"].median()),
        "top20_unfiltered_max_observed": int(raw["observed"].max()),
        "top20_unfiltered_median_expected": float(raw["expected"].median()),
        "top20_filtered_expected_ge5_observed_ge30": flt[cols].round(4).to_dict("records"),
        "top20_filtered_min_observed": int(flt["observed"].min()) if len(flt) else None,
        "pairs_passing_filter": int(
            ((lift_df["expected"] >= 5) & (lift_df["observed"] >= 30)).sum()
        ),
    }


def compute() -> dict:
    trips = load_trips()
    trips["month"] = trips["rent_hour"].dt.month
    res: dict = {"note": "audit agent C; independent recomputation from data/raw; association only"}
    variants = {
        "spec_names_dedup_noDurationFilter": trips[~trips["dup"]],
        "names_dedup_pipelineDurationFilters": trips[~trips["dup"] & trips["pipe_keep"]],
        "names_noDedup_pipelineDurationFilters": trips[trips["pipe_keep"]],
    }
    res["variants"] = {}
    for vname, t in variants.items():
        res["variants"][vname] = {
            s: concentration(pair_counts(t[t["month"].isin(m)]).to_numpy())
            for s, m in SPLIT_MONTHS.items()
        }
        res["variants"][vname]["full_year"] = concentration(pair_counts(t).to_numpy())

    # Name-key matching against the station lists (exact key only), to size the
    # effect of the pipeline dropping unmatched ends.
    keys = station_keys()
    names = pd.Series(pd.concat([trips["o"].astype(str), trips["d"].astype(str)]).unique())
    matched = {n: (match_key(n) in keys) for n in names}
    t = trips[trips["pipe_keep"]]
    om = t["o"].astype(str).map(matched)
    dm = t["d"].astype(str).map(matched)
    res["exact_key_station_match"] = {
        "distinct_names": int(len(names)),
        "names_matched_exact_key": int(sum(matched.values())),
        "trip_ends_matched_share": float((om.sum() + dm.sum()) / (2 * len(t))),
        "trips_both_ends_matched_share": float((om & dm).mean()),
    }
    res["variants"]["exactkey_both_ends_matched_noDedup_pipelineFilters"] = {
        s: concentration(pair_counts(t[(om & dm) & t["month"].isin(m)]).to_numpy())
        for s, m in SPLIT_MONTHS.items()
    }

    base = variants["spec_names_dedup_noDurationFilter"]
    rng = np.random.default_rng(SEED)
    res["null_independent"] = {}
    res["lift"] = {}
    counts_by = {s: pair_counts(base[base["month"].isin(m)]) for s, m in SPLIT_MONTHS.items()}
    for s, c in counts_by.items():
        summary, lift_df = null_analysis(c, 20, rng)
        res["null_independent"][s] = summary
        if s == "test":
            res["lift"]["test"] = lift_tables(lift_df)
    res["null_gravity"] = gravity_analysis(
        counts_by["learn"], counts_by["test"], 20, np.random.default_rng(SEED)
    )
    # Same null on the pipeline-like variant (duration filters, no dedup) for a like-for-like check
    pl = variants["names_noDedup_pipelineDurationFilters"]
    res["null_independent_pipeline_like_test"], _ = null_analysis(
        pair_counts(pl[pl["month"].isin(range(10, 13))]), 20, np.random.default_rng(SEED)
    )

    def topn(c, n=100):
        c = c.sort_values(ascending=False, kind="mergesort")
        cutoff = c.iloc[n - 1]
        return set(c.index[:n]), int(cutoff), int((c == cutoff).sum())

    a, ca, ta = topn(counts_by["learn"])
    b, cb, tb = topn(counts_by["test"])
    av, _, _ = topn(counts_by["validate"])
    res["stability"] = {
        "learn_vs_test_top100_jaccard": len(a & b) / len(a | b),
        "learn_vs_validate_top100_jaccard": len(a & av) / len(a | av),
        "rank100_count_learn": ca,
        "ties_at_rank100_learn": ta,
        "rank100_count_test": cb,
        "ties_at_rank100_test": tb,
    }
    full = pair_counts(base)
    res["top10_full_year"] = [
        {"origin": o, "dest": d, "trips": int(v)} for (o, d), v in full.head(10).items()
    ]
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
    print(json.dumps(r["variants"]["spec_names_dedup_noDurationFilter"]["test"], indent=1))
