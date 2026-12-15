"""EXPLORATORY: H3 with the nearest rain gauge. Runs analysis_plan_nearest_gauge.md once.

Rules: research/rain_gauges/analysis_plan_nearest_gauge.md as committed in 8e7d574, plus
the decisions fixed before the run in results/run_log.txt.

Usage (from the repository root):
    python research/rain_gauges/06_run_nearest_gauge_h3.py <repo_root> [--debug-learn <out_dir>]

The official run takes no option and reports learn, validate and test. --debug-learn
evaluates learn only and writes to <out_dir>; its outputs are not results.

Everything this script reports is EXPLORATORY. The citywide H3 (version A) stays the
main result and is read from reports/metrics/h3_rain.json, not recomputed.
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

PLAN_COMMIT = "8e7d574"
SEED = 42  # project.random_seed, as in the plan
RESAMPLES = 2_000
WINDOW_DAYS = 14
MIN_CONTROLS = 3
RAIN_MM = 0.5
DRY_BUFFER = 2
TRACE = -9.8
SERVICE = (6, 24)
REFERENCE = "466920"
OUTAGE_DATE = pd.Timestamp("2023-08-03")
SPLITS = ("learn", "validate", "test")

HERE = Path(__file__).resolve().parent
PLAN = "research/rain_gauges/analysis_plan_nearest_gauge.md"
INPUTS = ("research/rain_gauges/codis_hourly_precip_2023.csv", "research/rain_gauges/station_to_gauge.csv")


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def provenance(repo: Path) -> dict:
    def git(*args: str) -> bytes:
        return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True).stdout

    record = {
        "run_started_utc": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "head_commit": git("rev-parse", "HEAD").decode().strip(),
        "plan_commit": git("rev-parse", PLAN_COMMIT).decode().strip(),
        "files": {},
    }
    for path in (PLAN, *INPUTS):
        on_disk, committed = sha((repo / path).read_bytes()), sha(git("show", f"{PLAN_COMMIT}:{path}"))
        record["files"][path] = {"sha256_on_disk": on_disk, "sha256_committed": committed, "match": on_disk == committed}
    if not all(f["match"] for f in record["files"].values()):
        raise SystemExit(f"STOP: a file differs from commit {PLAN_COMMIT}: {record['files']}")
    return record


# --------------------------------------------------------------------------------------
# Rain flags
# --------------------------------------------------------------------------------------


def gauge_table(repo: Path, hours: pd.DataFrame) -> pd.DataFrame:
    """Raw hourly values, one column per gauge, on the hours.parquet hour_start grid."""
    raw = pd.read_csv(repo / INPUTS[0], dtype={"station_id": str, "precip_flag": str})
    observed = pd.to_datetime(raw["observed_at"])
    observed = observed.where(observed.dt.minute != 59, observed + pd.Timedelta(minutes=1))  # 23:59 = 24:00
    raw["hour_start"] = (observed - pd.Timedelta(hours=1)).astype("datetime64[us]")
    wide = raw.pivot(index="hour_start", columns="station_id", values="precip_raw")
    return wide.reindex(hours["hour_start"])


def flags(value: pd.Series, reference: pd.Series) -> pd.DataFrame:
    """Missing, rainy and dry flags for one area, from its gauge and 466920 (plan section 3)."""
    def missing(v: pd.Series) -> pd.Series:
        return v.isna() | ((v < 0) & (v != TRACE))

    miss = missing(value) | missing(reference)
    rainy = ~miss & (value >= RAIN_MM)
    clear = (value == 0.0) & (reference == 0.0)  # present, no rain, no trace, at both gauges
    dry = clear.copy()
    for k in range(1, DRY_BUFFER + 1):
        dry &= clear.shift(k, fill_value=False)  # a missing or wet hour before means not dry
    return pd.DataFrame({"missing": miss.to_numpy(), "rainy": rainy.to_numpy(), "dry": dry.to_numpy()})


# --------------------------------------------------------------------------------------
# Matching (same as src/youbike_patterns/analysis/rain.py, within one area)
# --------------------------------------------------------------------------------------


def match(frame: pd.DataFrame, treated: pd.Series, control: pd.Series) -> pd.DataFrame:
    keys = ["hour_of_day", "day_type", "split"]
    cols = [*keys, "hour_start", "date", "rentals"]
    t, c = frame.loc[treated, cols], frame.loc[control, cols]
    pairs = t.merge(c, on=keys, suffixes=("", "_control"))
    gap = (pairs["date_control"] - pairs["date"]).abs()
    pairs = pairs[(gap <= pd.Timedelta(days=WINDOW_DAYS)) & (pairs["hour_start"] != pairs["hour_start_control"])]
    summary = pairs.groupby("hour_start").agg(control_rentals=("rentals_control", "mean"), controls=("rentals_control", "size"))
    out = t.join(summary, on="hour_start", how="inner")
    out = out[out["controls"] >= MIN_CONTROLS].reset_index(drop=True)
    out["log_ratio"] = np.log((out["rentals"] + 1.0) / (out["control_rentals"] + 1.0))
    return out


# --------------------------------------------------------------------------------------
# Pooled estimate and bootstrap
# --------------------------------------------------------------------------------------


def pooled(rows: pd.DataFrame, weights: pd.Series) -> float:
    if rows.empty:
        return float("nan")
    means = rows.groupby("area")["log_ratio"].mean()
    w = weights.loc[means.index]
    return float(np.expm1((means * w).sum() / w.sum()))  # weights rescaled over areas present


def bootstrap(rows: pd.DataFrame, weights: pd.Series) -> list[float] | None:
    if rows.empty:
        return None
    rng = np.random.default_rng(SEED)
    dates = np.sort(rows["date"].unique())
    codes = pd.Categorical(rows["date"], categories=dates).codes
    area_codes, areas = pd.factorize(rows["area"])
    lr = rows["log_ratio"].to_numpy()
    w = weights.loc[areas].to_numpy()
    # per (date, area) sums and counts, so each resample is a weighted count of dates
    n_d, n_a = len(dates), len(areas)
    s = np.zeros((n_d, n_a)); n = np.zeros((n_d, n_a))
    np.add.at(s, (codes, area_codes), lr); np.add.at(n, (codes, area_codes), 1)
    out = np.empty(RESAMPLES)
    for b in range(RESAMPLES):
        mult = np.bincount(rng.integers(0, n_d, size=n_d), minlength=n_d)
        tot_s, tot_n = mult @ s, mult @ n
        present = tot_n > 0
        means = tot_s[present] / tot_n[present]
        out[b] = np.expm1((means * w[present]).sum() / w[present].sum())
    low, high = np.quantile(out, [0.025, 0.975])
    return [float(low), float(high)]


# --------------------------------------------------------------------------------------
# Main
# --------------------------------------------------------------------------------------


def build(repo: Path) -> dict:
    hours = pd.read_parquet(repo / "data/processed/hours.parquet", columns=["hour_start", "date", "hour_of_day", "day_type", "split"])
    hours["hour_start"] = hours["hour_start"].astype("datetime64[us]")
    gauges = gauge_table(repo, hours)
    if gauges.isna().all(axis=1).any():
        raise SystemExit("STOP: some hours of hours.parquet have no CODiS row")

    s2g = pd.read_csv(repo / INPUTS[1], dtype={"station_id": str, "nearest_gauge_id": str})
    area_of = s2g.set_index("station_id")["nearest_gauge_id"]
    counts = pd.read_parquet(repo / "data/processed/counts/station_hour.parquet", columns=["station_id", "hour_start", "departures"])
    counts["station_id"] = counts["station_id"].astype(str)
    counts = counts[counts["station_id"].isin(area_of.index)]
    counts["area"] = counts["station_id"].map(area_of)
    counts["hour_start"] = counts["hour_start"].astype("datetime64[us]")
    by_area = counts.groupby(["area", "hour_start"])["departures"].sum()

    areas = sorted(area_of.unique())
    stations = area_of.value_counts()
    frames = {}
    for area in areas:
        f = hours.copy()
        f["rentals"] = by_area.get(area, pd.Series(dtype=float)).reindex(f["hour_start"], fill_value=0).to_numpy(dtype=float)
        frames[area] = f
    learn = hours["split"].to_numpy() == "learn"
    learn_dep = pd.Series({a: frames[a]["rentals"].to_numpy()[learn].sum() for a in areas})
    weights = learn_dep / learn_dep.sum()
    return {"hours": hours, "gauges": gauges, "frames": frames, "areas": areas, "stations": stations, "weights": weights}


def run_version(data: dict, version: str, drop_date: pd.Timestamp | None = None) -> dict:
    hours, gauges = data["hours"], data["gauges"]
    in_service = hours["hour_of_day"].between(SERVICE[0], SERVICE[1] - 1) & (hours["split"] != "unassigned")
    keep = pd.Series(True, index=hours.index) if drop_date is None else hours["date"] != drop_date
    matched, placebo, check = [], [], {}
    for area in data["areas"]:
        gauge = area if version == "C" else REFERENCE
        fl = flags(gauges[gauge].reset_index(drop=True), gauges[REFERENCE].reset_index(drop=True))
        f = data["frames"][area]
        rainy = in_service & keep & fl["rainy"]
        dry = in_service & keep & fl["dry"]
        m = match(f, rainy, dry)
        m["area"] = area
        matched.append(m)
        pl = match(f, dry, dry)
        pl["area"] = area
        placebo.append(pl)
        check[area] = {s: {"rainy_hours_in_service": int((rainy & (hours["split"] == s)).sum()),
                           "with_3_dry_matches": int((m["split"] == s).sum())} for s in SPLITS}
        for s in SPLITS:
            check[area][s]["lost"] = check[area][s]["rainy_hours_in_service"] - check[area][s]["with_3_dry_matches"]
    return {"matched": pd.concat(matched, ignore_index=True), "placebo": pd.concat(placebo, ignore_index=True), "check": check}


def summarise(run: dict, data: dict, split: str) -> dict:
    rows = run["matched"][run["matched"]["split"] == split]
    pl = run["placebo"][run["placebo"]["split"] == split]
    per_area = {}
    for area in data["areas"]:
        a = rows[rows["area"] == area]
        per_area[area] = {
            "stations": int(data["stations"][area]),
            "weight_jan_jun": float(data["weights"][area]),
            "rainy_hours_matched": len(a),
            "rainy_days": int(a["date"].nunique()),
            "effect": float(np.expm1(a["log_ratio"].mean())) if len(a) else None,
        }
    return {
        "label": "EXPLORATORY",
        "pooled_change": pooled(rows, data["weights"]),
        "ci_95": bootstrap(rows, data["weights"]),
        "rainy_hours_matched": len(rows),
        "rainy_days": int(rows["date"].nunique()),
        "areas_with_rainy_hours": int(rows["area"].nunique()),
        "placebo_dry_vs_dry": {"hours": len(pl), "pooled_change": pooled(pl, data["weights"])},
        "per_area_descriptive": per_area,
    }


def pct(x: float | None) -> str:
    return "n/a" if x is None or (isinstance(x, float) and np.isnan(x)) else f"{100 * x:+.1f}%"


def ci(c: list[float] | None) -> str:
    return "n/a" if c is None else f"{100 * c[0]:+.1f}% to {100 * c[1]:+.1f}%"


def write_report(path: Path, out: dict) -> None:
    A = out["version_A_published"]
    lines = [
        "# H3 with the nearest rain gauge: EXPLORATORY",
        "",
        "**EXPLORATORY.** The citywide H3 stays the main result: test change -62.6% (95% CI -70.0% to -52.8%), from `reports/metrics/h3_rain.json`. Nothing here changes its verdict. There is no pass or fail. Only the pooled estimate supports a conclusion; per-area numbers are descriptive.",
        "",
        f"Run started {out['provenance']['run_started_utc']} at commit `{out['provenance']['head_commit']}`. Rules: `analysis_plan_nearest_gauge.md` as committed in `{PLAN_COMMIT}`, and the decisions in `run_log.txt`.",
        "",
        "Deviation D1: A14 (zoning files in data/manifest.json, spatial library pinned) not done before the run. The labels were computed earlier and their hashes are committed in 8e7d574, so A14 does not change any input. To be completed when the analysis is integrated into the pipeline. (A14 belongs to H2 and does not touch any H3 input.)",
        "",
        "## Pooled change in rentals, rainy against matched dry hours (EXPLORATORY)",
        "",
        "| Split | A. Current H3, as published | B. 466920 for every area (EXPLORATORY) | C. Nearest gauge (EXPLORATORY) | C minus B, points |",
        "|---|---|---|---|---|",
    ]
    for s in SPLITS:
        a = A[s]["overall"]
        b, c = out["versions"]["B"][s], out["versions"]["C"][s]
        diff = 100 * (c["pooled_change"] - b["pooled_change"])
        lines.append(f"| {s} | {pct(a['change'])} ({ci([a['ci_low'], a['ci_high']])}), {a['rainy_hours']} h | {pct(b['pooled_change'])} ({ci(b['ci_95'])}), {b['rainy_hours_matched']} h | {pct(c['pooled_change'])} ({ci(c['ci_95'])}), {c['rainy_hours_matched']} h | {diff:+.1f} |")
    vb, vc = out["validate_without_2023_08_03"]["B"], out["validate_without_2023_08_03"]["C"]
    lines += [
        f"| validate without 2023-08-03 | not recomputed | {pct(vb['pooled_change'])} ({ci(vb['ci_95'])}), {vb['rainy_hours_matched']} h | {pct(vc['pooled_change'])} ({ci(vc['ci_95'])}), {vc['rainy_hours_matched']} h | {100 * (vc['pooled_change'] - vb['pooled_change']):+.1f} |",
        "",
        "B and C use the same 1,222 typed stations, the same Jan-Jun weights and the same new dry rule, so C minus B is the effect of changing the gauge. A minus B mixes other changes and is not interpreted. C minus B is a point difference only.",
        "",
        "## Dry-against-dry placebo (EXPLORATORY)",
        "",
        "| Split | A (published) | B | C |",
        "|---|---|---|---|",
    ]
    for s in SPLITS:
        lines.append(f"| {s} | {pct(A[s]['placebo_dry_vs_dry']['change'])} | {pct(out['versions']['B'][s]['placebo_dry_vs_dry']['pooled_change'])} | {pct(out['versions']['C'][s]['placebo_dry_vs_dry']['pooled_change'])} |")
    lines += ["", "## Per area, test split, version C (EXPLORATORY, descriptive only, no verdict or ranking)", "",
              "| Gauge (area) | Stations | Jan-Jun weight | Matched rainy hours | Rainy days | Change |", "|---|---|---|---|---|---|"]
    for area, v in out["versions"]["C"]["test"]["per_area_descriptive"].items():
        lines.append(f"| {area} | {v['stations']} | {v['weight_jan_jun']:.3f} | {v['rainy_hours_matched']} | {v['rainy_days']} | {pct(v['effect'])} |")
    lines += ["", "## Check before running: rainy hours lost to the 3-match rule (plan section 7, version C, rain data only)", "",
              "| Gauge (area) | " + " | ".join(f"{s}: rainy / kept / lost" for s in SPLITS) + " |", "|---|---|---|---|"]
    for area, v in out["pre_run_check"]["C"].items():
        lines.append(f"| {area} | " + " | ".join(f"{v[s]['rainy_hours_in_service']} / {v[s]['with_3_dry_matches']} / {v[s]['lost']}" for s in SPLITS) + " |")
    tot = {s: sum(v[s]["lost"] for v in out["pre_run_check"]["C"].values()) for s in SPLITS}
    lines += ["", f"Lost in total (version C): learn {tot['learn']}, validate {tot['validate']}, test {tot['test']}. The rule was not loosened.", "",
              "## Notes", "",
              "- Change is exp(weighted mean of area mean log ratios) - 1. Weights are each area's share of Jan-Jun departures, rescaled over the areas that have matched rainy hours.",
              "- The 95% interval resamples whole calendar dates for the whole city, 2,000 times, seed 42.",
              "- \"Validate without 2023-08-03\" removes that date's hours from both rainy and dry hours before matching.",
              "- Limits (plan section 8): 466920 can miss drizzle elsewhere; 117 stations are more than 3 km from their gauge; rain is measured at the gauge, not the dock; any result is an association.",
              "- Full numbers are in `h3_nearest_gauge.json`."]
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
        f.write(f"- HEAD commit: {prov['head_commit']}\n- Plan commit: {prov['plan_commit']}\n")
        for path, rec in prov["files"].items():
            f.write(f"- {path}: on disk {rec['sha256_on_disk']}, committed {rec['sha256_committed']}, match {rec['match']}\n")
    print(json.dumps(prov, indent=1), flush=True)

    data = build(repo)
    splits = ("learn",) if debug else SPLITS
    out = {"label": "EXPLORATORY", "provenance": prov,
           "main_result_not_replaced": "Citywide H3, test: -62.6% (95% CI -70.0% to -52.8%), reports/metrics/h3_rain.json",
           "version_A_published": json.loads((repo / "reports/metrics/h3_rain.json").read_text(encoding="utf-8"))["splits"],
           "weights_jan_jun": data["weights"].to_dict(), "versions": {}, "pre_run_check": {}}
    for version in ("B", "C"):
        run = run_version(data, version)
        out["pre_run_check"][version] = run["check"]
        out["versions"][version] = {s: summarise(run, data, s) for s in splits}
        print(f"version {version} done", flush=True)
    if not debug:
        out["validate_without_2023_08_03"] = {v: summarise(run_version(data, v, OUTAGE_DATE), data, "validate") for v in ("B", "C")}
    (out_dir / "h3_nearest_gauge.json").write_text(json.dumps(out, indent=1, default=str), encoding="utf-8", newline="\n")
    if not debug:
        write_report(out_dir / "h3_nearest_gauge_report.md", out)
    finished = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    with log.open("a", encoding="utf-8", newline="\n") as f:
        f.write(f"- finished {finished}\n")
    print("finished", finished, flush=True)


if __name__ == "__main__":
    main()
