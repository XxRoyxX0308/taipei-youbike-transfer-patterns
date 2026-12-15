"""H2 v2: run the pre-registered test once. Validate first (not used for the verdict), then test.

Rules: research/h2_landuse/preregistration_v2_DRAFT.md as committed in 8e7d574, plus the
decisions fixed before the run in results/run_log.txt (D1 to D5 and the listed defaults).

Usage (from the repository root):
    python research/h2_landuse/07_run_h2.py <repo_root> [--debug-learn <out_dir>]

The official run takes no option. It evaluates validate, then test, and writes
results/h2_results.json, results/h2_report.md and appends to results/run_log.txt.
--debug-learn evaluates the learn split only and writes to <out_dir>; it was used for
debugging (D5) and its outputs are not results.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

PREREG_COMMIT = "8e7d574"
SEED = 20261206  # draws, shuffles and resamples (v1)
TIE_SEED = 42  # project.random_seed, tie order in the deciles only (A17)
VOLUME_DRAWS = 2_000
SHUFFLES = 1_000
RESAMPLES = 2_000
ALPHA = 0.05
MIN_EFFECT = 0.02  # 2.0 percentage points
LABELS = ("work_school", "residential", "mixed")
FIXED_LEVELS = {"split": ["learn", "validate", "test", "unassigned"], "day_type": ["workday", "day_off"],
                "period": ["am_peak", "pm_peak", "off_peak"]}

HERE = Path(__file__).resolve().parent
PREREG = "research/h2_landuse/preregistration_v2_DRAFT.md"
LABEL_FILE = "research/h2_landuse/station_landuse_labels.csv"


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def provenance(repo: Path) -> dict:
    def git(*args: str) -> bytes:
        return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True).stdout

    record = {
        "run_started_utc": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "head_commit": git("rev-parse", "HEAD").decode().strip(),
        "prereg_commit": git("rev-parse", PREREG_COMMIT).decode().strip(),
        "files": {},
    }
    for path in (PREREG, LABEL_FILE):
        on_disk = sha256_bytes((repo / path).read_bytes())
        committed = sha256_bytes(git("show", f"{PREREG_COMMIT}:{path}"))
        record["files"][path] = {"sha256_on_disk": on_disk, "sha256_committed": committed, "match": on_disk == committed}
    if not all(f["match"] for f in record["files"].values()):
        raise SystemExit(f"STOP: a file differs from commit {PREREG_COMMIT}: {record['files']}")
    return record


# --------------------------------------------------------------------------------------
# Data
# --------------------------------------------------------------------------------------


def load_trips(repo: Path, all_ids: pd.Index) -> pd.DataFrame:
    """Trips with station IDs as categoricals over the full station list (saves memory)."""
    columns = ["rent_hour", "origin_id", "dest_id", "split", "day_type", "period"]
    id_type = pd.CategoricalDtype(all_ids)
    frames = []
    for path in sorted((repo / "data/processed/trips").glob("month=*/*.parquet")):
        frame = pq.read_table(path, columns=columns).to_pandas()
        for c in ("origin_id", "dest_id"):
            before = int(frame[c].notna().sum())
            frame[c] = frame[c].astype(id_type)
            if int(frame[c].notna().sum()) != before:
                raise SystemExit(f"STOP: {path} has station IDs that are not in stations.parquet")
        for c, values in FIXED_LEVELS.items():
            frame[c] = frame[c].astype(str).astype(pd.CategoricalDtype(values))
            if frame[c].isna().any():
                raise SystemExit(f"STOP: {path} has an unexpected {c} value")
        frames.append(frame)
    return pd.concat(frames, ignore_index=True)


def load_inputs(repo: Path) -> dict:
    stations = pd.read_parquet(repo / "data/processed/stations.parquet", columns=["station_id", "city", "tag_mrt"])
    stations["station_id"] = stations["station_id"].astype(str)
    taipei = stations[stations["city"] == "Taipei City"].set_index("station_id")

    labels = pd.read_csv(repo / LABEL_FILE, dtype={"station_id": str}).set_index("station_id")
    if set(labels.index) != set(taipei.index):
        raise SystemExit("STOP: label file and Taipei City station list differ")
    labels = labels.loc[taipei.index]

    trips = load_trips(repo, pd.Index(stations["station_id"]))
    hours = pd.read_parquet(repo / "data/processed/hours.parquet", columns=["date", "day_type", "split"])
    return {"taipei": taipei, "labels": labels, "trips": trips, "hours": hours}


def learn_volumes(trips: pd.DataFrame, ids: pd.Index) -> pd.DataFrame:
    """Learn-split trip ends, departures and arrivals per Taipei station, all hours and day types."""
    learn = trips[trips["split"] == "learn"]
    dep = learn["origin_id"].astype(str).value_counts().reindex(ids, fill_value=0)
    arr = learn["dest_id"].astype(str).value_counts().reindex(ids, fill_value=0)
    out = pd.DataFrame({"departures": dep, "arrivals": arr})
    out["trip_ends"] = out["departures"] + out["arrivals"]
    with np.errstate(invalid="ignore", divide="ignore"):
        out["departure_share"] = out["departures"] / out["trip_ends"]
    return out


# --------------------------------------------------------------------------------------
# Measures
# --------------------------------------------------------------------------------------


class SplitData:
    """Per-station and per-day AM/PM destination counts for one split."""

    def __init__(self, trips: pd.DataFrame, hours: pd.DataFrame, split: str, taipei_ids: pd.Index, drop_dest: set[str]):
        in_split = trips[trips["split"] == split]
        ends = pd.concat([in_split["origin_id"].dropna().astype(str), in_split["dest_id"].dropna().astype(str)])
        self.population = pd.Index(sorted(set(ends) & set(taipei_ids) - drop_dest))

        m = in_split[
            (in_split["day_type"] == "workday")
            & in_split["period"].isin(["am_peak", "pm_peak"])
            & in_split["origin_id"].notna()
            & in_split["dest_id"].notna()
            & in_split["dest_id"].isin(taipei_ids)
            & ~in_split["dest_id"].isin(drop_dest)
        ].copy()
        m["dest_id"] = m["dest_id"].astype(str)
        m["date"] = m["rent_hour"].dt.normalize()
        self.n_trips = {"am": int((m["period"] == "am_peak").sum()), "pm": int((m["period"] == "pm_peak").sum())}

        workdays = hours[(hours["split"] == split) & (hours["day_type"] == "workday")]["date"].drop_duplicates().sort_values()
        self.days = pd.DatetimeIndex(workdays)
        self.stations = self.population  # every measured destination has a trip end in the split
        missing = set(m["dest_id"]) - set(self.stations)
        if missing:
            raise SystemExit(f"STOP: {len(missing)} destinations outside the population")

        def matrix(period: str) -> np.ndarray:
            part = m[m["period"] == period]
            table = pd.crosstab(part["date"], part["dest_id"]).reindex(index=self.days, columns=self.stations, fill_value=0)
            return table.to_numpy(dtype=np.int64)

        self.am_day = matrix("am_peak")  # days x stations
        self.pm_day = matrix("pm_peak")
        extra_days = set(m["date"]) - set(self.days)
        if extra_days:
            raise SystemExit(f"STOP: trips on {len(extra_days)} dates that are not workdays of the split")
        self.am = self.am_day.sum(axis=0).astype(float)
        self.pm = self.pm_day.sum(axis=0).astype(float)
        self.n_am, self.n_pm = self.am.sum(), self.pm.sum()

    def deltas(self, w: np.ndarray, r: np.ndarray) -> tuple[float, float]:
        """w, r: weights over self.stations (0/1 for labels, shares for S3)."""
        d_w = w @ self.am / self.n_am - w @ self.pm / self.n_pm
        d_r = r @ self.pm / self.n_pm - r @ self.am / self.n_am
        return float(d_w), float(d_r)

    def bootstrap(self, w: np.ndarray, r: np.ndarray) -> dict:
        rng = np.random.default_rng(SEED)
        am_w, am_r, am_n = self.am_day @ w, self.am_day @ r, self.am_day.sum(axis=1)
        pm_w, pm_r, pm_n = self.pm_day @ w, self.pm_day @ r, self.pm_day.sum(axis=1)
        n_days = len(self.days)
        out_w, out_r = np.empty(RESAMPLES), np.empty(RESAMPLES)
        for b in range(RESAMPLES):
            idx = rng.integers(0, n_days, size=n_days)
            a_n, p_n = am_n[idx].sum(), pm_n[idx].sum()
            out_w[b] = am_w[idx].sum() / a_n - pm_w[idx].sum() / p_n
            out_r[b] = pm_r[idx].sum() / p_n - am_r[idx].sum() / a_n
        q = lambda x: [float(v) for v in np.quantile(x, [0.025, 0.975])]  # noqa: E731
        return {"work_school": q(out_w), "residential": q(out_r), "workdays": n_days}


# --------------------------------------------------------------------------------------
# Nulls
# --------------------------------------------------------------------------------------


def strata(population: pd.Index, volumes: pd.DataFrame, taipei: pd.DataFrame, with_mrt: bool) -> np.ndarray:
    """Decile of learn trip ends (random tie order, seed 42), optionally x tag_mrt x departure-share tercile."""
    vol = volumes.loc[population, "trip_ends"].to_numpy()
    tie = np.random.default_rng(TIE_SEED).permutation(len(population))
    order = tie[np.argsort(vol[tie], kind="stable")]
    decile = np.empty(len(population), dtype=int)
    for k, chunk in enumerate(np.array_split(order, 10)):
        decile[chunk] = k
    if not with_mrt:
        return decile
    mrt = taipei.loc[population, "tag_mrt"].to_numpy().astype(int)
    share = volumes.loc[population, "departure_share"].to_numpy()
    tie2 = np.random.default_rng(TIE_SEED).permutation(len(population))
    share_for_sort = np.where(np.isnan(share), -1.0, share)  # stations with no learn trips sort first
    order2 = tie2[np.argsort(share_for_sort[tie2], kind="stable")]
    tercile = np.empty(len(population), dtype=int)
    for k, chunk in enumerate(np.array_split(order2, 3)):
        tercile[chunk] = k
    return decile * 100 + mrt * 10 + tercile


def volume_null(data: SplitData, members: np.ndarray, stratum: np.ndarray, measure: str) -> np.ndarray:
    """Delta of random station sets with the same count per stratum as `members` (boolean)."""
    rng = np.random.default_rng(SEED)
    groups = {s: np.flatnonzero(stratum == s) for s in np.unique(stratum)}
    need = {s: int(members[idx].sum()) for s, idx in groups.items()}
    out = np.empty(VOLUME_DRAWS)
    for b in range(VOLUME_DRAWS):
        pick = np.zeros(len(members))
        for s, idx in groups.items():
            if need[s]:
                pick[rng.choice(idx, size=need[s], replace=False)] = 1.0
        d_w, d_r = data.deltas(pick, pick)
        out[b] = d_w if measure == "work_school" else d_r
    return out


def shuffled_null(data: SplitData, labels: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    rng = np.random.default_rng(SEED)
    out_w, out_r = np.empty(SHUFFLES), np.empty(SHUFFLES)
    for b in range(SHUFFLES):
        perm = rng.permutation(labels)
        out_w[b], out_r[b] = data.deltas((perm == "work_school").astype(float), (perm == "residential").astype(float))
    return out_w, out_r


def holm(p: dict[str, float]) -> dict[str, float]:
    keys = sorted(p, key=p.get)
    m = len(keys)
    adjusted, running = {}, 0.0
    for i, k in enumerate(keys):
        running = max(running, min(1.0, (m - i) * p[k]))
        adjusted[k] = running
    return adjusted


# --------------------------------------------------------------------------------------
# One analysis
# --------------------------------------------------------------------------------------


def evaluate(data: SplitData, labels: pd.Series, volumes: pd.DataFrame, taipei: pd.DataFrame, with_mrt: bool = False) -> dict:
    lab = labels.loc[data.stations].to_numpy()
    w = (lab == "work_school").astype(float)
    r = (lab == "residential").astype(float)
    d_w, d_r = data.deltas(w, r)
    stratum = strata(data.stations, volumes, taipei, with_mrt)
    null_w = volume_null(data, w.astype(bool), stratum, "work_school")
    null_r = volume_null(data, r.astype(bool), stratum, "residential")
    sh_w, sh_r = shuffled_null(data, lab)
    boot = data.bootstrap(w, r)

    obs = {"work_school": d_w, "residential": d_r}
    vol = {"work_school": null_w, "residential": null_r}
    shuf = {"work_school": sh_w, "residential": sh_r}
    p = {k: float((1 + np.sum(vol[k] >= obs[k])) / (VOLUME_DRAWS + 1)) for k in obs}
    p_holm = holm(p)

    measures = {}
    for k in obs:
        ci = boot[k]
        p95 = float(np.percentile(shuf[k], 95))
        conditions = {
            "holm_p_le_0.05": p_holm[k] <= ALPHA,
            "ci_entirely_above_0": ci[0] > 0,
            "effect_ge_2_points": obs[k] >= MIN_EFFECT,
            "above_shuffled_95th_percentile": obs[k] > p95,
        }
        measures[k] = {
            "delta": obs[k],
            "stations_in_set": int((lab == k).sum()),
            "volume_null": {"p_one_sided": p[k], "p_holm": p_holm[k], "mean": float(vol[k].mean()),
                            "pct_2_5": float(np.percentile(vol[k], 2.5)), "pct_97_5": float(np.percentile(vol[k], 97.5))},
            "shuffled_null": {"mean": float(shuf[k].mean()), "pct_95": p95},
            "bootstrap_ci_95": ci,
            "conditions": conditions,
            "passes": all(conditions.values()),
            "contradicted": obs[k] < float(np.percentile(vol[k], 2.5)) and ci[1] < 0,
        }
    return {
        "population_stations": len(data.stations),
        "strata": int(len(np.unique(stratum))),
        "trips": data.n_trips,
        "workdays": boot["workdays"],
        "measures": measures,
        "verdict": verdict(measures),
    }


def evaluate_continuous(data: SplitData, labels_frame: pd.DataFrame) -> dict:
    f = labels_frame.loc[data.stations]
    w = (f["commercial_150m"] + f["school_150m"] + f["industrial_150m"]).to_numpy(dtype=float)
    r = f["residential_150m"].to_numpy(dtype=float)
    d_w, d_r = data.deltas(w, r)
    boot = data.bootstrap(w, r)
    return {
        "note": "Point estimate and bootstrap interval only. No null: both nulls draw or shuffle station labels and are not defined for continuous shares (D4).",
        "population_stations": len(data.stations),
        "measures": {"work_school": {"delta": d_w, "bootstrap_ci_95": boot["work_school"]},
                     "residential": {"delta": d_r, "bootstrap_ci_95": boot["residential"]}},
    }


def verdict(measures: dict) -> dict:
    names = {"work_school": "the work/school half (delta_W)", "residential": "the residential half (delta_R)"}
    contradicted = [k for k, v in measures.items() if v["contradicted"]]
    passed = [k for k, v in measures.items() if v["passes"]]
    if contradicted:
        return {"row": 1, "text": "H2 contradicted", "halves": [names[k] for k in contradicted]}
    if len(passed) == 2:
        return {"row": 2, "text": "H2 supported (an association, at zoning level)", "halves": [names[k] for k in passed]}
    if len(passed) == 1:
        return {"row": 3, "text": "H2 partially supported", "halves": [names[k] for k in passed]}
    return {"row": 4, "text": "H2 not supported", "halves": []}


SENSITIVITIES = [
    ("radius_200m", "Radius 200 m (A2)", "label_200m", True),
    ("radius_300m", "Radius 300 m (A2)", "label_300m", True),
    ("radius_500m", "Radius 500 m (A2)", "label_500m", True),
    ("government_as_work", "Government land as work/school (A8)", "label_government_as_work", True),
    ("without_ntu_campus", "Without the NTU main campus (A9)", "label", True),
    ("mrt_proximity_s1", "MRT proximity (v1 S1)", "label", True),
    ("continuous_shares_s3", "Continuous shares (v1 S3)", None, True),
    ("without_industrial", "Without industrial land (NOT PRE-SPECIFIED)", "label_without_industrial", False),
]


def run_split(split: str, inputs: dict, volumes: pd.DataFrame) -> dict:
    taipei, labels, trips, hours = inputs["taipei"], inputs["labels"], inputs["trips"], inputs["hours"]
    ids = taipei.index
    base = SplitData(trips, hours, split, ids, set())
    print(f"[{split}] population {len(base.stations)}, AM trips {base.n_trips['am']}, PM trips {base.n_trips['pm']}", flush=True)
    result = {"primary": evaluate(base, labels["label"], volumes, taipei)}
    print(f"[{split}] primary done: {result['primary']['verdict']['text']}", flush=True)

    sens = {}
    ntu = set(labels.index[labels["in_ntu_main_campus"].astype(str) == "True"])
    for key, title, column, pre in SENSITIVITIES:
        if key == "without_ntu_campus":
            data = SplitData(trips, hours, split, ids, ntu)
            res = evaluate(data, labels[column], volumes, taipei)
            res["stations_removed"] = len(ntu)
        elif key == "mrt_proximity_s1":
            res = evaluate(base, labels[column], volumes, taipei, with_mrt=True)
        elif key == "continuous_shares_s3":
            res = evaluate_continuous(base, labels)
        else:
            res = evaluate(base, labels[column], volumes, taipei)
        res["title"], res["pre_specified"] = title, pre
        sens[key] = res
        print(f"[{split}] {key} done", flush=True)
    result["sensitivities"] = sens
    return result


# --------------------------------------------------------------------------------------
# Report
# --------------------------------------------------------------------------------------


def pts(x: float) -> str:
    return f"{100 * x:+.2f} points"


def ci_text(ci: list[float]) -> str:
    return f"{100 * ci[0]:+.2f} to {100 * ci[1]:+.2f} points"


def yes(flag: bool) -> str:
    return "yes" if flag else "NO"


def measure_table(res: dict) -> list[str]:
    rows = ["| Condition | Delta_W (work/school, AM minus PM) | Delta_R (residential, PM minus AM) |", "|---|---|---|"]
    mw, mr = res["measures"]["work_school"], res["measures"]["residential"]
    rows.append(f"| Effect | {pts(mw['delta'])} | {pts(mr['delta'])} |")
    rows.append(f"| 1. Holm-adjusted p (volume-matched null) <= 0.05 | {mw['volume_null']['p_holm']:.4f} ({yes(mw['conditions']['holm_p_le_0.05'])}) | {mr['volume_null']['p_holm']:.4f} ({yes(mr['conditions']['holm_p_le_0.05'])}) |")
    rows.append(f"| 2. 95% bootstrap interval entirely above 0 | {ci_text(mw['bootstrap_ci_95'])} ({yes(mw['conditions']['ci_entirely_above_0'])}) | {ci_text(mr['bootstrap_ci_95'])} ({yes(mr['conditions']['ci_entirely_above_0'])}) |")
    rows.append(f"| 3. Effect at least 2.0 points | {yes(mw['conditions']['effect_ge_2_points'])} | {yes(mr['conditions']['effect_ge_2_points'])} |")
    rows.append(f"| 4. Above the 95th percentile of the shuffled-label null | 95th pct {pts(mw['shuffled_null']['pct_95'])} ({yes(mw['conditions']['above_shuffled_95th_percentile'])}) | 95th pct {pts(mr['shuffled_null']['pct_95'])} ({yes(mr['conditions']['above_shuffled_95th_percentile'])}) |")
    rows.append(f"| Unadjusted one-sided p | {mw['volume_null']['p_one_sided']:.4f} | {mr['volume_null']['p_one_sided']:.4f} |")
    rows.append(f"| Volume-matched null, 2.5th to 97.5th pct | {pts(mw['volume_null']['pct_2_5'])} to {pts(mw['volume_null']['pct_97_5'])} | {pts(mr['volume_null']['pct_2_5'])} to {pts(mr['volume_null']['pct_97_5'])} |")
    rows.append(f"| Stations in the set | {mw['stations_in_set']} | {mr['stations_in_set']} |")
    rows.append(f"| Passes all four | **{yes(mw['passes'])}** | **{yes(mr['passes'])}** |")
    return rows


def verdict_line(v: dict) -> str:
    return v["text"] + (f": {', '.join(v['halves'])}" if v["halves"] else "")


def sens_table(sens: dict) -> list[str]:
    rows = ["| Analysis | Delta_W | W passes | Delta_R | R passes | Would-be verdict |", "|---|---|---|---|---|---|"]
    for key, res in sens.items():
        mw, mr = res["measures"]["work_school"], res["measures"]["residential"]
        if key == "continuous_shares_s3":
            rows.append(f"| {res['title']} | {pts(mw['delta'])} (CI {ci_text(mw['bootstrap_ci_95'])}) | no null | {pts(mr['delta'])} (CI {ci_text(mr['bootstrap_ci_95'])}) | no null | not applicable |")
        else:
            rows.append(f"| {res['title']} | {pts(mw['delta'])} | {yes(mw['passes'])} | {pts(mr['delta'])} | {yes(mr['passes'])} | {verdict_line(res['verdict'])} |")
    return rows


def write_report(path: Path, out: dict) -> None:
    test, val = out["splits"]["test"], out["splits"]["validate"]
    p = test["primary"]
    lines = [
        "# H2 v2 results",
        "",
        f"Run started {out['provenance']['run_started_utc']} at commit `{out['provenance']['head_commit']}`. Rules: `preregistration_v2_DRAFT.md` as committed in `{PREREG_COMMIT}`, and the decisions in `run_log.txt`.",
        "",
        "## Verdict (test split, Oct-Dec 2023)",
        "",
        f"**{verdict_line(p['verdict'])}.** (Row {p['verdict']['row']} of the verdict table.)",
        "",
        "Deviation D1: A14 (zoning files in data/manifest.json, spatial library pinned) not done before the run. The labels were computed earlier and their hashes are committed in 8e7d574, so A14 does not change any input. To be completed when the analysis is integrated into the pipeline.",
        "",
        f"Population: {p['population_stations']} stations with a trip end in the test split. Trips: {p['trips']['am']} AM and {p['trips']['pm']} PM on {p['workdays']} workdays.",
        "",
        *measure_table(p),
        "",
    ]
    s1 = test["sensitivities"]["mrt_proximity_s1"]
    if p["verdict"]["row"] in (2, 3):
        failed = [k for k in ("work_school", "residential") if p["measures"][k]["passes"] and not s1["measures"][k]["passes"]]
        if failed:
            lines += [f"**MRT proximity.** The main result passes for {', '.join(failed)} but the MRT analysis (S1) fails there. The zoning effect cannot be separated from closeness to MRT exits.", ""]
    lines += [
        "## Sensitivity analyses (test). They cannot change the verdict",
        "",
        "Each is judged on the same four conditions. S3 has no null (D4). \"Without industrial land\" is NOT PRE-SPECIFIED.",
        "",
        *sens_table(test["sensitivities"]),
        "",
        "## Validate split (Jul-Sep 2023): validate, not used for the verdict",
        "",
        f"Would-be verdict on validate: {verdict_line(val['primary']['verdict'])}. Population {val['primary']['population_stations']} stations, {val['primary']['workdays']} workdays.",
        "",
        *measure_table(val["primary"]),
        "",
        "Sensitivity analyses on validate:",
        "",
        *sens_table(val["sensitivities"]),
        "",
        "## Notes",
        "",
        "- Effects are differences in shares, in percentage points.",
        "- Any result is an association, not proof of trip purpose (L5).",
        "- Full numbers are in `h2_results.json`.",
    ]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


def main() -> None:
    repo = Path(sys.argv[1]).resolve()
    debug = "--debug-learn" in sys.argv
    out_dir = Path(sys.argv[sys.argv.index("--debug-learn") + 1]) if debug else HERE / "results"
    out_dir.mkdir(parents=True, exist_ok=True)

    prov = provenance(repo)
    log = out_dir / "run_log.txt"
    with log.open("a", encoding="utf-8", newline="\n") as f:
        f.write(f"\n{'DEBUG (learn only, not a result)' if debug else 'OFFICIAL RUN'} started {prov['run_started_utc']}\n")
        f.write(f"- HEAD commit: {prov['head_commit']}\n- Pre-registration commit: {prov['prereg_commit']}\n")
        for path, rec in prov["files"].items():
            f.write(f"- {path}: on disk {rec['sha256_on_disk']}, committed {rec['sha256_committed']}, match {rec['match']}\n")
    print(json.dumps(prov, indent=1), flush=True)

    inputs = load_inputs(repo)
    volumes = learn_volumes(inputs["trips"], inputs["taipei"].index)
    splits = ["learn"] if debug else ["validate", "test"]
    out = {"provenance": prov, "decisions": "see run_log.txt", "splits": {}}
    for split in splits:
        out["splits"][split] = run_split(split, inputs, volumes)

    (out_dir / "h2_results.json").write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8", newline="\n")
    if not debug:
        write_report(out_dir / "h2_report.md", out)
    finished = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    with log.open("a", encoding="utf-8", newline="\n") as f:
        f.write(f"- finished {finished}\n")
    print("finished", finished, flush=True)


if __name__ == "__main__":
    main()
