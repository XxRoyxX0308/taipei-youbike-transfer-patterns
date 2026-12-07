"""Audit B: H1 (station types) and H2 (commute) recomputed from raw trips.

Each test states what a valid H1/H2 would require. Requirements the current method
fails are marked xfail(strict=True) with the finding, so the suite documents them and
turns red if a later change silently fixes (or re-breaks) them.
Numbers come from tests/audit/recompute/r_cluster.py (audit/recomputed/r_cluster.json).
"""

from __future__ import annotations

import pytest

pytestmark = pytest.mark.audit


@pytest.fixture(scope="module")
def r():
    import r_cluster

    return r_cluster.load()


def kt(r, k):
    return next(row for row in r["k_table"] if row["k"] == k)


# ---------------------------------------------------------------- reproduction
def test_profiles_sum_to_one_and_have_72_features(r):
    assert r["features"]["n_features"] == 72
    assert max(r["features"]["max_abs_rowsum_minus_1"].values()) < 1e-9


def test_station_count_close_to_teammate(r):
    assert abs(r["features"]["stations_eligible_N100"]["learn"] - 1222) / 1222 < 0.03


def test_k4_silhouette_and_stability_reproduce(r):
    t = r["stability_real"]["k4_test"]
    assert abs(kt(r, 4)["silhouette"] - 0.2327) < 0.01
    assert abs(kt(r, 4)["validate_ari"] - 0.8971) < 0.03
    assert abs(t["ari"] - 0.9293) < 0.05
    assert abs(t["persistence"] - 0.9004) < 0.03


def test_dropped_selection_rule_gave_k4_on_old_candidates(r):
    """Historical record only. The pipeline's old rule (max validate ARI, ties within 0.02 to
    the higher silhouette, k_candidates 3..8) gave k=4. b1a965e removed that rule and fixed
    k=4 in configs/pipeline.toml as a modelling choice, so this no longer checks the pipeline.
    On main's k_candidates 2..8 the old rule would pick k=2 (validate ARI 0.954 vs 0.898)."""
    assert r["selected_k_pipeline_rule"] == 4


def test_h2_effects_reproduce(r):
    h = r["h2"]["cluster_test"]
    assert abs(h["work_effect"]["estimate"] - 0.3215) < 0.01
    assert abs(h["home_effect"]["estimate"] - 0.3008) < 0.01


# ---------------------------------------------------------------- H1 vs nulls
def test_silhouette_above_hour_shuffle_null(r):
    assert (
        kt(r, 4)["silhouette"]
        > r["stability_nulls"]["a1_hour_shuffle_same_perm"]["learn_silhouette"]["p95"]
    )


def test_silhouette_above_multinomial_null(r):
    assert (
        kt(r, 4)["silhouette"]
        > r["stability_nulls"]["c_multinomial_citywide_mean"]["learn_silhouette"]["p95"]
    )


def test_test_ari_clearly_above_protocol_nulls(r):
    real = r["stability_real"]["k4_test"]["ari"]
    for null in (
        "a1_hour_shuffle_same_perm",
        "a2_hour_shuffle_indep_perm",
        "c_multinomial_citywide_mean",
    ):
        assert real > r["stability_nulls"][null]["ari"]["max"] + 0.3


def test_kmeans_seed_stable_with_n_init_25(r):
    assert r["seed_sensitivity"]["n_init_25"]["pairwise_ari"]["min"] > 0.95


def test_transit_hub_cluster_enriched_for_mrt_names(r):
    c = r["confounds"]
    assert c["transit_hub_mrt_name_fraction"] > 2 * c["overall_mrt_name_fraction"]


def null_k(r, k):
    return next(x for x in r["k_table_multinomial_null"] if x["k"] == k)


def test_real_ari_far_above_null_at_chosen_k(r):
    # chosen k=4: multinomial null learn->validate ARI mean ~0.33, max ~0.51 (20 runs); real 0.90
    n4 = null_k(r, 4)
    assert n4["null_validate_ari_n"] >= 20
    assert kt(r, 4)["validate_ari"] > n4["null_validate_ari_max"] + 0.3


@pytest.mark.xfail(
    strict=True,
    reason="FINDING H1-ARI-BAR: pre-registered min_test_ari=0.5 (configs/pipeline.toml) "
    "lies inside the multinomial-null ARI range across k=2..8 (null means 0.23-0.39, maxima "
    "0.42-0.66, 20 runs per k), so passing the 0.5 bar is not evidence of structure",
)
def test_preregistered_ari_threshold_exceeds_null_max_across_k(r):
    assert all(x["null_validate_ari_n"] >= 20 for x in r["k_table_multinomial_null"])
    assert 0.5 > max(x["null_validate_ari_max"] for x in r["k_table_multinomial_null"])


@pytest.mark.xfail(
    strict=True,
    reason="FINDING: persistence 0.90 is no higher than an hour-shuffled null that "
    "keeps station identity (p95 0.90); persistence measures station self-similarity, not types",
)
def test_persistence_above_identity_preserving_null(r):
    real = r["stability_real"]["k4_test"]["persistence"]
    assert real > r["stability_nulls"]["a1_hour_shuffle_same_perm"]["persistence"]["p95"] + 0.05


@pytest.mark.xfail(
    strict=True,
    reason="FINDING: test ARI is not robust to the eligibility threshold "
    "(5-seed means 0.89/0.95/0.75/0.91 at N=50/100/200/500 trip ends per month; N=200 dip "
    "0.752-0.756 across seeds, so not a seed artefact)",
)
def test_test_ari_robust_to_threshold(r):
    rows = [s for s in r["threshold_sweep"] if s["N_per_month"] > 0]
    assert all(s["test_ari_5seeds"]["n"] >= 5 for s in rows)
    assert min(s["test_ari_5seeds"]["max"] for s in rows) >= 0.85


@pytest.mark.xfail(
    strict=True,
    reason="FINDING (accepted in b1a965e): silhouette is maximal at k=2 (0.342), so k=4 "
    "is not best by silhouette; main now fixes k=4 as a modelling choice, reports k=2 next "
    "to it and k_candidates 2..8 (configs/pipeline.toml)",
)
def test_selected_k_best_by_silhouette(r):
    assert r["selected_k_silhouette"] == 4


@pytest.mark.xfail(
    strict=True,
    reason="FINDING: gap statistic (both references) increases monotonically to k=8; "
    "no Tibshirani k in 2..8, so gap gives no support for k=4",
)
def test_gap_statistic_supports_k4(r):
    assert r["gap_colperm_tibshirani_k"] == 4 or r["gap_rowshuffle_tibshirani_k"] == 4


# ---------------------------------------------------------------- confounds
@pytest.mark.xfail(
    strict=True,
    reason="FINDING: departure share alone explains eta^2=0.87 of its variance across "
    "clusters and 76% of between-cluster SS is linear in departure share; types are mostly a "
    "departure-share (MRT-exit) axis",
)
def test_clusters_not_reducible_to_departure_share(r):
    c = r["confounds"]
    assert c["eta2_depshare_by_cluster"] < 0.5
    assert c["between_cluster_ss_fraction_linear_in_depshare"] < 0.5


def test_clusters_not_volume_bins(r):
    assert r["confounds"]["ari_kmeans_vs_logvolume_quartiles"] < 0.2


@pytest.mark.xfail(
    strict=True,
    reason="FINDING: with departure and arrival blocks normalised separately, k=4 "
    "silhouette (0.128-0.132 over 5 seeds) is below the multinomial-null p95 (0.178, 20 runs); "
    "no k in 2..8 clears the null max; once the departure-share axis is removed, almost no "
    "structure is left",
)
def test_role_normalised_k4_structure_above_null(r):
    row = next(x for x in r["confounds"]["role_normalised_k_table"] if x["k"] == 4)
    assert row["null_n"] >= 20 and row["silhouette_5seeds"]["n"] >= 5
    assert row["silhouette_5seeds"]["min"] > row["null_multinomial_silhouette_p95"]


@pytest.mark.xfail(
    strict=True,
    reason="FINDING: Ward k=4 agrees with k-means k=4 only at ARI 0.57; "
    "the partition is algorithm-dependent",
)
def test_ward_agrees_with_kmeans(r):
    assert r["ward_vs_kmeans_ari_k4"] >= 0.7


# ---------------------------------------------------------------- H2
def test_h2_random_permuted_labels_give_no_effect(r):
    c2 = r["h2"]["c2_permuted_role_groups"]
    assert abs(c2["work_effect"]["mean"]) < 0.02 and abs(c2["home_effect"]["mean"]) < 0.02


@pytest.mark.xfail(
    strict=True,
    reason="FINDING (circularity, station_types.py:313-317 + commute.py; H2 withdrawn in "
    "b1a965e): the "
    "per-station AM>PM arrival rule with NO clustering gives a larger effect (+37pp/+37pp) than "
    "the clusters (+32/+30pp); H2's effect is the labelling rule re-measured, not evidence of types",
)
def test_h2_clustering_adds_beyond_labelling_rule(r):
    h = r["h2"]
    assert (
        h["cluster_test"]["work_effect"]["estimate"]
        > h["c1_station_rule_no_clustering_test"]["work_effect"]["estimate"]
    )


def test_departure_rule_recorded_as_not_a_valid_h2_test(r):
    # Not evidence for or against H2: departure and arrival dominance are anti-aligned per station
    # (stations are AM-busy or PM-busy in both directions). Kept only as a documented data property.
    h = r["h2"]["departure_rule_test"]
    assert h["valid_non_circular_test"] is False
    assert h["corr_log_am_pm_arrival_vs_log_pm_am_departure"] < -0.4


@pytest.mark.xfail(
    strict=True,
    reason="FINDING H2-2: campus-name effect not above random station sets "
    "(+0.8pp vs random same-size set p95 +1.8pp, 300 sets); a day-only bootstrap CI ignores "
    "between-station variation",
)
def test_campus_name_effect_beats_random_station_sets(r):
    e = r["h2"]["campus_name_strict"]
    assert e["estimate"] > e["random_same_size_null"]["p95"]
