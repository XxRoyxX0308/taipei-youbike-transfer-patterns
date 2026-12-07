"""Assemble ``reports/FINDINGS.md`` from the metrics written by the analysis stage.

The report is generated, never hand-edited, so the numbers in it always match the
code and data that produced them.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime

from youbike_patterns import __version__
from youbike_patterns.config import Config
from youbike_patterns.io import read_json, write_text
from youbike_patterns.layout import DataLayout

logger = logging.getLogger(__name__)

SPLITS = ("learn", "validate", "test")


def _pct(value: float | None, digits: int = 1, signed: bool = False) -> str:
    if value is None:
        return "n/a"
    return f"{100 * value:+.{digits}f}%" if signed else f"{100 * value:.{digits}f}%"


def _pp(value: float | None) -> str:
    return "n/a" if value is None else f"{100 * value:+.1f} pp"


def _interval(effect: dict, fmt=_pp) -> str:
    estimate = effect.get("estimate", effect.get("change"))
    return f"{fmt(estimate)} [{fmt(effect['ci_low'])}, {fmt(effect['ci_high'])}]"


def _days(count: int) -> str:
    return f"{count} day" if count == 1 else f"{count} days"


def _note(text: str) -> str:
    """An italic, capitalised note sentence."""
    return f"_{text[:1].upper()}{text[1:]}._"


VERDICT_TEXT = {
    "supported": "**Supported**",
    "not supported": "**Not supported**",
    "withdrawn": "**Withdrawn (circular test); replacement pre-registered**",
}


def _verdict(metrics: dict) -> str:
    return VERDICT_TEXT[metrics["verdict"]]


def _type_list(types: list[dict]) -> str:
    return ", ".join(f"{t['type_label']} ({t['stations']:,})" for t in types)


def _section_h1(m: dict) -> list[str]:
    lines = [
        "## H1 - Stations form a few stable usage types",
        "",
        f"Verdict on the test split: {_verdict(m)}.",
        "",
        f"* **k = {m['chosen_k']} types** for {m['stations_typed']:,} stations. "
        f"The number of types is a {m['selection_rule']}. Silhouette is highest at "
        f"k = {m['best_silhouette_k']} and validate ARI at k = {m['best_validate_ari_k']}.",
        f"* Validate split: ARI {m['validate']['ari']:.3f}, "
        f"{_pct(m['validate']['persistence'])} of stations keep their type.",
        f"* Test split: ARI {m['test']['ari']:.3f} (criterion >= {m['criteria']['min_test_ari']}), "
        f"{_pct(m['test']['persistence'])} keep their type "
        f"(criterion >= {_pct(m['criteria']['min_test_persistence'], 0)}).",
        "",
        "| Type | Label | Role group | Stations |",
        "|---|---|---|---:|",
    ]
    lines += [
        f"| T{t['type_id']} | {t['type_label']} | {t['role_group']} | {t['stations']:,} |"
        for t in m["types"]
    ]
    lines += [
        "",
        "![Station type profiles](figures/h1_type_profiles.png)",
        "",
        "![Station type map](figures/h1_station_type_map.png)",
        "",
        "### Other numbers of types",
        "",
        "| k | Types (stations) | Learn silhouette | Test ARI | Test NMI | Keep type in test |",
        "|---:|---|---:|---:|---:|---:|",
    ]
    for alt in [{**m, "k": m["chosen_k"]}, *m["alternatives"]]:
        main = " (main)" if alt["k"] == m["chosen_k"] else ""
        lines.append(
            f"| {alt['k']}{main} | {_type_list(alt['types'])} | {alt['learn_silhouette']:.3f} | "
            f"{alt['test']['ari']:.3f} | {alt['test']['nmi']:.3f} | "
            f"{_pct(alt['test']['persistence'])} |"
        )

    sweep = m["min_activity_sweep"]
    lines += [
        "",
        "### Minimum station activity",
        "",
        f"{_note(sweep['note'])} Results for k = {sweep['k']}, month-block split.",
        "",
        "| Trip ends per month | Stations (learn / validate / test) | Validate ARI | Test ARI "
        "| Keep type in test | Meets criteria |",
        "|---:|---|---:|---:|---:|---|",
    ]
    for row in sweep["rows"]:
        main = " (main)" if row["is_main"] else ""
        lines.append(
            f"| {row['min_trip_ends_per_month']}{main} | {row['stations_learn']:,} / "
            f"{row['stations_validate']:,} / {row['stations_test']:,} | "
            f"{row['validate_ari']:.3f} | {row['test_ari']:.3f} | "
            f"{_pct(row['test_persistence'])} | {'yes' if row['meets_criteria'] else 'no'} |"
        )

    check = m["day_split_check"]
    days = check["days"]
    lines += [
        "",
        "### Stability check: whole-day split",
        "",
        f"{_note(check['note'])} Whole days are shuffled within each month and day type and "
        f"cut {' / '.join(f'{f:g}' for f in check['fractions'])} "
        f"({days['learn']} / {days['validate']} / {days['test']} days), so every part "
        "covers every season. Month blocks cannot separate other days from another season.",
        "",
        "| k | Validate ARI | Validate NMI | Test ARI | Test NMI | Keep type in test |",
        "|---:|---:|---:|---:|---:|---:|",
    ]
    for row in check["rows"]:
        lines.append(
            f"| {row['k']} | {row['validate_ari']:.3f} | {row['validate_nmi']:.3f} | "
            f"{row['test_ari']:.3f} | {row['test_nmi']:.3f} | {_pct(row['test_persistence'])} |"
        )
    lines.append("")
    return lines


def _section_h2(m: dict) -> list[str]:
    lines = [
        "## H2 - Morning riders head to offices and campuses; evening riders to homes",
        "",
        f"Verdict on the test split: {_verdict(m)}.",
        "",
        *(
            [
                f"_This test is withdrawn: {m['withdrawn']['reason']}. The table below "
                "describes the station types and is not evidence for H2. The replacement "
                "test labels destinations from land-use zoning only and is pre-registered "
                f"in `{m['withdrawn']['replacement']}`._",
                "",
            ]
            if m["verdict"] == "withdrawn"
            else []
        ),
        "Workday peak trips; percentage-point differences with "
        f"{int(100 * m['definition']['confidence_level'])}% workday-bootstrap intervals.",
        "",
        "| Split | AM - PM to office/campus | PM - AM to residential "
        "| AM - PM to school-named | Typed coverage |",
        "|---|---|---|---|---:|",
    ]
    for split in SPLITS:
        s = m["splits"][split]
        lines.append(
            f"| {split} | {_interval(s['work_effect'])} | {_interval(s['home_effect'])} | "
            f"{_interval(s['campus_name_effect'])} | {_pct(s['typed_trip_coverage'])} |"
        )
    lines += ["", "![Commute effects](figures/h2_commute_effects.png)", ""]
    return lines


def _section_h3(m: dict) -> list[str]:
    pct = lambda v: _pct(v, signed=True)  # noqa: E731
    lines = [
        "## H3 - Riding drops in rainy hours compared with similar dry hours",
        "",
        f"Verdict on the test split: {_verdict(m)}.",
        "",
        f"Rainy hour: {m['definition']['rainy_hour']}. Dry hour: {m['definition']['dry_hour']}. "
        f"Matching: {m['definition']['matching']}.",
        "",
        "| Split | Rainy hours (days) | Change vs matched dry hours | Placebo (dry vs dry) |",
        "|---|---:|---|---:|",
    ]
    for split in SPLITS:
        s = m["splits"][split]
        o = s["overall"]
        lines.append(
            f"| {split} | {o['rainy_hours']} ({o['rainy_days']}) | {_interval(o, pct)} | "
            f"{pct(s['placebo_dry_vs_dry']['change'])} |"
        )
    lines += ["", "![Rain effect](figures/h3_rain_effect.png)", ""]

    sensitivity = m["sensitivity"]
    scenarios = sensitivity["scenarios"]
    lines += [
        "### Sensitivity: typhoon days",
        "",
        f"{_note(sensitivity['note'])} "
        "Typhoons bring wind, warnings and closures as well as rain, and the office calendar "
        "still lists a work-suspension day as a workday. The estimate is repeated without "
        "those days (as rainy hours and as dry controls). Typhoon days are days with a CWA "
        "sea or land typhoon warning in effect.",
        "",
        "| Split | All days | Without work-suspension days | Without typhoon days |",
        "|---|---|---|---|",
    ]
    for split in SPLITS:
        cells = [_interval(m["splits"][split]["overall"], pct)]
        for scenario in ("without_work_suspension_days", "without_typhoon_days"):
            effect = scenarios[scenario]["splits"][split]
            excluded = scenarios[scenario]["excluded_days"][split]
            cells.append(f"{_interval(effect, pct)} ({_days(excluded)} out)")
        lines.append(f"| {split} | {' | '.join(cells)} |")
    robust = all(sensitivity["test_upper_bound_below_zero"].values())
    lines += [
        "",
        "On the test split the upper bound stays below zero in every scenario."
        if robust
        else "On the test split the upper bound is not below zero in every scenario.",
        "",
    ]
    return lines


def _section_h4(m: dict, fraction: float) -> list[str]:
    key = f"{fraction:g}"
    lines = [
        "## H4 - A few station-to-station trips carry a large share of all trips",
        "",
        f"Verdict on the test split: {_verdict(m)} ({m['definition']['criterion']}).",
        "",
        f"Share of trips carried by the top {fraction:.0%} of station pairs, observed and under "
        f"two null models ({m['definition']['null_replicates']} samples each; the null "
        "models carry the same number of trips).",
        "",
        "| Split | Pairs | Trips | Gini | Observed | Independent null | Gravity null "
        "| Mean trip (observed / gravity / independent) |",
        "|---|---:|---:|---:|---:|---:|---:|---|",
    ]
    for split in SPLITS:
        o = m["splits"][split]["observed"]
        nulls = m["splits"][split]["null_models"]
        independent, gravity = nulls["independent"], nulls["gravity"]
        lines.append(
            f"| {split} | {o['pairs']:,} | {o['trips']:,} | {o['gini']:.3f} | "
            f"{_pct(o['top_shares'][key])} | {_pct(independent['top_shares'][key])} | "
            f"{_pct(gravity['top_shares'][key])} | {o['mean_trip_km']:.2f} / "
            f"{gravity['mean_trip_km']:.2f} / {independent['mean_trip_km']:.2f} km |"
        )

    test = m["splits"]["test"]
    robustness = m["robustness"]["gravity_null"]
    gravity = test["null_models"]["gravity"]
    top_rows = [
        f"* top {float(f):.1%}: {_pct(test['observed']['top_shares'][f])} observed, "
        f"{_pct(gravity['top_shares'][f])} under the gravity null"
        for f in sorted(test["observed"]["top_shares"], key=float)
        if float(f) < fraction
    ]
    lines += [
        "",
        "### Robustness: gravity null",
        "",
        f"{_note(robustness['note'])} "
        "The independent null spreads trips over the whole network (its mean trip is "
        f"{test['null_models']['independent']['mean_trip_km']:.1f} km), so beating it mostly "
        "shows that people ride short distances. The gravity null keeps every station's "
        "departures and arrivals and a distance decay fitted on the learn split, which "
        "reproduces the trip-length distribution of the test split "
        f"({gravity['mean_trip_km']:.2f} km vs {test['observed']['mean_trip_km']:.2f} km "
        "observed).",
        "",
        f"It explains most of the concentration (top {fraction:.0%}: "
        f"{_pct(gravity['top_shares'][key])} vs {_pct(test['observed']['top_shares'][key])}), "
        "but the busiest pairs carry clearly more than size and distance predict:",
        "",
        *top_rows,
        "",
        (
            f"The observed top-{fraction:.0%} share exceeds every gravity-null sample "
            f"(+{100 * robustness['excess_top_share']:.1f} pp over their mean)."
            if robustness["observed_exceeds_every_sample"]
            else f"The observed top-{fraction:.0%} share does not exceed every gravity-null sample."
        ),
        "",
        "Corridor stability:",
        "",
    ]
    for name, values in m["stability"].items():
        rendered = ", ".join(f"{k.replace('_', ' ')} {v:.3f}" for k, v in values.items())
        lines.append(f"* {name.replace('_', ' ')}: {rendered}")
    lines += [
        "",
        "![Concentration and trip length](figures/h4_lorenz.png)",
        "",
        "![Corridor map](figures/h4_corridor_map.png)",
        "",
    ]
    return lines


def _section_rules(m: dict) -> list[str]:
    lines = [
        "## FP-growth association rules",
        "",
        f"{m['rules_learned']} rules with lift >= {m['parameters']['min_lift']} were mined on the "
        f"learn split ({m['transactions']['learn']:,} trips); {m['rules_holding_in_test']} still "
        f"hold on the test split ({m['transactions']['test']:,} trips).",
        "",
        "| Antecedent | Consequent | Learn conf. | Learn lift | Test conf. | Test lift |",
        "|---|---|---:|---:|---:|---:|",
    ]
    for rule in m["top_rules"][:15]:
        lines.append(
            f"| {rule['antecedent']} | {rule['consequent']} | {rule['learn_confidence']:.2f} | "
            f"{rule['learn_lift']:.2f} | {rule['test_confidence']:.2f} | {rule['test_lift']:.2f} |"
        )
    lines.append("")
    return lines


def write_findings(config: Config) -> None:
    layout = DataLayout(config.paths)
    cleansing = read_json(layout.cleansing_report)
    h1 = read_json(layout.metrics("h1_station_types"))
    h2 = read_json(layout.metrics("h2_commute"))
    h3 = read_json(layout.metrics("h3_rain"))
    h4 = read_json(layout.metrics("h4_corridors"))
    rules = read_json(layout.metrics("fpgrowth_rules"))

    totals = cleansing["totals"]
    matching = cleansing["station_matching"]
    verdicts = [("H1", h1), ("H2", h2), ("H3", h3), ("H4", h4)]
    generated = datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC")
    dropped = ", ".join(
        f"{rule.replace('_', ' ')} {count:,}" for rule, count in totals["dropped"].items() if count
    )
    lines = [
        "# Findings: Where and When Taipei Rides",
        "",
        f"_Generated by `ybp report` (v{__version__}) on {generated}. Do not edit by hand._",
        "",
        "Verdicts are decided on the **test split (Oct-Dec 2023)** with criteria fixed in "
        "`configs/pipeline.toml` before the test split was examined; learn (Jan-Jun) and "
        "validate (Jul-Sep) results are shown for consistency.",
        "",
        "| Hypothesis | Verdict |",
        "|---|---|",
        *[
            f"| {name}: {m['hypothesis'].split(': ', 1)[1]} | {_verdict(m)} |"
            for name, m in verdicts
        ],
        "",
        "## Data",
        "",
        f"* {totals['rows_read']:,} rentals read; {totals['rows_kept']:,} kept after cleansing "
        f"(dropped: {dropped}).",
        f"* {matching['distinct_names']:,} distinct station names; "
        f"{_pct(matching['trip_end_match_rate'], 2)} of trip ends matched to a YouBike 2.0 "
        "station with coordinates; "
        f"{_pct(matching['both_ends_match_rate'], 2)} of trips matched at both ends. The other "
        f"{matching['unmatched_trips']['either_end']:,} trips are left out of station-level "
        "analyses (station types, commute shares, corridors).",
        "",
        "![Hourly rentals](figures/overview_hourly_rentals.png)",
        "",
        *_section_h1(h1),
        *_section_h2(h2),
        *_section_h3(h3),
        *_section_h4(h4, config.corridors.top_pair_fraction),
        *_section_rules(rules),
    ]
    write_text(layout.findings, "\n".join(lines))
    logger.info("Wrote %s", layout.findings)
