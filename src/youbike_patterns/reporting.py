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

H2_HYPOTHESIS = "Morning riders head to offices and campuses; evening riders to homes."
H2_STATUS = (
    "The first H2 test is withdrawn as circular: the station types are named from their "
    "AM and PM arrival shares, so comparing AM and PM trips that end at those types measures "
    "the quantity that defined the labels. The replacement test labels destinations from "
    "land-use zoning only; it was pre-registered before any zoning data was opened and is "
    "run once on the test split for the Jan 8 report."
)


def _pct(value: float | None, digits: int = 1, signed: bool = False) -> str:
    if value is None:
        return "n/a"
    return f"{100 * value:+.{digits}f}%" if signed else f"{100 * value:.{digits}f}%"


def _verdict(metrics: dict) -> str:
    return "**Supported**" if metrics["verdict"] == "supported" else "**Not supported**"


def _table(header: list[str], rows: list[list[str]], align: str) -> list[str]:
    return [
        f"| {' | '.join(header)} |",
        "|" + "|".join("---:" if a == "r" else "---" for a in align) + "|",
        *(f"| {' | '.join(row)} |" for row in rows),
        "",
    ]


NULL_NAMES = {"hour_shuffle": "Hour-shuffle null", "multinomial": "Multinomial null"}
NULL_ROWS = (
    ("ari", "Test ARI", "{:.3f}"),
    ("nmi", "Test NMI", "{:.3f}"),
    ("persistence", "Keep type in test", "{:.1%}"),
    ("learn_silhouette", "Learn silhouette", "{:.3f}"),
)


def _null_table(m: dict) -> list[str]:
    ref = m["null_reference"]
    nulls = ref["nulls"]
    names = [n for n in NULL_NAMES if n in nulls]
    lines = [
        "### Real vs null",
        "",
        f"{ref['note'][:1].upper()}{ref['note'][1:]}. k = {ref['k']}, "
        f"{ref['replicates']} replicates per null. "
        "The hour-shuffle null permutes each station's 72 values (same permutation in "
        "learn and test), so it keeps each station's own values and identity. The "
        "multinomial null gives every station the citywide average profile at its own "
        "volume. Null columns show mean / 95th percentile / max.",
        "",
        "| | Real | " + " | ".join(NULL_NAMES[n] for n in names) + " |",
        "|---|---:|" + "---:|" * len(names),
    ]
    for stat, label, fmt in NULL_ROWS:
        cells = [
            " / ".join(fmt.format(nulls[n][stat][q]) for q in ("mean", "p95", "max")) for n in names
        ]
        lines.append(f"| {label} | {fmt.format(ref['real'][stat])} | " + " | ".join(cells) + " |")
    if "hour_shuffle" in nulls:
        real_p = ref["real"]["persistence"]
        null_p = nulls["hour_shuffle"]["persistence"]["p95"]
        if real_p <= null_p + 0.05:
            lines += [
                "",
                f"Keeping the type ({_pct(real_p)}) is not clearly above the hour-shuffle null "
                f"(95th percentile {_pct(null_p)}), which keeps each station's identity, so "
                "it measures how much a station resembles itself, not whether types exist. "
                "The ARI margin over both nulls is the evidence for structure.",
            ]
    return [*lines, ""]


def _model_selection_table(m: dict) -> list[str]:
    rows = m["model_selection"]
    ks = [row["k"] for row in rows]
    if m["gap_tibshirani_k"] is None:
        gap_text = (
            f"The gap statistic picks no k in {min(ks)}..{max(ks)}: no k has "
            "Gap(k) >= Gap(k+1) - s(k+1) (Tibshirani rule)."
        )
    else:
        gap_text = f"The gap statistic (Tibshirani rule) picks k = {m['gap_tibshirani_k']}."
    lines = [
        f"### Model selection, k = {min(ks)}..{max(ks)}",
        "",
        f"Fitted on learn; stability on validate. Gap uses {m['gap_reference']}. {gap_text}",
        "",
    ]
    table = [
        [
            f"{row['k']}{' (main)' if row['k'] == m['chosen_k'] else ''}",
            f"{row['learn_silhouette']:.3f}",
            f"{row['validate_ari']:.3f}",
            f"{row['validate_nmi']:.3f}",
            f"{row['gap']:.3f}",
            f"{row['gap_s']:.4f}",
        ]
        for row in rows
    ]
    return lines + _table(
        ["k", "Learn silhouette", "Validate ARI", "Validate NMI", "Gap", "Gap s.e."],
        table,
        "rrrrrr",
    )


TYPE_NAME_NOTE = (
    "Type names describe the usage profile only (rental-heavy: departures >= 65% of trip "
    "ends; balanced: >= 25%; AM- or PM-arrival: that peak's arrivals >= 1.25x the other's). "
    "Whether AM-arrival stations are workplaces is not tested here (see the pre-registered "
    "zoning test). Code labels are the names the code uses (FP-growth rules)."
)


def _criteria_caveat(m: dict) -> list[str]:
    """Why passing the pre-registered bars is not, by itself, evidence of types.

    Every number cited names its threshold N. A null that was not run is left out; with
    no null at all there is no caveat.
    """
    criteria = m["criteria"]
    sweep = m["min_activity_sweep"]
    rows = [r for r in sweep["rows"] if "null_test_ari_max" in r]
    main_n = next(
        (r["min_trip_ends_per_month"] for r in sweep["rows"] if r["is_main"]),
        None,
    )
    nulls = m.get("null_reference", {}).get("nulls", {})
    facts = []
    if rows:
        top = max(rows, key=lambda r: r["null_test_ari_max"])
        value, n = top["null_test_ari_max"], top["min_trip_ends_per_month"]
        if value >= criteria["min_test_ari"]:
            facts.append(
                f"a no-structure null reaches test ARI {value:.3f} at N = {n}, "
                f"above the {criteria['min_test_ari']} bar"
            )
        else:
            facts.append(
                f"the highest null test ARI, {value:.3f} at N = {n}, is only "
                f"{criteria['min_test_ari'] - value:.3f} below the {criteria['min_test_ari']} bar"
            )
    if "hour_shuffle" in nulls and main_n is not None:
        facts.append(
            f"the hour-shuffle null keeps {_pct(nulls['hour_shuffle']['persistence']['p95'])} "
            f"of stations in their type at N = {main_n} (95th percentile)"
        )
    if not facts:
        return []
    note = sweep.get("null", "")
    lead = f"_{note[:1].upper()}{note[1:]}._ " if note else ""
    return [
        f"{lead}The pre-registered bars (test ARI >= {criteria['min_test_ari']}, "
        f"{_pct(criteria['min_test_persistence'], 0)} keep their type) are not by themselves "
        f"evidence of types: {', and '.join(facts)}. "
        "The evidence is the margin of the real test ARI over the null column.",
    ]


def _null_bullet(m: dict) -> str:
    null = m.get("null_reference", {}).get("nulls", {}).get("multinomial")
    if null is None:
        return ""
    return (
        f" Multinomial null test ARI: 95th percentile {null['ari']['p95']:.3f}, "
        f"max {null['ari']['max']:.3f}."
    )


def _null_margin(m: dict) -> str:
    """Real test ARI against the multinomial null max, for the verdict line ('' if no null)."""
    null = m.get("null_reference", {}).get("nulls", {}).get("multinomial")
    if null is None:
        return ""
    return f": test ARI {m['test']['ari']:.3f} vs multinomial null max {null['ari']['max']:.3f}"


def _section_h1(m: dict) -> list[str]:
    lines = [
        "## H1 - Stations form a few stable usage types",
        "",
        f"Verdict on the test split: {_verdict(m)}{_null_margin(m)}.",
        "",
        f"* **k = {m['chosen_k']} types** for {m['stations_typed']:,} stations. The number of "
        f"types is a {m['selection_rule']}. Silhouette is highest at k = "
        f"{m['best_silhouette_k']} and validate ARI at k = {m['best_validate_ari_k']}.",
        f"* Test split: ARI {m['test']['ari']:.3f} (criterion >= {m['criteria']['min_test_ari']}), "
        f"{_pct(m['test']['persistence'])} keep their type "
        f"(criterion >= {_pct(m['criteria']['min_test_persistence'], 0)}).{_null_bullet(m)}",
        "",
        "![Station type profiles](figures/h1_type_profiles.png)",
        "",
        "![Station type map](figures/h1_station_type_map.png)",
        "",
        *_null_table(m),
        *_model_selection_table(m),
        "### Other numbers of types",
        "",
    ]
    rows = [
        [
            f"{alt['k']}{' (main)' if alt['k'] == m['chosen_k'] else ''}",
            ", ".join(f"{t['type_name']} ({t['stations']:,})" for t in alt["types"]),
            f"{alt['learn_silhouette']:.3f}",
            f"{alt['test']['ari']:.3f}",
            _pct(alt["test"]["persistence"]),
            ", ".join(t["type_label"] for t in alt["types"]),
        ]
        for alt in [{**m, "k": m["chosen_k"]}, *m["alternatives"]]
    ]
    lines += _table(
        [
            "k",
            "Types (stations)",
            "Learn silhouette",
            "Test ARI",
            "Keep type in test",
            "Code labels",
        ],
        rows,
        "rlrrrl",
    )
    lines += [TYPE_NAME_NOTE, ""]

    sweep = m["min_activity_sweep"]
    lines += [
        "### Minimum station activity",
        "",
        f"_{sweep['note'][:1].upper()}{sweep['note'][1:]}._ k = {sweep['k']}, month blocks.",
        "",
    ]
    rows = [
        [
            f"{r['min_trip_ends_per_month']}{' (main)' if r['is_main'] else ''}",
            f"{r['stations_learn']:,} / {r['stations_validate']:,} / {r['stations_test']:,}",
            f"{r['test_ari']:.3f}",
            _pct(r["test_persistence"]),
            f"{r['null_test_ari_p95']:.3f}",
            "yes" if r["test_ari_above_null_max"] else "no",
        ]
        for r in sweep["rows"]
    ]
    lines += _table(
        [
            "Trip ends per month",
            "Stations (learn / validate / test)",
            "Test ARI",
            "Keep type",
            "Null test ARI p95",
            "Test ARI > null max",
        ],
        rows,
        "rlrrrl",
    )
    lines += [*_criteria_caveat(m), ""]

    check = m["day_split_check"]
    days = check["days"]
    lines += [
        "### Stability check: whole-day split",
        "",
        f"Stability check only. Whole days are shuffled within each month and day type and cut "
        f"{' / '.join(f'{f:g}' for f in check['fractions'])} ({days['learn']} / "
        f"{days['validate']} / {days['test']} days), so every part covers every season.",
        "",
    ]
    rows = [
        [str(r["k"]), f"{r['test_ari']:.3f}", f"{r['test_nmi']:.3f}", _pct(r["test_persistence"])]
        for r in check["rows"]
    ]
    lines += _table(["k", "Test ARI", "Test NMI", "Keep type in test"], rows, "rrrr")
    return lines


def _section_h3(m: dict) -> list[str]:
    def pct(value: float | None) -> str:
        return _pct(value, signed=True)

    d = m["definition"]
    rows = []
    for split in SPLITS:
        o, placebo = m["splits"][split]["overall"], m["splits"][split]["placebo_dry_vs_dry"]
        rows.append(
            [
                split,
                f"{o['rainy_hours']} ({o['rainy_days']})",
                f"{pct(o['change'])} [{pct(o['ci_low'])}, {pct(o['ci_high'])}]",
                pct(placebo["change"]),
            ]
        )
    return [
        "## H3 - Riding drops in rainy hours compared with similar dry hours",
        "",
        f"Verdict on the test split: {_verdict(m)}.",
        "",
        f"Rainy hour: {d['rainy_hour']}. Dry hour: {d['dry_hour']}. Matching: {d['matching']}.",
        "",
        *_table(
            ["Split", "Rainy hours (days)", "Change vs matched dry hours", "Placebo (dry vs dry)"],
            rows,
            "lrlr",
        ),
        "![Rain effect](figures/h3_rain_effect.png)",
        "",
    ]


def _section_h4(m: dict, fraction: float) -> list[str]:
    key = f"{fraction:g}"
    rows = []
    for split in SPLITS:
        o = m["splits"][split]["observed"]
        nulls = m["splits"][split]["null_models"]
        rows.append(
            [
                split,
                f"{o['pairs']:,}",
                f"{o['gini']:.3f}",
                _pct(o["top_shares"][key]),
                _pct(nulls["gravity"]["top_shares"][key]),
                _pct(nulls["independent"]["top_shares"][key]),
            ]
        )
    test = m["splits"]["test"]
    gravity = test["null_models"]["gravity"]
    robustness = m["robustness"]["gravity_null"]
    beyond = (
        "exceeds every gravity-null sample"
        if robustness["observed_exceeds_every_sample"]
        else "does not exceed every gravity-null sample"
    )
    return [
        "## H4 - A few station-to-station trips carry a large share of all trips",
        "",
        f"Verdict on the test split: {_verdict(m)} ({m['definition']['criterion']}).",
        "",
        f"Share of trips carried by the top {fraction:.0%} of station pairs, observed and under "
        f"two null models ({m['definition']['null_replicates']} samples each).",
        "",
        *_table(
            ["Split", "Pairs", "Gini", "Observed", "Gravity null", "Independent null"],
            rows,
            "lrrrrr",
        ),
        "The independent null spreads trips over the whole network (mean trip "
        f"{test['null_models']['independent']['mean_trip_km']:.1f} km), so beating it mostly "
        "shows that people ride short distances. The gravity null keeps every station's "
        "departures and arrivals and a distance decay fitted on the learn split "
        f"({gravity['mean_trip_km']:.2f} km vs {test['observed']['mean_trip_km']:.2f} km "
        f"observed). It explains most of the concentration, but the observed share {beyond} "
        f"(+{100 * robustness['excess_top_share']:.1f} pp over their mean): specific corridors "
        "carry more trips than station sizes and distance predict.",
        "",
        "![Concentration](figures/h4_concentration.png)",
        "",
        "![Corridor map](figures/h4_corridor_map.png)",
        "",
    ]


def _section_rules(m: dict) -> list[str]:
    rows = [
        [
            r["antecedent"],
            r["consequent"],
            f"{r['learn_confidence']:.2f}",
            f"{r['learn_lift']:.2f}",
            f"{r['test_confidence']:.2f}",
            f"{r['test_lift']:.2f}",
        ]
        for r in m["top_rules"][:15]
    ]
    return [
        "## FP-growth association rules",
        "",
        f"{m['rules_learned']} rules with lift >= {m['parameters']['min_lift']} were mined on the "
        f"learn split ({m['transactions']['learn']:,} trips); {m['rules_holding_in_test']} still "
        f"hold on the test split ({m['transactions']['test']:,} trips).",
        "",
        *_table(
            ["Antecedent", "Consequent", "Learn conf.", "Learn lift", "Test conf.", "Test lift"],
            rows,
            "llrrrr",
        ),
    ]


def write_findings(config: Config) -> None:
    layout = DataLayout(config.paths)
    cleansing = read_json(layout.cleansing_report)
    h1 = read_json(layout.metrics("h1_station_types"))
    h3 = read_json(layout.metrics("h3_rain"))
    h4 = read_json(layout.metrics("h4_corridors"))
    rules = read_json(layout.metrics("fpgrowth_rules"))

    totals = cleansing["totals"]
    matching = cleansing["station_matching"]
    generated = datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC")
    dropped = ", ".join(
        f"{rule.replace('_', ' ')} {count:,}" for rule, count in totals["dropped"].items() if count
    )

    def short(m: dict) -> str:
        return m["hypothesis"].split(": ", 1)[1]

    lines = [
        "# Findings: Where and When Taipei Rides",
        "",
        f"_Generated by `ybp report` (v{__version__}) on {generated}. Do not edit by hand._",
        "",
        "Verdicts are decided on the **test split (Oct-Dec 2023)** with criteria fixed in "
        "`configs/pipeline.toml` before the test split was examined.",
        "",
        "| Hypothesis | Verdict |",
        "|---|---|",
        f"| H1: {short(h1)} | {_verdict(h1)} |",
        f"| H2: {H2_HYPOTHESIS} | **Withdrawn** (circular test; replacement pre-registered) |",
        f"| H3: {short(h3)} | {_verdict(h3)} |",
        f"| H4: {short(h4)} | {_verdict(h4)} |",
        "",
        "## Data",
        "",
        f"* {totals['rows_read']:,} rentals read; {totals['rows_kept']:,} kept after cleansing "
        f"(dropped: {dropped}).",
        f"* {matching['distinct_names']:,} distinct station names; "
        f"{_pct(matching['trip_end_match_rate'], 2)} of trip ends matched to a YouBike 2.0 "
        f"station with coordinates; {_pct(matching['both_ends_match_rate'], 2)} of trips "
        f"matched at both ends. The other {matching['unmatched_trips']['either_end']:,} trips "
        "are left out of station-level analyses.",
        "",
        *_section_h1(h1),
        "## H2 - Morning riders head to offices and campuses; evening riders to homes",
        "",
        H2_STATUS,
        "",
        *_section_h3(h3),
        *_section_h4(h4, config.corridors.top_pair_fraction),
        *_section_rules(rules),
    ]
    write_text(layout.findings, "\n".join(lines))
    logger.info("Wrote %s", layout.findings)
