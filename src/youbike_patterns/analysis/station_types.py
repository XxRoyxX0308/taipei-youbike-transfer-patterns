"""H1 - Stations form a few stable usage types.

Method
------
1. For every station and split, build a *usage profile*: average trips per day by
   hour of day (service hours only), separately for departures and arrivals and for
   workdays and days off. The profile is normalised to sum to one, so it describes
   *when* and *how* a station is used, not how busy it is.
2. Square-root (Hellinger) transform the profiles, so Euclidean k-means compares
   distributions sensibly.
3. Fit k-means on the learn split for each candidate k and report its stability:
   the learned types are applied to validate profiles and compared (adjusted Rand
   index, NMI) with an independent k-means fit on validate. The main k is a modelling
   choice fixed in the config, not picked by a score; ``alternative_k`` (k = 2, which
   silhouette prefers) is reported next to it.
4. Evaluate once on the test split: H1 holds if both the ARI and the share of
   stations that keep their learn-split type reach the pre-registered thresholds.
5. Report, without changing the verdict: the main k at other minimum-activity
   thresholds (``min_trip_ends_sweep``), and the same comparison on a whole-day
   8/1/1 split, which separates "other days" from "other season".

Types are named from their centroid shape (see :func:`label_types`) and checked
against a name-based campus tag that the clustering never sees.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.metrics import adjusted_rand_score, normalized_mutual_info_score, silhouette_score

from youbike_patterns.config import SPLIT_NAMES, Config
from youbike_patterns.io import read_parquet, write_csv, write_json, write_parquet
from youbike_patterns.layout import DataLayout
from youbike_patterns.organize.hours import assign_day_split

logger = logging.getLogger(__name__)

DAY_TYPES = ("workday", "day_off")
ROLES = ("departures", "arrivals")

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
    counts: pd.DataFrame  # raw trip counts per feature, before the per-day division
    days: pd.Series  # number of dates per day type in the split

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
    min_trip_ends: float,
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
    counts = totals.unstack(["day_type", "role", "hour_of_day"], fill_value=0)
    counts.columns = counts.columns.set_names(["day_type", "role", "hour"])
    counts = counts.reindex(columns=feature_columns(range(*service_hours)), fill_value=0)

    volume = merged.groupby("station_id")[list(ROLES)].sum().sum(axis=1).reindex(counts.index)
    eligible = volume[volume >= min_trip_ends].index
    return profiles_from_counts(counts.loc[eligible], days, volume.loc[eligible])


def profiles_from_counts(
    counts: pd.DataFrame, days: pd.Series, volume: pd.Series | None = None
) -> Profiles:
    """Turn raw counts per feature into normalised profiles.

    Counts are divided by the number of days of their day type, so the workday/day-off
    mix of a split does not matter, and each row is then normalised to sum to one.
    ``build_profiles`` and the multinomial null both use this, so real and null data
    go through exactly the same transform.
    """
    divisor = days.reindex(counts.columns.get_level_values("day_type")).to_numpy(dtype=float)
    # A day type with no dates in the split has no trips either: its columns stay 0.
    per_day = np.nan_to_num(counts.to_numpy(dtype=float) / divisor, nan=0.0)
    # Row-major array so each row is summed in feature order (pandas may sum a
    # column-major block in another order and change the last bit of the shares).
    per_day = np.ascontiguousarray(per_day)
    shares = pd.DataFrame(
        per_day / per_day.sum(axis=1, keepdims=True), index=counts.index, columns=counts.columns
    )
    if volume is None:
        volume = counts.sum(axis=1)
    return Profiles(shares=shares, volume=volume, counts=counts, days=days)


def fit_kmeans(features: np.ndarray, k: int, n_init: int, seed: int) -> KMeans:
    return KMeans(n_clusters=k, n_init=n_init, random_state=seed).fit(features)


def gap_statistic(
    features: np.ndarray,
    ks: tuple[int, ...],
    n_refs: int,
    n_init: int,
    seed: int,
    rng: np.random.Generator,
) -> pd.DataFrame:
    """Gap statistic (Tibshirani et al. 2001) with a column-permutation reference.

    Each reference data set permutes every feature column independently, which keeps each
    feature's distribution and removes any joint structure between features. The same
    references are used for every k. Gap(k) = mean log W_ref(k) - log W(k), and
    ``gap_s`` = sd(log W_ref(k)) * sqrt(1 + 1/B).
    """
    references = [
        np.column_stack([rng.permutation(features[:, j]) for j in range(features.shape[1])])
        for _ in range(n_refs)
    ]
    rows = []
    for k in ks:
        log_w = np.log(fit_kmeans(features, k, n_init, seed).inertia_)
        log_ref = np.array([np.log(fit_kmeans(r, k, n_init, seed).inertia_) for r in references])
        rows.append(
            {
                "k": k,
                "gap": float(log_ref.mean() - log_w),
                "gap_s": float(log_ref.std(ddof=0) * np.sqrt(1 + 1 / n_refs)),
            }
        )
    return pd.DataFrame(rows)


def tibshirani_k(table: pd.DataFrame) -> int | None:
    """Smallest k with Gap(k) >= Gap(k+1) - s(k+1); None when no k in the table qualifies."""
    ordered = table.sort_values("k").reset_index(drop=True)
    for i in range(len(ordered) - 1):
        if ordered.loc[i, "gap"] >= ordered.loc[i + 1, "gap"] - ordered.loc[i + 1, "gap_s"]:
            return int(ordered.loc[i, "k"])
    return None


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
    nmi = normalized_mutual_info_score(applied, independent.labels_)

    common = profiles_other.shares.index.intersection(profiles_learn.shares.index)
    learn_labels = pd.Series(learned.labels_, index=profiles_learn.shares.index)
    other_labels = pd.Series(applied, index=profiles_other.shares.index)
    persistence = float((learn_labels[common] == other_labels[common]).mean())
    return {
        "ari": float(ari),
        "nmi": float(nmi),
        "persistence": persistence,
        "stations_compared": len(common),
    }


NULL_MODELS = ("hour_shuffle", "multinomial")
NULL_STATS = ("ari", "nmi", "persistence", "learn_silhouette")


def hour_shuffle_null(
    learn: Profiles, other: Profiles, rng: np.random.Generator
) -> tuple[Profiles, Profiles]:
    """Shuffle each station's features, with the same permutation in both splits.

    Each station gets its own random permutation of its 72 values. A station seen in
    both splits gets the same permutation in each. The null keeps every station's own
    values and its identity across splits, and removes the timing pattern stations share.
    """
    stations = learn.shares.index.union(other.shares.index)
    n_features = learn.shares.shape[1]
    perms = pd.DataFrame(
        np.argsort(rng.random((len(stations), n_features)), axis=1), index=stations
    )

    def apply(profiles: Profiles) -> Profiles:
        order = perms.loc[profiles.shares.index].to_numpy()
        shares = np.take_along_axis(profiles.shares.to_numpy(), order, axis=1)
        counts = np.take_along_axis(profiles.counts.to_numpy(), order, axis=1)
        return Profiles(
            shares=pd.DataFrame(
                shares, index=profiles.shares.index, columns=profiles.shares.columns
            ),
            volume=profiles.volume,
            counts=pd.DataFrame(
                counts, index=profiles.counts.index, columns=profiles.counts.columns
            ),
            days=profiles.days,
        )

    return apply(learn), apply(other)


def multinomial_null(profiles: Profiles, rng: np.random.Generator) -> Profiles:
    """Every station draws its trips from the citywide pooled counts, keeping its volume.

    The draw goes through the same per-day and normalisation step as real data
    (:func:`profiles_from_counts`). The null keeps station volume and the citywide average
    profile, and removes every difference between stations.
    """
    counts = profiles.counts
    pooled = counts.sum(axis=0).to_numpy(dtype=float)
    volume = counts.sum(axis=1).to_numpy(dtype=np.int64)
    draws = rng.multinomial(volume, pooled / pooled.sum())
    simulated = pd.DataFrame(draws, index=counts.index, columns=counts.columns)
    return profiles_from_counts(simulated, profiles.days, profiles.volume)


def _summary(values: list[float]) -> dict[str, float]:
    a = np.asarray(values, dtype=float)
    return {
        "mean": float(a.mean()),
        "p95": float(np.percentile(a, 95)),
        "max": float(a.max()),
        "n": len(a),
    }


def null_reference(
    learn: Profiles,
    other: Profiles,
    k: int,
    config: Config,
    rng: np.random.Generator,
    models: tuple[str, ...] = NULL_MODELS,
) -> dict[str, dict[str, dict[str, float]]]:
    """The learn -> other stability protocol on null data, ``null_replicates`` times.

    For each replicate, k-means is fitted on the null learn profiles and compared with an
    independent fit on the null other-split profiles (:func:`stability`). Returns mean,
    95th percentile and max of ARI, NMI, persistence and learn silhouette per null.
    """
    settings = config.station_types
    out = {}
    for name in models:
        values: dict[str, list[float]] = {stat: [] for stat in NULL_STATS}
        for _ in range(settings.null_replicates):
            if name == "hour_shuffle":
                null_learn, null_other = hour_shuffle_null(learn, other, rng)
            elif name == "multinomial":
                null_learn, null_other = multinomial_null(learn, rng), multinomial_null(other, rng)
            else:
                raise ValueError(f"unknown null model {name!r}")
            model = fit_kmeans(null_learn.features, k, settings.null_n_init, config.random_seed)
            result = stability(
                model, null_other, null_learn, k, settings.null_n_init, config.random_seed
            )
            result["learn_silhouette"] = float(silhouette_score(null_learn.features, model.labels_))
            for stat in NULL_STATS:
                values[stat].append(result[stat])
        out[name] = {stat: _summary(v) for stat, v in values.items()}
    return out


def split_months(hours: pd.DataFrame, config: Config, by_day: bool) -> dict[str, float]:
    """Length of each split in months, used to scale the minimum activity per station.

    Month blocks count calendar months (6 / 3 / 3). In the day split a part is a set of
    days spread over the year, so its length is its days over the mean days per month.
    """
    if not by_day:
        return {
            split.name: float(len(pd.period_range(split.start, split.end, freq="M")))
            for split in config.splits
        }
    days = hours.drop_duplicates("date")
    per_month = days["date"].nunique() / 12
    counts = days["split"].value_counts()
    return {name: float(counts.get(name, 0)) / per_month for name in SPLIT_NAMES}


def split_profiles(
    station_hour: pd.DataFrame,
    hours: pd.DataFrame,
    months: dict[str, float],
    service_hours: tuple[int, int],
    min_trip_ends_per_month: float,
) -> dict[str, Profiles]:
    """Profiles for every split; a station needs at least one trip end in any case."""
    return {
        name: build_profiles(
            station_hour,
            hours,
            name,
            service_hours,
            max(1.0, min_trip_ends_per_month * length),
        )
        for name, length in months.items()
    }


@dataclass(frozen=True)
class KResult:
    """One k fitted on learn and compared with validate and test."""

    k: int
    model: KMeans
    learn_types: pd.Series  # canonical type IDs of the learn stations
    mapping: np.ndarray  # raw k-means label -> canonical type ID
    learn_silhouette: float
    validate: dict[str, float]
    test: dict[str, float]


def evaluate_k(profiles: dict[str, Profiles], k: int, config: Config) -> KResult:
    settings = config.station_types
    learn = profiles["learn"]
    model = fit_kmeans(learn.features, k, settings.n_init, config.random_seed)
    mapping = canonical_order(model, learn.shares.columns, config.periods.am_peak)
    learn_types = pd.Series(mapping[model.labels_], index=learn.shares.index, name="type_id")
    other = {
        name: stability(model, profiles[name], learn, k, settings.n_init, config.random_seed)
        for name in ("validate", "test")
    }
    return KResult(
        k=k,
        model=model,
        learn_types=learn_types,
        mapping=mapping,
        learn_silhouette=float(silhouette_score(learn.features, model.labels_)),
        validate=other["validate"],
        test=other["test"],
    )


def is_supported(result: KResult, config: Config) -> bool:
    settings = config.station_types
    return (
        result.test["ari"] >= settings.min_test_ari
        and result.test["persistence"] >= settings.min_test_persistence
    )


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
    return labelled


def describe_types(summary: pd.DataFrame) -> pd.Series:
    """Descriptive names for reports, from the centroid shares only (applied in order).

    * ``rental-heavy`` - departures are at least 65% of trip ends;
    * ``balanced``     - departures are at least 25% of trip ends;
    * ``AM-arrival``   - workday AM-peak arrivals >= 1.25 x PM-peak arrivals;
    * ``PM-arrival``   - workday PM-peak arrivals >= 1.25 x AM-peak arrivals;
    * ``mixed``        - none of the above.

    The names say when a station is used, not what is there: unlike :func:`label_types`
    they make no claim about offices, homes or campuses. ``type_label`` stays for the
    code that reads it (FP-growth rules). Duplicates get a numeric suffix.
    """
    names = []
    for row in summary.itertuples(index=False):
        if row.departure_share >= TRANSIT_HUB_DEPARTURE_SHARE:
            names.append("rental-heavy")
        elif row.departure_share >= TWO_WAY_DEPARTURE_SHARE:
            names.append("balanced")
        elif row.am_arrival_share >= PEAK_DOMINANCE_RATIO * row.pm_arrival_share:
            names.append("AM-arrival")
        elif row.pm_arrival_share >= PEAK_DOMINANCE_RATIO * row.am_arrival_share:
            names.append("PM-arrival")
        else:
            names.append("mixed")
    counts: dict[str, int] = {}
    unique = []
    for name in names:
        counts[name] = counts.get(name, 0) + 1
        unique.append(name if names.count(name) == 1 else f"{name} {counts[name]}")
    return pd.Series(unique, index=summary.index, name="type_name")


def name_types(summary: pd.DataFrame) -> pd.DataFrame:
    """:func:`label_types` plus the descriptive ``type_name`` used in reports."""
    labelled = label_types(summary)
    labelled.insert(1, "type_name", describe_types(labelled))
    return labelled


def type_profiles_long(shares: pd.DataFrame, type_ids: pd.Series) -> pd.DataFrame:
    """Mean profile per type in long form, for plotting."""
    means = shares.groupby(type_ids.rename("type_id")).mean()
    long = means.stack(["day_type", "role", "hour"], future_stack=True).rename("share")
    return long.reset_index()


K_CHOICE = (
    "modelling choice fixed in the config: the smallest k that separates the AM-arrival "
    "and PM-arrival ends of the low-rental stations; other k are reported next to it"
)


def _alternative_summary(
    result: KResult, learn: Profiles, stations: pd.DataFrame, config: Config
) -> dict:
    """The H1 numbers for a k that is reported next to the main one."""
    summary = name_types(summarise_types(learn.shares, result.learn_types, stations, config))
    return {
        "k": result.k,
        "types": summary[["type_id", "type_name", "type_label", "stations"]].to_dict("records"),
        "learn_silhouette": result.learn_silhouette,
        "validate": result.validate,
        "test": result.test,
        "meets_criteria": is_supported(result, config),
    }


def min_activity_sweep(
    station_hour: pd.DataFrame,
    hours: pd.DataFrame,
    months: dict[str, float],
    config: Config,
    rng: np.random.Generator,
    main_null: dict[str, dict[str, float]],
) -> list[dict]:
    """The main k at every minimum-activity threshold of the sweep (month blocks).

    Each row carries the multinomial-null test ARI at the same threshold. At the main
    threshold ``main_null`` (the multinomial null of :func:`null_reference` for the main
    result) is reused as is, so the report shows one null value per threshold and k; the
    other thresholds get their own null, drawn from ``rng``.
    """
    settings = config.station_types
    rows = []
    for per_month in settings.min_trip_ends_sweep:
        is_main = per_month == settings.min_trip_ends_per_month
        profiles = split_profiles(
            station_hour, hours, months, config.periods.service_hours, per_month
        )
        result = evaluate_k(profiles, settings.k, config)
        if is_main:
            null = main_null
        else:
            null = null_reference(
                profiles["learn"],
                profiles["test"],
                settings.k,
                config,
                rng,
                models=("multinomial",),
            )["multinomial"]
        rows.append(
            {
                "min_trip_ends_per_month": per_month,
                "is_main": is_main,
                **{f"stations_{name}": len(p.shares) for name, p in profiles.items()},
                "learn_silhouette": result.learn_silhouette,
                "validate_ari": result.validate["ari"],
                "test_ari": result.test["ari"],
                "test_nmi": result.test["nmi"],
                "test_persistence": result.test["persistence"],
                "meets_criteria": is_supported(result, config),
                "null_test_ari_p95": null["ari"]["p95"],
                "null_test_ari_max": null["ari"]["max"],
                "test_ari_above_null_max": result.test["ari"] > null["ari"]["max"],
                "null_reused_from_main": is_main,
            }
        )
        logger.info(
            "N=%d: test ARI %.3f, persistence %.3f, multinomial null ARI p95 %.3f max %.3f",
            per_month,
            result.test["ari"],
            result.test["persistence"],
            null["ari"]["p95"],
            null["ari"]["max"],
        )
    return rows


def day_split_check(station_hour: pd.DataFrame, hours: pd.DataFrame, config: Config) -> dict:
    """Repeat the learn -> validate / test comparison on the whole-day split.

    A stability check only: it shows whether the types hold on other days of the
    same seasons, which month blocks cannot separate from seasonal change.
    """
    settings = config.station_types
    days = hours.drop_duplicates("date")[["date", "day_type"]].reset_index(drop=True)
    days["split"] = assign_day_split(days, config.day_split.fractions, config.random_seed)
    day_hours = hours.drop(columns="split").merge(days[["date", "split"]], on="date")
    months = split_months(day_hours, config, by_day=True)
    profiles = split_profiles(
        station_hour,
        day_hours,
        months,
        config.periods.service_hours,
        settings.min_trip_ends_per_month,
    )
    rows = []
    for k in (settings.k, *settings.alternative_k):
        result = evaluate_k(profiles, k, config)
        rows.append(
            {
                "k": k,
                **{f"stations_{name}": len(p.shares) for name, p in profiles.items()},
                **{
                    f"{part}_{stat}": getattr(result, part)[stat]
                    for part in ("validate", "test")
                    for stat in ("ari", "nmi", "persistence")
                },
            }
        )
        logger.info(
            "Day split, k=%d: test ARI %.3f, persistence %.3f",
            k,
            result.test["ari"],
            result.test["persistence"],
        )
    return {
        "note": "stability check only; the verdict uses the month-block split",
        "fractions": list(config.day_split.fractions),
        "days": {name: int((days["split"] == name).sum()) for name in SPLIT_NAMES},
        "rows": rows,
    }


def run_station_types(config: Config) -> dict:
    layout = DataLayout(config.paths)
    settings = config.station_types
    station_hour = read_parquet(layout.counts("station_hour"))
    hours = read_parquet(layout.hours)
    stations = read_parquet(layout.stations)

    service_hours = config.periods.service_hours
    month_blocks = split_months(hours, config, by_day=False)
    profiles = split_profiles(
        station_hour, hours, month_blocks, service_hours, settings.min_trip_ends_per_month
    )
    for name, split_profile in profiles.items():
        logger.info("%s: %d stations with a stable profile", name, len(split_profile.shares))

    learn, test = profiles["learn"], profiles["test"]
    # One generator for every random reference/null draw; k-means seeds stay at random_seed.
    rng = np.random.default_rng(config.random_seed + 1)

    # Every candidate k is reported; k itself is a modelling choice made in the config.
    results: dict[int, KResult] = {}
    rows = []
    for k in sorted({*settings.k_candidates, settings.k, *settings.alternative_k}):
        result = evaluate_k(profiles, k, config)
        results[k] = result
        if k not in settings.k_candidates:
            continue
        rows.append(
            {
                "k": k,
                "learn_inertia": float(result.model.inertia_),
                "learn_silhouette": result.learn_silhouette,
                "validate_ari": result.validate["ari"],
                "validate_nmi": result.validate["nmi"],
                "validate_persistence": result.validate["persistence"],
                "stations_compared": result.validate["stations_compared"],
            }
        )
        logger.info(
            "k=%d: silhouette %.3f, validate ARI %.3f, persistence %.3f",
            k,
            result.learn_silhouette,
            result.validate["ari"],
            result.validate["persistence"],
        )
    gap = gap_statistic(
        learn.features,
        tuple(settings.k_candidates),
        settings.gap_references,
        settings.null_n_init,
        config.random_seed,
        rng,
    )
    selection = pd.DataFrame(rows).merge(gap, on="k", how="left")
    gap_k = tibshirani_k(gap)
    logger.info("Gap statistic: %s; Tibshirani k = %s", gap["gap"].round(3).tolist(), gap_k)

    k = settings.k
    main = results[k]
    model, mapping, learn_types = main.model, main.mapping, main.learn_types
    test_stab = main.test
    test_types = pd.Series(mapping[model.predict(test.features)], index=test.shares.index)

    nulls = null_reference(learn, test, k, config, rng)
    for name, stats in nulls.items():
        logger.info(
            "H1 %s null (k=%d, learn->test): ARI mean %.3f max %.3f, silhouette p95 %.3f",
            name,
            k,
            stats["ari"]["mean"],
            stats["ari"]["max"],
            stats["learn_silhouette"]["p95"],
        )

    summary = name_types(summarise_types(learn.shares, learn_types, stations, config))
    names = summary.set_index("type_id")[["type_name", "type_label"]]

    alternatives = [
        _alternative_summary(results[alt], learn, stations, config)
        for alt in settings.alternative_k
    ]
    sweep = min_activity_sweep(station_hour, hours, month_blocks, config, rng, nulls["multinomial"])
    day_split = day_split_check(station_hour, hours, config)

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
    write_csv(pd.DataFrame(sweep), layout.table("h1_min_activity_sweep"))
    write_csv(pd.DataFrame(day_split["rows"]), layout.table("h1_day_split_check"))

    best_silhouette_k = int(selection.loc[selection["learn_silhouette"].idxmax(), "k"])
    metrics = {
        "hypothesis": "H1: Stations form a few stable usage types.",
        "chosen_k": k,
        "selection_rule": K_CHOICE,
        "best_silhouette_k": best_silhouette_k,
        "best_validate_ari_k": int(selection.loc[selection["validate_ari"].idxmax(), "k"]),
        "gap_tibshirani_k": gap_k,
        "gap_reference": (
            f"{settings.gap_references} column-permutation references of the learn profiles"
        ),
        "model_selection": selection.to_dict("records"),
        "stations_typed": len(assignment),
        "types": summary[["type_id", "type_name", "type_label", "stations"]].to_dict("records"),
        "learn_silhouette": main.learn_silhouette,
        "validate": main.validate,
        "test": test_stab,
        "criteria": {
            "min_test_ari": settings.min_test_ari,
            "min_test_persistence": settings.min_test_persistence,
        },
        "verdict": "supported" if is_supported(main, config) else "not supported",
        "alternatives": alternatives,
        "min_activity_sweep": {
            "note": (
                f"main threshold {settings.min_trip_ends_per_month} trip ends per month, "
                "fixed before the sweep; the other values are shown, none is picked as best"
            ),
            "null": (
                f"multinomial null, {settings.null_replicates} replicates per threshold; at the "
                "main threshold it is the multinomial null of the 'Real vs null' table"
            ),
            "k": k,
            "rows": sweep,
        },
        "day_split_check": day_split,
        "null_reference": {
            "note": (
                "the same learn -> test protocol on data with no shared structure; "
                "reported next to the pre-registered criteria, which it does not change"
            ),
            "k": k,
            "split": "test",
            "replicates": settings.null_replicates,
            "n_init": settings.null_n_init,
            "real": {
                "ari": test_stab["ari"],
                "nmi": test_stab["nmi"],
                "persistence": test_stab["persistence"],
                "learn_silhouette": main.learn_silhouette,
            },
            "nulls": nulls,
        },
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
