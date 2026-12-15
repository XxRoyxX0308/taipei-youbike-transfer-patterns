"""H2 v2: AM/PM destination shares at zoning-labelled stations (pre-registered).

Rules: ``research/h2_landuse/preregistration_v2_DRAFT.md`` as committed in 8e7d574, and the
decisions fixed before the run in ``research/h2_landuse/results/run_log.txt``. The logic is
ported unchanged from ``research/h2_landuse/07_run_h2.py``, which produced the committed
results; ``tests/test_reproduction.py`` checks that this module reproduces them exactly.

* Delta_W: share of AM workday trips ending at work/school stations minus the PM share.
* Delta_R: share of PM workday trips ending at residential stations minus the AM share.
* A half passes if its Holm-adjusted p from the volume-matched null is at most 0.05, its
  95% day-bootstrap interval lies above 0, its effect is at least 2.0 points, and it lies
  above the 95th percentile of the shuffled-label null.

Validate is run once and reported; the verdict comes only from test. Sensitivity analyses
are reported and cannot change the verdict.
"""

from __future__ import annotations

import hashlib
import logging

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

from youbike_patterns.config import Config
from youbike_patterns.io import write_json
from youbike_patterns.layout import DataLayout
from youbike_patterns.organize.local_context import read_landuse_labels

logger = logging.getLogger(__name__)

# Fixed by the pre-registration (v1 and v2). Not configurable on purpose.
PREREG_COMMIT = "8e7d574"
SEED = 20261206  # draws, shuffles and resamples (v1)
TIE_SEED = 42  # project.random_seed, tie order in the deciles only (A17)
VOLUME_DRAWS = 2_000
SHUFFLES = 1_000
RESAMPLES = 2_000
ALPHA = 0.05
MIN_EFFECT = 0.02  # 2.0 percentage points
FIXED_LEVELS = {
    "split": ["learn", "validate", "test", "unassigned"],
    "day_type": ["workday", "day_off"],
    "period": ["am_peak", "pm_peak", "off_peak"],
}
EVALUATED_SPLITS = ("validate", "test")


def load_trips(layout: DataLayout, all_ids: pd.Index) -> pd.DataFrame:
    """Trips with station IDs as categoricals over the full station list (saves memory)."""
    columns = ["rent_hour", "origin_id", "dest_id", "split", "day_type", "period"]
    id_type = pd.CategoricalDtype(all_ids)
    frames = []
    for path in sorted(layout.trips.glob("month=*/*.parquet")):
        frame = pq.read_table(path, columns=columns).to_pandas()
        for c in ("origin_id", "dest_id"):
            before = int(frame[c].notna().sum())
            frame[c] = frame[c].astype(id_type)
            if int(frame[c].notna().sum()) != before:
                raise ValueError(f"{path} has station IDs that are not in stations.parquet")
        for c, values in FIXED_LEVELS.items():
            frame[c] = frame[c].astype(str).astype(pd.CategoricalDtype(values))
            if frame[c].isna().any():
                raise ValueError(f"{path} has an unexpected {c} value")
        frames.append(frame)
    return pd.concat(frames, ignore_index=True)


def load_inputs(layout: DataLayout) -> dict:
    stations = pd.read_parquet(layout.stations, columns=["station_id", "city", "tag_mrt"])
    stations["station_id"] = stations["station_id"].astype(str)
    taipei = stations[stations["city"] == "Taipei City"].set_index("station_id")

    labels = read_landuse_labels(layout.landuse_labels)
    if set(labels.index) != set(taipei.index):
        raise ValueError("label file and Taipei City station list differ")
    labels = labels.loc[taipei.index]

    trips = load_trips(layout, pd.Index(stations["station_id"]))
    hours = pd.read_parquet(layout.hours, columns=["date", "day_type", "split"])
    return {"taipei": taipei, "labels": labels, "trips": trips, "hours": hours}


def learn_volumes(trips: pd.DataFrame, ids: pd.Index) -> pd.DataFrame:
    """Learn-split trip ends, departures and arrivals per Taipei station.

    All hours and day types count.
    """
    learn = trips[trips["split"] == "learn"]
    dep = learn["origin_id"].astype(str).value_counts().reindex(ids, fill_value=0)
    arr = learn["dest_id"].astype(str).value_counts().reindex(ids, fill_value=0)
    out = pd.DataFrame({"departures": dep, "arrivals": arr})
    out["trip_ends"] = out["departures"] + out["arrivals"]
    with np.errstate(invalid="ignore", divide="ignore"):
        out["departure_share"] = out["departures"] / out["trip_ends"]
    return out


class SplitData:
    """Per-station and per-day AM/PM destination counts for one split."""

    def __init__(
        self,
        trips: pd.DataFrame,
        hours: pd.DataFrame,
        split: str,
        taipei_ids: pd.Index,
        drop_dest: set[str],
    ):
        in_split = trips[trips["split"] == split]
        ends = pd.concat(
            [in_split["origin_id"].dropna().astype(str), in_split["dest_id"].dropna().astype(str)]
        )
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
        self.n_trips = {
            "am": int((m["period"] == "am_peak").sum()),
            "pm": int((m["period"] == "pm_peak").sum()),
        }

        workdays = (
            hours[(hours["split"] == split) & (hours["day_type"] == "workday")]["date"]
            .drop_duplicates()
            .sort_values()
        )
        self.days = pd.DatetimeIndex(workdays)
        self.stations = self.population  # every measured destination has a trip end in the split
        missing = set(m["dest_id"]) - set(self.stations)
        if missing:
            raise ValueError(f"STOP: {len(missing)} destinations outside the population")

        def matrix(period: str) -> np.ndarray:
            part = m[m["period"] == period]
            table = pd.crosstab(part["date"], part["dest_id"]).reindex(
                index=self.days, columns=self.stations, fill_value=0
            )
            return table.to_numpy(dtype=np.int64)

        self.am_day = matrix("am_peak")  # days x stations
        self.pm_day = matrix("pm_peak")
        extra_days = set(m["date"]) - set(self.days)
        if extra_days:
            raise ValueError(
                f"STOP: trips on {len(extra_days)} dates that are not workdays of the split"
            )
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


def strata(
    population: pd.Index, volumes: pd.DataFrame, taipei: pd.DataFrame, with_mrt: bool
) -> np.ndarray:
    """Decile of learn trip ends (random tie order, seed 42).

    With ``with_mrt``, crossed with tag_mrt and the learn departure-share tercile (S1).
    """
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
    share_for_sort = np.where(
        np.isnan(share), -1.0, share
    )  # stations with no learn trips sort first
    order2 = tie2[np.argsort(share_for_sort[tie2], kind="stable")]
    tercile = np.empty(len(population), dtype=int)
    for k, chunk in enumerate(np.array_split(order2, 3)):
        tercile[chunk] = k
    return decile * 100 + mrt * 10 + tercile


def volume_null(
    data: SplitData, members: np.ndarray, stratum: np.ndarray, measure: str
) -> np.ndarray:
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
        out_w[b], out_r[b] = data.deltas(
            (perm == "work_school").astype(float), (perm == "residential").astype(float)
        )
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


def evaluate(
    data: SplitData,
    labels: pd.Series,
    volumes: pd.DataFrame,
    taipei: pd.DataFrame,
    with_mrt: bool = False,
) -> dict:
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
            "volume_null": {
                "p_one_sided": p[k],
                "p_holm": p_holm[k],
                "mean": float(vol[k].mean()),
                "pct_2_5": float(np.percentile(vol[k], 2.5)),
                "pct_97_5": float(np.percentile(vol[k], 97.5)),
            },
            "shuffled_null": {"mean": float(shuf[k].mean()), "pct_95": p95},
            "bootstrap_ci_95": ci,
            "conditions": conditions,
            "passes": all(conditions.values()),
            "contradicted": obs[k] < float(np.percentile(vol[k], 2.5)) and ci[1] < 0,
        }
    return {
        "population_stations": len(data.stations),
        "strata": len(np.unique(stratum)),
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
        "note": (
            "Point estimate and bootstrap interval only. No null: both nulls draw or shuffle "
            "station labels and are not defined for continuous shares (D4)."
        ),
        "population_stations": len(data.stations),
        "measures": {
            "work_school": {"delta": d_w, "bootstrap_ci_95": boot["work_school"]},
            "residential": {"delta": d_r, "bootstrap_ci_95": boot["residential"]},
        },
    }


def verdict(measures: dict) -> dict:
    names = {
        "work_school": "the work/school half (delta_W)",
        "residential": "the residential half (delta_R)",
    }
    contradicted = [k for k, v in measures.items() if v["contradicted"]]
    passed = [k for k, v in measures.items() if v["passes"]]
    if contradicted:
        return {"row": 1, "text": "H2 contradicted", "halves": [names[k] for k in contradicted]}
    if len(passed) == 2:
        return {
            "row": 2,
            "text": "H2 supported (an association, at zoning level)",
            "halves": [names[k] for k in passed],
        }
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
    (
        "without_industrial",
        "Without industrial land (NOT PRE-SPECIFIED)",
        "label_without_industrial",
        False,
    ),
]


def run_split(split: str, inputs: dict, volumes: pd.DataFrame) -> dict:
    taipei, labels, trips, hours = (
        inputs["taipei"],
        inputs["labels"],
        inputs["trips"],
        inputs["hours"],
    )
    ids = taipei.index
    base = SplitData(trips, hours, split, ids, set())
    logger.info(
        "H2 %s: population %d, AM trips %d, PM trips %d",
        split,
        len(base.stations),
        base.n_trips["am"],
        base.n_trips["pm"],
    )
    result = {"primary": evaluate(base, labels["label"], volumes, taipei)}
    logger.info("H2 %s: %s", split, result["primary"]["verdict"]["text"])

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
        logger.debug("H2 %s: %s done", split, key)
    result["sensitivities"] = sens
    return result


def compute_h2(config: Config) -> dict:
    """Run validate, then test, with every sensitivity analysis. Returns the result tree."""
    layout = DataLayout(config.paths)
    inputs = load_inputs(layout)
    volumes = learn_volumes(inputs["trips"], inputs["taipei"].index)
    splits = {split: run_split(split, inputs, volumes) for split in EVALUATED_SPLITS}
    label_sha = hashlib.sha256(layout.landuse_labels.read_bytes()).hexdigest()
    return {"splits": splits, "label_file_sha256": label_sha}


def run_landuse(config: Config) -> dict:
    layout = DataLayout(config.paths)
    result = compute_h2(config)
    test = result["splits"]["test"]["primary"]
    supported = test["verdict"]["row"] == 2
    metrics = {
        "hypothesis": "H2: Morning riders head to offices and campuses; evening riders to homes.",
        "version": "v2, pre-registered, zoning labels",
        "preregistration": {
            "document": "research/h2_landuse/preregistration_v2_DRAFT.md",
            "commit": PREREG_COMMIT,
            "label_file": "research/h2_landuse/station_landuse_labels.csv",
            "label_file_sha256": result["label_file_sha256"],
        },
        "definition": {
            "trips": "workday trips, both ends matched, Taipei City destination",
            "am_pm": "rent hours 07-09 (AM) and 17-19 (PM)",
            "nulls": f"volume-matched ({VOLUME_DRAWS} draws) and shuffled-label ({SHUFFLES})",
            "bootstrap": f"{RESAMPLES} resamples of whole workdays",
            "seed": SEED,
            "min_effect_points": 100 * MIN_EFFECT,
        },
        "splits": result["splits"],
        "verdict_text": test["verdict"]["text"],
        "verdict": "supported" if supported else "not supported",
    }
    write_json(metrics, layout.metrics("h2_landuse_v2"))
    logger.info("H2 v2 on test: %s", metrics["verdict_text"])
    return metrics
