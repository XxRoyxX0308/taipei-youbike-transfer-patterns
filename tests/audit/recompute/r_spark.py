"""Independent check of the Spark MapReduce step (audit agent E).

Does NOT import youbike_patterns. Input is the frozen copy of run 1's processed trips
(``RUN1/trips/month=*/part-0.parquet``). The four count tables are recomputed two ways
(a Spark DataFrame ``groupBy``, no RDD and no Python UDF; and a pandas ``groupby``) and
compared row by row with the pipeline's RDD output (``RUN1/counts/*.parquet``).
A small RDD job of our own (one month) records whether Python workers survive here.
Writes audit/recomputed/r_spark.json.

    .venv/Scripts/python tests/audit/recompute/r_spark.py [--force]

``load(force=False)`` returns the JSON dict (recomputed only if missing or forced).
"""

from __future__ import annotations

import gc
import json
import os
import re
import shutil
import subprocess
import sys
import time
import traceback
from datetime import datetime
from pathlib import Path

import pandas as pd
import pyarrow as pa
import pyarrow.dataset as ds
import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "audit" / "recomputed" / "r_spark.json"
LOG = ROOT / "audit" / "logs" / "step2_analyze_run1.log"
TMP = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "Temp" / "claude"
RUN1 = TMP / "run1" / "processed"
SPARK_DIR = TMP / "spark_e"
COLS = ["rent_hour", "return_hour", "origin_id", "dest_id", "split", "day_type", "period"]
CAT = ["origin_id", "dest_id", "split", "day_type", "period"]
MINI_MONTH = "2023-01"

KEYS = {
    "hourly_rentals": ["hour_start"],
    "station_hour": ["station_id", "hour_start"],
    "od_pairs": ["split", "day_type", "period", "origin_id", "dest_id"],
    "daily_destinations": ["date", "period", "dest_id"],
}
VALUES = {
    "hourly_rentals": ["rentals"],
    "station_hour": ["departures", "arrivals"],
    "od_pairs": ["trips"],
    "daily_destinations": ["trips"],
}


# --------------------------------------------------------------------------- helpers
def _canon(df: pd.DataFrame, name: str) -> pd.DataFrame:
    """Plain dtypes so frames from three engines merge exactly."""
    df = df[KEYS[name] + VALUES[name]].copy()
    for c in KEYS[name]:
        if c in ("hour_start", "date"):
            df[c] = pd.to_datetime(df[c]).astype("datetime64[us]")
        else:
            df[c] = df[c].astype(object).where(df[c].notna(), None)
    for c in VALUES[name]:
        df[c] = df[c].astype("int64")
    return df


def compare(a: pd.DataFrame, b: pd.DataFrame, name: str) -> dict:
    keys, vals = KEYS[name], VALUES[name]
    a, b = _canon(a, name), _canon(b, name)
    out = {
        "rows_a": len(a),
        "rows_b": len(b),
        "dup_keys_a": int(a.duplicated(keys).sum()),
        "dup_keys_b": int(b.duplicated(keys).sum()),
        "null_keys_a": int(a[keys].isna().any(axis=1).sum()),
        "null_keys_b": int(b[keys].isna().any(axis=1).sum()),
    }
    # fillna sentinel so null key parts (if any) still join exactly
    for f in (a, b):
        for c in keys:
            if f[c].dtype == object:
                f[c] = f[c].fillna("<NULL>")
    m = a.merge(b, on=keys, how="outer", suffixes=("_a", "_b"), indicator=True)
    only_a = int((m["_merge"] == "left_only").sum())
    only_b = int((m["_merge"] == "right_only").sum())
    both = m[m["_merge"] == "both"]
    diff = pd.Series(False, index=both.index)
    for v in vals:
        diff |= both[f"{v}_a"] != both[f"{v}_b"]
    out.update(
        only_in_a=only_a,
        only_in_b=only_b,
        value_mismatch=int(diff.sum()),
        mismatched_keys=only_a + only_b + int(diff.sum()),
        sums_a={v: int(a[v].sum()) for v in vals},
        sums_b={v: int(b[v].sum()) for v in vals},
    )
    if out["mismatched_keys"]:
        ex = m[(m["_merge"] != "both")].head(3)
        ex = pd.concat([ex, both[diff].head(3)])
        out["examples"] = ex.astype(str).to_dict("records")
    return out


def read_pipeline_counts() -> dict[str, pd.DataFrame]:
    return {n: pd.read_parquet(RUN1 / "counts" / f"{n}.parquet") for n in KEYS}


def hours_grid() -> pd.DataFrame:
    return pd.read_parquet(RUN1 / "hours.parquet", columns=["hour_start"])


def fill_hours(hourly: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Replicate the pipeline's right join to the 8760-hour grid with 0 fill."""
    grid = hours_grid().astype({"hour_start": "datetime64[us]"})
    hourly = hourly.astype({"hour_start": "datetime64[us]"})
    outside = hourly[~hourly["hour_start"].isin(grid["hour_start"])]
    full = grid.merge(hourly, on="hour_start", how="left").fillna({"rentals": 0})
    info = {
        "grid_hours": len(grid),
        "hours_with_rentals": len(hourly),
        "zero_filled_hours": int(len(grid) - grid["hour_start"].isin(hourly["hour_start"]).sum()),
        "rent_hours_outside_grid": len(outside),
        "rentals_outside_grid": int(outside["rentals"].sum()),
    }
    return full, info


# --------------------------------------------------------------------------- pandas
def pandas_counts() -> tuple[dict[str, pd.DataFrame], dict]:
    t0 = time.perf_counter()
    table = ds.dataset(RUN1 / "trips", format="parquet", partitioning="hive").to_table(columns=COLS)
    df = table.to_pandas()  # dictionary columns -> categorical
    del table
    for c in ["origin_id", "dest_id"]:
        df[c] = df[c].astype("category")
    t_load = time.perf_counter() - t0
    gb = {"observed": True, "dropna": False, "sort": False}
    res: dict[str, pd.DataFrame] = {}
    meta = {
        "trips": len(df),
        "null_origin": int(df["origin_id"].isna().sum()),
        "null_dest": int(df["dest_id"].isna().sum()),
        "null_rent_hour": int(df["rent_hour"].isna().sum()),
        "null_return_hour": int(df["return_hour"].isna().sum()),
        "null_split_daytype_period": int(
            df[["split", "day_type", "period"]].isna().any(axis=1).sum()
        ),
    }

    res["hourly_rentals"] = (
        df.groupby("rent_hour", **gb)
        .size()
        .rename("rentals")
        .reset_index()
        .rename(columns={"rent_hour": "hour_start"})
    )

    o = df[df["origin_id"].notna()]
    dep = o.groupby(["origin_id", "rent_hour"], **gb).size().rename("departures")
    dep.index.names = ["station_id", "hour_start"]
    d = df[df["dest_id"].notna()]
    arr = d.groupby(["dest_id", "return_hour"], **gb).size().rename("arrivals")
    arr.index.names = ["station_id", "hour_start"]
    del o
    dep = dep.reset_index()
    arr = arr.reset_index()
    for f in (dep, arr):
        f["station_id"] = f["station_id"].astype(str)
    sh = dep.merge(arr, on=["station_id", "hour_start"], how="outer").fillna(
        {"departures": 0, "arrivals": 0}
    )
    res["station_hour"] = sh
    del dep, arr, sh

    od = df[df["origin_id"].notna() & df["dest_id"].notna()]
    res["od_pairs"] = od.groupby(KEYS["od_pairs"], **gb).size().rename("trips").reset_index()
    del od

    d = d.assign(date=d["rent_hour"].dt.normalize())
    res["daily_destinations"] = (
        d.groupby(["date", "period", "dest_id"], **gb).size().rename("trips").reset_index()
    )
    del d, df
    gc.collect()
    meta["load_s"] = round(t_load, 1)
    meta["total_s"] = round(time.perf_counter() - t0, 1)
    return res, meta


# --------------------------------------------------------------------------- spark
def start_spark():
    os.environ.pop("_JAVA_OPTIONS", None)
    os.environ["PYSPARK_PYTHON"] = sys.executable
    os.environ["PYSPARK_DRIVER_PYTHON"] = sys.executable
    SPARK_DIR.mkdir(parents=True, exist_ok=True)
    from pyspark.sql import SparkSession

    spark = (
        SparkSession.builder.appName("audit-e")
        .master("local[8]")
        .config("spark.driver.memory", "4g")
        .config("spark.local.dir", str(SPARK_DIR))
        .config("spark.sql.shuffle.partitions", "16")
        .config("spark.sql.timestampType", "TIMESTAMP_NTZ")
        .config("spark.sql.session.timeZone", "Asia/Taipei")
        .config("spark.sql.execution.arrow.pyspark.enabled", "true")
        .config("spark.python.worker.faulthandler.enabled", "true")
        .config("spark.ui.enabled", "false")
        .config("spark.ui.showConsoleProgress", "false")
        .getOrCreate()
    )
    spark.sparkContext.setLogLevel("ERROR")
    return spark


def spark_trips(spark, month: str | None = None):
    """Spark DataFrame of the trips. Spark's own Parquet reader first; on failure
    (no winutils on Windows) fall back to pyarrow -> Arrow batches."""
    path = RUN1 / "trips" / (f"month={month}" if month else "")
    try:
        sdf = spark.read.parquet(str(path)).select(*COLS)
        sdf.limit(1).collect()
        return sdf, "spark.read.parquet"
    except Exception as exc:
        reason = type(exc).__name__
    table = ds.dataset(path, format="parquet", partitioning="hive").to_table(columns=COLS)
    schema = pa.schema(
        pa.field(f.name, f.type.value_type) if pa.types.is_dictionary(f.type) else f
        for f in table.schema
    )
    return spark.createDataFrame(table.cast(schema)), f"pyarrow fallback ({reason})"


def df_counts(spark) -> tuple[dict[str, pd.DataFrame], dict]:
    from pyspark.sql import functions as F

    t0 = time.perf_counter()
    trips, reader = spark_trips(spark)
    trips = trips.cache()
    n = trips.count()
    t_load = time.perf_counter() - t0

    hourly = trips.groupBy(F.col("rent_hour").alias("hour_start")).agg(
        F.count(F.lit(1)).alias("rentals")
    )
    dep = trips.where(F.col("origin_id").isNotNull()).select(
        F.col("origin_id").alias("station_id"),
        F.col("rent_hour").alias("hour_start"),
        F.lit(1).alias("d"),
        F.lit(0).alias("a"),
    )
    arr = trips.where(F.col("dest_id").isNotNull()).select(
        F.col("dest_id").alias("station_id"),
        F.col("return_hour").alias("hour_start"),
        F.lit(0).alias("d"),
        F.lit(1).alias("a"),
    )
    sh = (
        dep.unionByName(arr)
        .groupBy("station_id", "hour_start")
        .agg(F.sum("d").alias("departures"), F.sum("a").alias("arrivals"))
    )
    od = (
        trips.where(F.col("origin_id").isNotNull() & F.col("dest_id").isNotNull())
        .groupBy(*KEYS["od_pairs"])
        .agg(F.count(F.lit(1)).alias("trips"))
    )
    daily = (
        trips.where(F.col("dest_id").isNotNull())
        .groupBy(F.to_date("rent_hour").alias("date"), "period", "dest_id")
        .agg(F.count(F.lit(1)).alias("trips"))
    )
    res, per = {}, {}
    for name, sdf in [
        ("hourly_rentals", hourly),
        ("station_hour", sh),
        ("od_pairs", od),
        ("daily_destinations", daily),
    ]:
        t = time.perf_counter()
        res[name] = sdf.toPandas()
        per[name] = round(time.perf_counter() - t, 1)
    trips.unpersist()
    return res, {
        "trips": n,
        "reader": reader,
        "load_and_cache_s": round(t_load, 1),
        "per_aggregate_s": per,
        "total_s": round(time.perf_counter() - t0, 1),
    }


# --------------------------------------------------------------------------- mini RDD
def map_origin_hour_daytype(row):
    if row.origin_id is not None:
        yield (row.origin_id, row.rent_hour.hour, row.day_type), 1


def add(a, b):
    return a + b


def mini_rdd(spark) -> dict:
    from pyspark.sql import functions as F

    out: dict = {"month": MINI_MONTH}
    sdf, reader = spark_trips(spark, MINI_MONTH)
    out["reader"] = reader
    keys = ["origin_id", "hour", "day_type"]
    # RDD (Python workers)
    t = time.perf_counter()
    try:
        pairs = sdf.rdd.flatMap(map_origin_hour_daytype).reduceByKey(add).collect()
        out["rdd_ok"] = True
        out["rdd_error"] = None
        rdd = pd.DataFrame([(*k, v) for k, v in pairs], columns=[*keys, "trips"])
    except Exception as exc:
        out["rdd_ok"] = False
        msg = "".join(traceback.format_exception_only(type(exc), exc))
        out["rdd_error"] = msg[:2000]
        out["python_worker_crash"] = bool(re.search(r"Python worker", msg))
        rdd = None
    out["rdd_s"] = round(time.perf_counter() - t, 1)
    out.setdefault("python_worker_crash", False)
    # DataFrame
    t = time.perf_counter()
    dfr = (
        sdf.where(F.col("origin_id").isNotNull())
        .groupBy("origin_id", F.hour("rent_hour").alias("hour"), "day_type")
        .agg(F.count(F.lit(1)).alias("trips"))
        .toPandas()
    )
    out["df_s"] = round(time.perf_counter() - t, 1)
    # pandas
    t = time.perf_counter()
    p = pq.read_table(
        next((RUN1 / "trips" / f"month={MINI_MONTH}").glob("*.parquet")), columns=COLS
    ).to_pandas()
    p = p[p["origin_id"].notna()]
    pdr = (
        p.assign(hour=p["rent_hour"].dt.hour, day_type=p["day_type"].astype(str))
        .groupby(keys, dropna=False, sort=False)
        .size()
        .rename("trips")
        .reset_index()
    )
    out["pandas_s"] = round(time.perf_counter() - t, 1)
    out["trips_in_month"] = int(len(p))

    def norm(f):
        f = f[[*keys, "trips"]].copy()
        f["origin_id"] = f["origin_id"].astype(str)
        f["day_type"] = f["day_type"].astype(str)
        f["hour"] = f["hour"].astype("int64")
        f["trips"] = f["trips"].astype("int64")
        return f

    def cmp(a, b):
        m = norm(a).merge(norm(b), on=keys, how="outer", indicator=True, suffixes=("_a", "_b"))
        both = m["_merge"] == "both"
        return {
            "rows_a": len(a),
            "rows_b": len(b),
            "mismatched_keys": int(
                (~both).sum() + (m.loc[both, "trips_a"] != m.loc[both, "trips_b"]).sum()
            ),
        }

    out["df_vs_pandas"] = cmp(dfr, pdr)
    if rdd is not None:
        out["rdd_vs_df"] = cmp(rdd, dfr)
        out["rdd_vs_pandas"] = cmp(rdd, pdr)
    return out


# --------------------------------------------------------------------------- log timing
def pipeline_timing() -> dict:
    out: dict = {"log": str(LOG.relative_to(ROOT))}
    if not LOG.exists():
        return out
    pat = re.compile(
        r"^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d) \| INFO\s+\| youbike_patterns\.analysis\.mapreduce \| (\w+)"
    )
    stamps: dict[str, str] = {}
    psutil = 0
    for line in LOG.read_text(encoding="utf-8", errors="replace").splitlines():
        if "Please install psutil" in line:
            psutil += 1
        m = pat.match(line)
        if m:
            stamps.setdefault(m.group(2), m.group(1))
    fmt = "%Y-%m-%d %H:%M:%S"
    out["stamps"] = stamps
    out["psutil_spill_warnings"] = psutil
    if "MapReduce" in stamps and "hourly_rentals" in stamps:
        a = datetime.strptime(stamps["MapReduce"], fmt)
        b = datetime.strptime(stamps["hourly_rentals"], fmt)
        out["rdd_job_s"] = (b - a).total_seconds()
    if "MapReduce" in stamps and "daily_destinations" in stamps:
        out["rdd_job_plus_writes_s"] = (
            datetime.strptime(stamps["daily_destinations"], fmt)
            - datetime.strptime(stamps["MapReduce"], fmt)
        ).total_seconds()
    return out


def versions() -> dict:
    import pyspark

    try:
        jv = subprocess.run(
            ["java", "-version"], capture_output=True, text=True, timeout=60
        ).stderr.strip()
    except Exception as exc:
        jv = f"error: {exc}"
    return {
        "pyspark": pyspark.__version__,
        "pandas": pd.__version__,
        "pyarrow": pa.__version__,
        "python": sys.version.split()[0],
        "java": jv,
        "os": sys.platform,
    }


# --------------------------------------------------------------------------- main
def compute() -> dict:
    result: dict = {
        "input": str(RUN1),
        "versions": versions(),
        "pipeline_rdd_timing": pipeline_timing(),
    }
    pipe = read_pipeline_counts()

    pdres, result["pandas_meta"] = pandas_counts()
    pdres["hourly_rentals"], result["pandas_hour_fill"] = fill_hours(pdres["hourly_rentals"])

    spark = start_spark()
    try:
        result["spark_version"] = spark.version
        dfres, result["df_meta"] = df_counts(spark)
        dfres["hourly_rentals"], result["df_hour_fill"] = fill_hours(dfres["hourly_rentals"])
        try:
            result["mini_rdd"] = mini_rdd(spark)
        except Exception as exc:
            result["mini_rdd"] = {
                "error": "".join(traceback.format_exception_only(type(exc), exc))[:2000]
            }
    finally:
        spark.stop()
        shutil.rmtree(SPARK_DIR, ignore_errors=True)

    result["comparisons"] = {}
    for name in KEYS:
        result["comparisons"][name] = {
            "rdd_vs_df": compare(pipe[name], dfres[name], name),
            "rdd_vs_pandas": compare(pipe[name], pdres[name], name),
            "df_vs_pandas": compare(dfres[name], pdres[name], name),
        }
    return result


def load(force: bool = False) -> dict:
    if OUT.exists() and not force:
        return json.loads(OUT.read_text(encoding="utf-8"))
    res = compute()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(res, indent=2, default=str), encoding="utf-8")
    return res


if __name__ == "__main__":
    r = load(force="--force" in sys.argv)
    for name, c in r["comparisons"].items():
        print(name, {k: (v["rows_a"], v["rows_b"], v["mismatched_keys"]) for k, v in c.items()})
    print("mini_rdd", {k: v for k, v in r["mini_rdd"].items() if k != "rdd_error"})
    print("timing", r["pipeline_rdd_timing"].get("rdd_job_s"), r["df_meta"], r["pandas_meta"])
