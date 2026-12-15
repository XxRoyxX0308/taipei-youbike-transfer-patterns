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
    "The first H2 test (v1) is withdrawn as circular: the station types are named from their "
    "AM and PM arrival shares, so comparing AM and PM trips that end at those types measures "
    "the quantity that defined the labels. The replacement test labels destinations from "
    "land-use zoning only; it was pre-registered before any zoning data was opened and is "
    "run once on the test split for the Jan 8 report."
)
H2_V1_WITHDRAWN = (
    "The first H2 test (v1) is withdrawn as circular: the station types were named from their "
    "AM and PM arrival shares, so it measured the quantity that defined the labels. H2 v2 "
    "labels each Taipei City station from land-use zoning only (150 m buffer), with rules "
    "pre-registered in `research/h2_landuse/preregistration_v2_DRAFT.md` (commit 8e7d574) "
    "before any trip data was read for it. It was run once on the test split."
)
H2_HALVES = (
    ("work_school", "Delta_W: AM minus PM share ending at work/school stations"),
    ("residential", "Delta_R: PM minus AM share ending at residential stations"),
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


def _points(value: float) -> str:
    return f"{100 * value:+.2f} pts"


def _yes(flag: bool) -> str:
    return "yes" if flag else "no"


def _h2_verdict(m: dict | None) -> str:
    if m is None:
        return "**Withdrawn** (circular test; replacement pre-registered)"
    if m["verdict"] == "supported":
        return "**Supported** (v2, pre-registered, zoning labels)"
    return f"**{m['verdict_text']}** (v2, pre-registered, zoning labels)"


def _section_h2(m: dict | None) -> list[str]:
    title = "## H2 - Morning riders head to offices and campuses; evening riders to homes"
    if m is None:
        return [title, "", H2_STATUS, ""]
    test = m["splits"]["test"]["primary"]
    rows = []
    for key, name in H2_HALVES:
        h = test["measures"][key]
        c, ci = h["conditions"], h["bootstrap_ci_95"]
        rows.append(
            [
                name,
                _points(h["delta"]),
                f"{h['volume_null']['p_holm']:.4f} ({_yes(c['holm_p_le_0.05'])})",
                f"{_points(ci[0])} to {_points(ci[1])} ({_yes(c['ci_entirely_above_0'])})",
                _yes(c["effect_ge_2_points"]),
                f"{_points(h['shuffled_null']['pct_95'])} "
                f"({_yes(c['above_shuffled_95th_percentile'])})",
                f"**{_yes(h['passes'])}**",
            ]
        )
    sens_rows = []
    for res in m["splits"]["test"]["sensitivities"].values():
        w, r = res["measures"]["work_school"], res["measures"]["residential"]
        if "verdict" in res:
            passes = f"{_yes(w['passes'])} / {_yes(r['passes'])}"
        else:
            passes = "no null (point estimate and interval only)"
        sens_rows.append([res["title"], _points(w["delta"]), _points(r["delta"]), passes])
    val = m["splits"]["validate"]["primary"]
    return [
        title,
        "",
        f"Verdict on the test split: {_h2_verdict(m)}. Test row of the pre-registered verdict "
        f"table: {test['verdict']['row']}. The result is an association at zoning level, "
        "not proof of trip purpose.",
        "",
        H2_V1_WITHDRAWN,
        "",
        "Run deviation D1 (zoning and gauge files not yet in `data/manifest.json`, spatial "
        "libraries not pinned) is closed: both are now recorded, and the labels did not change.",
        "",
        f"Test: {test['population_stations']:,} stations; {test['trips']['am']:,} AM and "
        f"{test['trips']['pm']:,} PM workday trips on {test['workdays']} workdays.",
        "",
        *_table(
            [
                "Measure",
                "Effect",
                "Holm p <= 0.05",
                "95% interval above 0",
                "Effect >= 2 pts",
                "Above shuffled-label 95th pct",
                "Passes",
            ],
            rows,
            "lrrrlrl",
        ),
        f"Validate (Jul-Sep, not used for the verdict): Delta_W "
        f"{_points(val['measures']['work_school']['delta'])}, Delta_R "
        f"{_points(val['measures']['residential']['delta'])}; both halves pass: "
        f"{_yes(all(h['passes'] for h in val['measures'].values()))}.",
        "",
        "Sensitivity analyses on test (reported only; they cannot change the verdict). "
        "Passes is shown as work/school / residential:",
        "",
        *_table(["Analysis", "Delta_W", "Delta_R", "Passes"], sens_rows, "lrrl"),
    ]


def _section_h3_nearest(m: dict | None) -> list[str]:
    if m is None:
        return []

    def pct(value: float | None) -> str:
        return _pct(value, signed=True)

    rows = []
    for split in SPLITS:
        b, c = m["versions"]["B"][split], m["versions"]["C"][split]
        rows.append(
            [
                split,
                f"{pct(b['pooled_change'])} [{pct(b['ci_95'][0])}, {pct(b['ci_95'][1])}]",
                f"{pct(c['pooled_change'])} [{pct(c['ci_95'][0])}, {pct(c['ci_95'][1])}]",
                f"{100 * (c['pooled_change'] - b['pooled_change']):+.1f} pts",
            ]
        )
    return [
        "### H3 with the nearest rain gauge (EXPLORATORY)",
        "",
        "EXPLORATORY: planned after the Oct-Dec result above was known, so it cannot change "
        "the H3 verdict and has no pass or fail. Each typed station uses its nearest CWA gauge; "
        "a dry hour also needs no rain and no trace at 466920. Areas are pooled with fixed "
        "Jan-Jun rental weights. Plan: `research/rain_gauges/analysis_plan_nearest_gauge.md`.",
        "",
        *_table(
            [
                "Split",
                "B: 466920 for every area",
                "C: nearest gauge",
                "C minus B",
            ],
            rows,
            "lrrr",
        ),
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
    h2_path, h3_local_path = layout.metrics("h2_landuse_v2"), layout.metrics("h3_nearest_gauge")
    h2 = read_json(h2_path) if h2_path.exists() else None
    h3_local = read_json(h3_local_path) if h3_local_path.exists() else None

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
        f"| H2: {H2_HYPOTHESIS} | {_h2_verdict(h2)} |",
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
        *_section_h2(h2),
        *_section_h3(h3),
        *_section_h3_nearest(h3_local),
        *_section_h4(h4, config.corridors.top_pair_fraction),
        *_section_rules(rules),
    ]
    write_text(layout.findings, "\n".join(lines))
    logger.info("Wrote %s", layout.findings)
