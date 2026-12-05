"""Audit (agent C): H3 rain effect, recomputed from data/raw by recompute/r_rain.py.

Teammate claims are taken from `git show main:reports/metrics/h3_rain.json`.
Association only: none of these tests establishes that rain causes fewer rentals.
"""

from __future__ import annotations

import pytest

pytestmark = pytest.mark.audit

CLAIMS = {  # main:reports/metrics/h3_rain.json
    "learn": {
        "change": -0.6410229416318878,
        "ci_low": -0.6848567552870358,
        "ci_high": -0.5898478184936516,
        "rainy_hours": 167,
        "rainy_days": 50,
        "placebo": -0.013950490751327866,
    },
    "validate": {
        "change": -0.7013279346140449,
        "ci_low": -0.8676866626409531,
        "ci_high": -0.49438947882632084,
        "rainy_hours": 126,
        "rainy_days": 37,
        "placebo": -0.01402376858676374,
    },
    "test": {
        "change": -0.6256752928619038,
        "ci_low": -0.700070632095837,
        "ci_high": -0.5277453318896905,
        "rainy_hours": 96,
        "rainy_days": 21,
        "placebo": -0.00734562175758746,
    },
}


@pytest.fixture(scope="module")
def r():
    import r_rain

    return r_rain.load()


def test_exact_duplicates_barely_move_hourly_totals(r):
    h = r["hourly"]
    assert r["trips"]["exact_duplicate_rows"] > 0
    assert abs(h["sum_rentals_pipe"] - h["sum_rentals_pipe_dedup"]) / h["sum_rentals_pipe"] < 0.005


def test_dedup_does_not_change_matched_estimate(r):
    for s in ("learn", "validate", "test"):
        a = r["teammate_replication"][s]["change"]
        b = r["teammate_replication_dedup"][s]["change"]
        assert abs(a - b) < 0.005


def test_codis_and_nchu_agree_hour_by_hour_with_same_end_stamps(r):
    """NCHU is a mirror of the same CWA station: this confirms the stamp convention only."""
    w = r["weather"]
    if not w.get("nchu_available", True):
        pytest.skip(w.get("nchu_note", "NCHU mirror not available"))
    same = w["nchu_stamp_minus_codis_stamp_+0h"]
    assert same["hours_compared"] == 8760
    assert same["precip_raw_equal_share"] == 1.0
    assert same["temp_equal_share"] == 1.0
    # A one-hour shift breaks the agreement: the two sources stamp the same hour-covering.
    assert w["nchu_stamp_minus_codis_stamp_+1h"]["temp_equal_share"] < 0.5
    assert w["counts_full_year"]["missing_precip_hours"] == 0


def test_precipitation_has_0_5_mm_resolution(r):
    w = r["weather"]
    assert w["positive_values_multiple_of_0_5_share"] == 1.0
    assert w["counts_full_year"]["hours_between_0_and_0_5_exclusive"] == 0
    c = w["counts_full_year"]
    assert (c["trace_hours"], c["hours_ge_0_5"], c["hours_ge_1_0"]) == (806, 532, 305)
    if w.get("nchu_available", True):
        assert w["counts_full_year_nchu"] == {
            "trace_hours": 806,
            "hours_ge_0_5": 532,
            "hours_ge_1_0": 305,
        }


def test_pipeline_alignment_is_the_strongest_association(r):
    a = r["alignment"]
    assert a["strongest_negative_association"] == "stamp_h+1_covers_h_to_h+1_PIPELINE"


@pytest.mark.parametrize("split", ["learn", "validate", "test"])
def test_teammate_matched_estimate_reproduces(r, split):
    mine, claim = r["teammate_replication"][split], CLAIMS[split]
    assert mine["rainy_hours"] == claim["rainy_hours"]
    assert mine["rainy_days"] == claim["rainy_days"]
    assert mine["change"] == pytest.approx(claim["change"], abs=1e-6)
    assert mine["ci_low"] == pytest.approx(claim["ci_low"], abs=1e-6)
    assert mine["ci_high"] == pytest.approx(claim["ci_high"], abs=1e-6)
    assert mine["placebo_change"] == pytest.approx(claim["placebo"], abs=1e-6)


def test_placebo_is_near_zero(r):
    for s in ("learn", "validate", "test"):
        assert abs(r["teammate_replication"][s]["placebo_change"]) < 0.03


@pytest.mark.xfail(
    strict=True,
    reason=(
        "FINDING H3-1: the validate headline (-70.1%) counts 8 'rainy' hours on 2023-08-03, a day with "
        "9 rentals in hours 0-5 and zero rentals in every service hour 06-23 (system closed for Typhoon "
        "Khanun); the missing hours are zero-filled at analysis/mapreduce.py:53. Treating them as missing "
        "gives -55.7%; a service outage is not a rider response to rain."
    ),
)
def test_validate_estimate_not_driven_by_outage_hours(r):
    assert r["outage_days"] == ["2023-08-03"]
    headline = r["teammate_replication"]["validate"]["change"]
    no_outage = r["replication_outage_hours_as_missing"]["validate"]["change"]
    assert abs(headline - no_outage) < 0.05


@pytest.mark.parametrize("definition", ["rain_ge_0_5", "rain_ge_1_0", "rain_ge_0_5_no_typhoon"])
@pytest.mark.parametrize("scope", ["full_year", "learn", "validate", "test"])
def test_stricter_matching_effect_is_negative(r, definition, scope):
    e = r["strict_matched"][definition][scope]
    assert e["treated_hours"] >= 20
    assert e["ci_high"] < 0


def test_stricter_matching_agrees_with_teammate_on_test(r):
    strict = r["strict_matched"]["rain_ge_0_5"]["test"]["change"]
    assert abs(strict - CLAIMS["test"]["change"]) < 0.05


def test_trace_hours_are_not_dry(r):
    # Trace-only hours show their own (smaller) drop, so excluding them from dry controls is right.
    for scope in ("full_year", "test"):
        e = r["strict_matched"]["trace_only"][scope]
        assert e["ci_high"] < 0
        assert e["change"] > r["strict_matched"]["rain_ge_0_5"][scope]["change"]


def test_overdispersion_requires_negative_binomial(r):
    full = r["nb_glm"]["full_year"]["rain_only"]
    assert full["poisson_pearson_dispersion"] > 5
    assert full["alpha_nb2"] > 0.01


@pytest.mark.parametrize("scope", ["full_year", "learn", "validate", "test"])
@pytest.mark.parametrize(
    "model", ["rain_only", "rain_trace_wetbuffer", "rain_only_without_typhoon_days"]
)
def test_rain_association_survives_nb_controls(r, scope, model):
    rr = r["nb_glm"][scope][model]["rain05"]
    assert rr["ci_high"] < 1.0


def test_nb_and_matched_estimates_are_consistent_on_test(r):
    """Tolerance 0.10: the two estimands differ by construction. The matched estimate is a
    geometric mean of (r+1)/(c+1) over rainy hours; the NB rate ratio is a multiplicative
    effect on expected counts, adjusted for temperature and month. Observed gap: 0.068
    (-55.8% vs -62.6%), and the test-split NB CI half-width is about 0.10 in rate-ratio
    units, so a tighter bound would test noise. Both must also be clearly negative."""
    rr = r["nb_glm"]["test"]["rain_only"]["rain05"]["rate_ratio"]
    assert rr - 1 < -0.4 and CLAIMS["test"]["change"] < -0.4
    assert abs((rr - 1) - CLAIMS["test"]["change"]) < 0.10
