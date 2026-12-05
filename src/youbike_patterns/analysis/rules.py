"""FP-growth association rules on trip attributes (Spark MLlib).

Each trip becomes a transaction of categorical items::

    period=am_peak  day=workday  weather=dry  origin=transit hub  dest=office  duration=5-10 min

Rules are mined on the learn split and then re-scored on the test split, so only
patterns that persist out of sample are worth reporting. They complement H2 (period
-> destination type) and H3 (weather -> trip attributes) with an assumption-light,
data-driven view.
"""

from __future__ import annotations

import logging
from typing import Any

import pandas as pd

from youbike_patterns.analysis.spark import read_parquet as read_spark_parquet
from youbike_patterns.analysis.station_types import UNCLASSIFIED
from youbike_patterns.config import Config
from youbike_patterns.io import read_parquet, write_csv, write_json
from youbike_patterns.layout import DataLayout

logger = logging.getLogger(__name__)

# (exclusive upper bound in seconds, label); anything longer is DURATION_LONG.
DURATION_BANDS = ((300, "<5 min"), (600, "5-10 min"), (1200, "10-20 min"))
DURATION_LONG = ">=20 min"


def build_transactions(spark: Any, config: Config, split: str) -> Any:
    """Spark DataFrame with one ``items`` array per trip of ``split``."""
    from pyspark.sql import functions as F

    layout = DataLayout(config.paths)
    types = read_parquet(layout.station_types, columns=["station_id", "type_label"])
    type_df = spark.createDataFrame(types)
    trips = read_spark_parquet(
        spark,
        layout.trips,
        ["origin_id", "dest_id", "period", "day_type", "is_rainy", "is_dry", "duration_s"],
        equals={"split": split},
    )
    origin_types = type_df.select(
        F.col("station_id").alias("origin_id"), F.col("type_label").alias("origin_type")
    )
    dest_types = type_df.select(
        F.col("station_id").alias("dest_id"), F.col("type_label").alias("dest_type")
    )
    trips = trips.join(F.broadcast(origin_types), "origin_id", "left").join(
        F.broadcast(dest_types), "dest_id", "left"
    )

    (first_bound, first_label), *other_bands = DURATION_BANDS
    duration = F.when(F.col("duration_s") < first_bound, first_label)
    for bound, label in other_bands:
        duration = duration.when(F.col("duration_s") < bound, label)
    duration = duration.otherwise(DURATION_LONG)
    weather = F.when(F.col("is_rainy"), "rain").when(F.col("is_dry"), "dry").otherwise("damp")
    items = F.array(
        F.concat(F.lit("period="), F.col("period")),
        F.concat(F.lit("day="), F.col("day_type")),
        F.concat(F.lit("weather="), weather),
        F.concat(F.lit("origin="), F.coalesce(F.col("origin_type"), F.lit(UNCLASSIFIED))),
        F.concat(F.lit("dest="), F.coalesce(F.col("dest_type"), F.lit(UNCLASSIFIED))),
        F.concat(F.lit("duration="), duration),
    )
    return trips.select(items.alias("items"))


def frequent_itemsets(spark: Any, config: Config, split: str) -> tuple[Any, int]:
    from pyspark.ml.fpm import FPGrowth

    transactions = build_transactions(spark, config, split).cache()
    total = transactions.count()
    settings = config.fpgrowth
    model = FPGrowth(
        itemsCol="items", minSupport=settings.min_support, minConfidence=settings.min_confidence
    ).fit(transactions)
    return model, total


def score_rules(rules: pd.DataFrame, itemsets: dict[frozenset, int], total: int) -> pd.DataFrame:
    """Recompute support, confidence and lift of ``rules`` from another split's itemsets.

    Rules whose itemsets fall below the minimum support there get NaN.
    """
    support, confidence, lift = [], [], []
    for antecedent, consequent in zip(rules["antecedent"], rules["consequent"], strict=True):
        a, c = frozenset(antecedent), frozenset(consequent)
        joint, ante, cons = itemsets.get(a | c), itemsets.get(a), itemsets.get(c)
        if joint is None or ante is None or cons is None:
            support.append(float("nan"))
            confidence.append(float("nan"))
            lift.append(float("nan"))
            continue
        support.append(joint / total)
        confidence.append(joint / ante)
        lift.append((joint / ante) / (cons / total))
    return pd.DataFrame(
        {"test_support": support, "test_confidence": confidence, "test_lift": lift},
        index=rules.index,
    )


def run_rules(config: Config, spark: Any) -> dict:
    layout = DataLayout(config.paths)
    settings = config.fpgrowth

    learn_model, learn_total = frequent_itemsets(spark, config, "learn")
    rules = learn_model.associationRules.toPandas()
    rules = rules[rules["lift"] >= settings.min_lift].copy()
    learn_sets = learn_model.freqItemsets.toPandas()
    learn_freq = {
        frozenset(items): int(freq)
        for items, freq in zip(learn_sets["items"], learn_sets["freq"], strict=True)
    }
    rules["learn_support"] = [
        learn_freq[frozenset(a) | frozenset(c)] / learn_total
        for a, c in zip(rules["antecedent"], rules["consequent"], strict=True)
    ]
    rules = rules.rename(columns={"confidence": "learn_confidence", "lift": "learn_lift"})

    test_model, test_total = frequent_itemsets(spark, config, "test")
    test_sets = test_model.freqItemsets.toPandas()
    test_freq = {
        frozenset(items): int(freq)
        for items, freq in zip(test_sets["items"], test_sets["freq"], strict=True)
    }
    rules = rules.join(score_rules(rules, test_freq, test_total))
    rules["holds_in_test"] = (rules["test_lift"] >= settings.min_lift) & (
        rules["test_confidence"] >= settings.min_confidence
    )

    table = rules.assign(
        antecedent=rules["antecedent"].map(lambda items: " & ".join(sorted(items))),
        consequent=rules["consequent"].map(lambda items: " & ".join(sorted(items))),
    )[
        [
            "antecedent",
            "consequent",
            "learn_support",
            "learn_confidence",
            "learn_lift",
            "test_support",
            "test_confidence",
            "test_lift",
            "holds_in_test",
        ]
    ].sort_values("learn_lift", ascending=False)
    layout.paths.tables.mkdir(parents=True, exist_ok=True)
    write_csv(table, layout.table("fpgrowth_rules"))

    top = table[table["holds_in_test"]].head(settings.max_rules_reported)
    metrics = {
        "method": "FP-growth (Spark MLlib) on per-trip attribute transactions",
        "parameters": {
            "min_support": settings.min_support,
            "min_confidence": settings.min_confidence,
            "min_lift": settings.min_lift,
        },
        "transactions": {"learn": learn_total, "test": test_total},
        "rules_learned": len(table),
        "rules_holding_in_test": int(table["holds_in_test"].sum()),
        "top_rules": top.to_dict("records"),
    }
    write_json(metrics, layout.metrics("fpgrowth_rules"))
    logger.info(
        "FP-growth: %d rules with lift >= %.2f on learn, %d hold on test",
        len(table),
        settings.min_lift,
        metrics["rules_holding_in_test"],
    )
    return metrics
