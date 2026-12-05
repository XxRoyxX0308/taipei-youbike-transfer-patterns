"""H1 - Stations form a few stable usage types.

Method
------
1. For every station and split, build a *usage profile*: average trips per day by
   hour of day (service hours only), separately for departures and arrivals and for
   workdays and days off. The profile is normalised to sum to one, so it describes
   *when* and *how* a station is used, not how busy it is.
2. Square-root (Hellinger) transform the profiles, so Euclidean k-means compares
   distributions sensibly.
3. Fit k-means on the learn split for each candidate k. Choose k on the validate
   split by stability: the learned types are applied to validate profiles and
   compared (adjusted Rand index) with an independent k-means fit on validate.
4. Evaluate once on the test split: H1 holds if both the ARI and the share of
   stations that keep their learn-split type reach the pre-registered thresholds.

Types are named from their centroid shape (see :func:`label_types`) and checked
against name-based tags (campus, MRT, park...) that the clustering never sees.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.metrics import adjusted_rand_score, silhouette_score

from youbike_patterns.config import Config
from youbike_patterns.io import read_parquet, write_csv, write_json, write_parquet
from youbike_patterns.layout import DataLayout

logger = logging.getLogger(__name__)

DAY_TYPES = ("workday", "day_off")
ROLES = ("departures", "arrivals")

ROLE_GROUP_WORK = "work_or_study"
ROLE_GROUP_HOME = "home"
ROLE_GROUP_OTHER = "other"
UNCLASSIFIED = "unclassified"

# Naming rules for :func:`label_types` (shares are of a type's mean profile).
TRANSIT_HUB_DEPARTURE_SHARE = 0.65  # departures dominate: rentals right after MRT/bus
TWO_WAY_DEPARTURE_SHARE = 0.25  # a destination type that also sends many trips
LEISURE_DAY_OFF_RATIO = 1.3  # day-off share relative to the station-weighted mean
PEAK_DOMINANCE_RATIO = 1.25  # AM vs PM arrival share needed to call a peak dominant
CAMPUS_TAG_LIFT = 2.0  # over-representation of school-named stations


@dataclass(frozen=True)
class Profiles:
    """Normalised usage profiles: one row per station, one column per feature."""

    shares: pd.DataFrame  # rows sum to 1
    volume: pd.Series  # trip ends per station in the split

    @property
    def features(self) -> np.ndarray:
        return np.sqrt(self.shares.to_numpy())


def feature_columns(hours: range) -> pd.MultiIndex:
    return pd.MultiIndex.from_product(
        [DAY_TYPES, ROLES, list(hours)], names=["day_type", "role", "hour"]
    )


def profile_mass(
    shares: pd.DataFrame,
    day_type: str | None = None,
    role: str | None = None,
    hours: range | list[int] | None = None,
) -> pd.Series:
    """Sum of profile shares over the selected day type, role and hours (per row)."""
    columns = shares.columns
    mask = np.ones(len(columns), dtype=bool)
    if day_type is not None:
        mask &= columns.get_level_values("day_type") == day_type
    if role is not None:
        mask &= columns.get_level_values("role") == role
    if hours is not None:
        mask &= np.isin(columns.get_level_values("hour"), list(hours))
    return shares.loc[:, mask].sum(axis=1)


def build_profiles(
    station_hour: pd.DataFrame,
    hours: pd.DataFrame,
    split: str,
    service_hours: tuple[int, int],
    min_trip_ends: int,
) -> Profiles:
    """Per-station hourly usage profiles for one split.

    Args:
        station_hour: ``station_id``, ``hour_start``, ``departures``, ``arrivals``.
        hours: The hour dimension (``hour_start``, ``split``, ``day_type``, ...).
        split: Which split to build profiles for.
        service_hours: ``[start, end)`` hours of day to keep.
        min_trip_ends: Stations with fewer trip ends in the split are excluded.
    """
    in_split = hours.loc[hours["split"] == split, ["hour_start", "day_type", "hour_of_day", "date"]]
    days = in_split.groupby("day_type")["date"].nunique()
    merged = station_hour.merge(in_split, on="hour_start", how="inner")
    merged = merged[merged["hour_of_day"].between(service_hours[0], service_hours[1] - 1)]
    merged = merged.assign(hour_of_day=merged["hour_of_day"].astype(int))

    long = merged.melt(
        id_vars=["station_id", "day_type", "hour_of_day"],
        value_vars=list(ROLES),
        var_name="role",
        value_name="trips",
    )
    totals = long.groupby(["station_id", "day_type", "role", "hour_of_day"], observed=True)[
        "trips"
    ].sum()
    # Convert to trips per day so the workday/day-off mix of a split does not matter.
    per_day = totals / totals.index.get_level_values("day_type").map(days).to_numpy()
    wide = per_day.unstack(["day_type", "role", "hour_of_day"], fill_value=0.0)
    wide.columns = wide.columns.set_names(["day_type", "role", "hour"])
    wide = wide.reindex(columns=feature_columns(range(*service_hours)), fill_value=0.0)

    volume = merged.groupby("station_id")[list(ROLES)].sum().sum(axis=1).reindex(wide.index)
    eligible = volume[volume >= min_trip_ends].index
    wide = wide.loc[eligible]
    shares = wide.div(wide.sum(axis=1), axis=0)
    return Profiles(shares=shares, volume=volume.loc[eligible])


def fit_kmeans(features: np.ndarray, k: int, n_init: int, seed: int) -> KMeans:
    return KMeans(n_clusters=k, n_init=n_init, random_state=seed).fit(features)


def canonical_order(
    model: KMeans, shares_columns: pd.MultiIndex, am_peak: tuple[int, int]
) -> np.ndarray:
    """Map raw k-means labels to IDs ordered by workday AM-peak arrival share (desc).

    k-means label numbers are arbitrary; ordering by an interpretable quantity keeps
    type IDs stable across reruns and between the code and the reports.
    """
    centroids = pd.DataFrame(model.cluster_centers_**2, columns=shares_columns)
    am_arrivals = profile_mass(centroids, "workday", "arrivals", range(*am_peak))
    order = np.argsort(-am_arrivals.to_numpy())
    mapping = np.empty_like(order)
    mapping[order] = np.arange(len(order))
    return mapping


def stability(
    learned: KMeans,
    profiles_other: Profiles,
    profiles_learn: Profiles,
    k: int,
    n_init: int,
    seed: int,
) -> dict[str, float]:
    """Compare the learned partition with an independent fit on another split."""
    independent = fit_kmeans(profiles_other.features, k, n_init, seed)
    applied = learned.predict(profiles_other.features)
    ari = adjusted_rand_score(applied, independent.labels_)

    common = profiles_other.shares.index.intersection(profiles_learn.shares.index)
    learn_labels = pd.Series(learned.labels_, index=profiles_learn.shares.index)
    other_labels = pd.Series(applied, index=profiles_other.shares.index)
    persistence = float((learn_labels[common] == other_labels[common]).mean())
    return {"ari": float(ari), "persistence": persistence, "stations_compared": len(common)}


def select_k(table: pd.DataFrame, tolerance: float) -> int:
    """Highest validate ARI; near-ties (within ``tolerance``) go to higher silhouette."""
    best = table["validate_ari"].max()
    contenders = table[table["validate_ari"] >= best - tolerance]
    return int(contenders.sort_values("learn_silhouette", ascending=False).iloc[0]["k"])


def summarise_types(
    shares: pd.DataFrame, type_ids: pd.Series, stations: pd.DataFrame, config: Config
) -> pd.DataFrame:
    """Interpretable statistics per type, used for naming and for the report."""
    am, pm = range(*config.periods.am_peak), range(*config.periods.pm_peak)
    frame = pd.DataFrame(index=shares.index)
    frame["type_id"] = type_ids
    frame["departure_share"] = profile_mass(shares, role="departures")
    frame["day_off_share"] = profile_mass(shares, day_type="day_off")
    frame["am_arrival_share"] = profile_mass(shares, "workday", "arrivals", am)
    frame["pm_arrival_share"] = profile_mass(shares, "workday", "arrivals", pm)
    frame["am_departure_share"] = profile_mass(shares, "workday", "departures", am)
    frame["pm_departure_share"] = profile_mass(shares, "workday", "departures", pm)

    tags = stations.set_index("station_id").filter(like="tag_").reindex(frame.index).fillna(False)
    frame = frame.join(tags.astype(float))
    summary = frame.groupby("type_id").mean()
    summary.insert(0, "stations", frame.groupby("type_id").size())
    overall = tags.astype(float).mean()
    for tag in tags.columns:
        summary[f"{tag}_lift"] = summary[tag] / overall[tag] if overall[tag] > 0 else np.nan
    return summary.reset_index()


def label_types(summary: pd.DataFrame) -> pd.DataFrame:
    """Name each type from its centroid shape and name-tag enrichment.

    Rules (applied in order):

    * ``transit hub``  - departures dominate (rentals right after MRT/bus exits);
    * ``leisure``      - day-off activity well above the station-weighted average;
    * ``campus``       - AM arrivals dominate PM arrivals and campus names are enriched;
    * ``office``       - AM arrivals dominate PM arrivals;
    * ``residential``  - PM arrivals dominate AM arrivals;
    * ``mixed``        - none of the above.

    Types other than transit hubs that also send many trips get a ``(two-way)``
    qualifier, e.g. residential areas next to an MRT exit. Names that are still
    duplicated get a numeric suffix so every type keeps a unique label.
    """
    weights = summary["stations"] / summary["stations"].sum()
    mean_day_off = float((summary["day_off_share"] * weights).sum())
    labels = []
    for row in summary.itertuples(index=False):
        if row.departure_share >= TRANSIT_HUB_DEPARTURE_SHARE:
            labels.append("transit hub")
            continue
        if row.day_off_share >= mean_day_off * LEISURE_DAY_OFF_RATIO:
            label = "leisure"
        elif row.am_arrival_share >= PEAK_DOMINANCE_RATIO * row.pm_arrival_share:
            is_campus = getattr(row, "tag_campus_lift", 0) >= CAMPUS_TAG_LIFT
            label = "campus" if is_campus else "office"
        elif row.pm_arrival_share >= PEAK_DOMINANCE_RATIO * row.am_arrival_share:
            label = "residential"
        else:
            label = "mixed"
        if row.departure_share >= TWO_WAY_DEPARTURE_SHARE:
            label = f"{label} (two-way)"
        labels.append(label)
    counts: dict[str, int] = {}
    unique = []
    for label in labels:
        counts[label] = counts.get(label, 0) + 1
        unique.append(label if labels.count(label) == 1 else f"{label} {counts[label]}")
    labelled = summary.copy()
    labelled.insert(1, "type_label", unique)
    labelled.insert(2, "role_group", [role_group(label) for label in labels])
    return labelled


def role_group(label: str) -> str:
    base = label.split(" ")[0] if not label.startswith("transit") else label
    if base in {"office", "campus"}:
        return ROLE_GROUP_WORK
    if base == "residential":
        return ROLE_GROUP_HOME
    return ROLE_GROUP_OTHER


def type_profiles_long(shares: pd.DataFrame, type_ids: pd.Series) -> pd.DataFrame:
    """Mean profile per type in long form, for plotting."""
    means = shares.groupby(type_ids.rename("type_id")).mean()
    long = means.stack(["day_type", "role", "hour"], future_stack=True).rename("share")
    return long.reset_index()


def run_station_types(config: Config) -> dict:
    layout = DataLayout(config.paths)
    settings = config.station_types
    station_hour = read_parquet(layout.counts("station_hour"))
    hours = read_parquet(layout.hours)
    stations = read_parquet(layout.stations)

    profiles: dict[str, Profiles] = {}
    for split in config.splits:
        months = len(pd.period_range(split.start, split.end, freq="M"))
        profiles[split.name] = build_profiles(
            station_hour,
            hours,
            split.name,
            config.periods.service_hours,
            settings.min_trip_ends_per_month * months,
        )
        logger.info(
            "%s: %d stations with a stable profile", split.name, len(profiles[split.name].shares)
        )

    learn, validate, test = profiles["learn"], profiles["validate"], profiles["test"]
    rows = []
    models: dict[int, KMeans] = {}
    for k in settings.k_candidates:
        model = fit_kmeans(learn.features, k, settings.n_init, config.random_seed)
        models[k] = model
        stab = stability(model, validate, learn, k, settings.n_init, config.random_seed)
        rows.append(
            {
                "k": k,
                "learn_inertia": float(model.inertia_),
                "learn_silhouette": float(silhouette_score(learn.features, model.labels_)),
                "validate_ari": stab["ari"],
                "validate_persistence": stab["persistence"],
                "stations_compared": stab["stations_compared"],
            }
        )
        logger.info(
            "k=%d: silhouette %.3f, validate ARI %.3f, persistence %.3f",
            k,
            rows[-1]["learn_silhouette"],
            stab["ari"],
            stab["persistence"],
        )
    selection = pd.DataFrame(rows)
    k = select_k(selection, settings.stability_tolerance)
    model = models[k]
    mapping = canonical_order(model, learn.shares.columns, config.periods.am_peak)
    learn_types = pd.Series(mapping[model.labels_], index=learn.shares.index, name="type_id")

    test_stab = stability(model, test, learn, k, settings.n_init, config.random_seed)
    test_types = pd.Series(mapping[model.predict(test.features)], index=test.shares.index)

    summary = label_types(summarise_types(learn.shares, learn_types, stations, config))
    names = summary.set_index("type_id")[["type_label", "role_group"]]

    assignment = stations[
        ["station_id", "name", "name_en", "district", "latitude", "longitude"]
    ].merge(learn_types.rename_axis("station_id").reset_index(), on="station_id", how="inner")
    assignment = assignment.join(names, on="type_id")
    assignment["learn_trip_ends"] = assignment["station_id"].map(learn.volume).astype("int64")
    assignment["test_type_id"] = assignment["station_id"].map(test_types).astype("Int64")
    # <NA> where the station has too few test-split trips for a profile.
    assignment["keeps_type_in_test"] = (assignment["test_type_id"] == assignment["type_id"]).astype(
        "boolean"
    )
    write_parquet(assignment, layout.station_types)

    layout.paths.tables.mkdir(parents=True, exist_ok=True)
    write_csv(selection, layout.table("h1_model_selection"))
    write_csv(summary, layout.table("h1_type_summary"))
    profile_table = type_profiles_long(learn.shares, learn_types).join(names, on="type_id")
    write_csv(profile_table, layout.table("h1_type_profiles"))

    supported = (
        test_stab["ari"] >= settings.min_test_ari
        and test_stab["persistence"] >= settings.min_test_persistence
    )
    metrics = {
        "hypothesis": "H1: Stations form a few stable usage types.",
        "chosen_k": k,
        "selection_rule": "max validate ARI; ties within tolerance -> max learn silhouette",
        "stations_typed": len(assignment),
        "types": summary[["type_id", "type_label", "role_group", "stations"]].to_dict("records"),
        "validate": {
            "ari": float(selection.loc[selection["k"] == k, "validate_ari"].iloc[0]),
            "persistence": float(
                selection.loc[selection["k"] == k, "validate_persistence"].iloc[0]
            ),
        },
        "test": test_stab,
        "criteria": {
            "min_test_ari": settings.min_test_ari,
            "min_test_persistence": settings.min_test_persistence,
        },
        "verdict": "supported" if supported else "not supported",
    }
    write_json(metrics, layout.metrics("h1_station_types"))
    logger.info(
        "H1 %s: k=%d, test ARI %.3f, persistence %.3f",
        metrics["verdict"],
        k,
        test_stab["ari"],
        test_stab["persistence"],
    )
    return metrics
