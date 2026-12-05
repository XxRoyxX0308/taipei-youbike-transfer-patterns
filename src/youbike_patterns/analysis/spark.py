"""Local Spark session factory and Parquet loading.

The project runs Spark in local mode on the CPU. A few environment quirks are handled
here so that every entry point behaves the same:

* ``_JAVA_OPTIONS`` overrides ``spark.driver.memory`` when it sets ``-Xmx``; it is
  removed for the Spark JVM (with a warning) so the configured memory applies.
* Python workers must use the interpreter that runs the pipeline, not whatever
  ``python`` happens to be first on ``PATH``.
* All timestamps in this project are naive local time, so the session uses
  ``TIMESTAMP_NTZ``; no time-zone conversion ever happens between Python and the JVM.
* On Windows, Spark's own Parquet reader needs Hadoop's native ``winutils.exe`` and
  ``hadoop.dll`` (via ``HADOOP_HOME``). Without them, :func:`read_parquet` reads the
  files with pyarrow and hands them to Spark as Arrow batches; the resulting DataFrame
  is identical.
"""

from __future__ import annotations

import logging
import os
import sys
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.dataset as ds

from youbike_patterns.config import SparkSettings

logger = logging.getLogger(__name__)


def _prepare_environment() -> None:
    java_options = os.environ.get("_JAVA_OPTIONS", "")
    if "-Xmx" in java_options:
        logger.warning(
            "Ignoring _JAVA_OPTIONS=%r for Spark: it would override spark.driver.memory",
            java_options,
        )
        os.environ.pop("_JAVA_OPTIONS")
    os.environ.setdefault("PYSPARK_PYTHON", sys.executable)
    os.environ.setdefault("PYSPARK_DRIVER_PYTHON", sys.executable)


def hadoop_native_io_available(
    os_name: str | None = None, environ: Mapping[str, str] | None = None
) -> bool:
    """Whether Spark can use Hadoop's local file system (always, except bare Windows)."""
    if (os_name or os.name) != "nt":
        return True
    home = (environ if environ is not None else os.environ).get("HADOOP_HOME")
    if not home:
        return False
    binaries = Path(home) / "bin"
    return (binaries / "winutils.exe").exists() and (binaries / "hadoop.dll").exists()


@contextmanager
def spark_session(settings: SparkSettings, app_name: str = "youbike-patterns") -> Iterator[Any]:
    """Start a local Spark session and stop it on exit."""
    _prepare_environment()
    from pyspark.sql import SparkSession

    spark = (
        SparkSession.builder.appName(app_name)
        .master(settings.master)
        .config("spark.driver.memory", settings.driver_memory)
        .config("spark.sql.shuffle.partitions", str(settings.shuffle_partitions))
        .config("spark.sql.session.timeZone", "Asia/Taipei")
        .config("spark.sql.timestampType", "TIMESTAMP_NTZ")
        .config("spark.sql.execution.arrow.pyspark.enabled", "true")
        .config("spark.python.worker.faulthandler.enabled", "true")
        .config("spark.ui.enabled", "false")
        .config("spark.ui.showConsoleProgress", "false")
        .getOrCreate()
    )
    spark.sparkContext.setLogLevel(settings.log_level)
    logger.info("Spark %s started (%s)", spark.version, settings.master)
    if not hadoop_native_io_available():
        logger.info("Hadoop native IO not found; Parquet is loaded through pyarrow")
    try:
        yield spark
    finally:
        spark.stop()


def read_parquet(
    spark: Any,
    path: Path,
    columns: Sequence[str],
    equals: dict[str, str] | None = None,
) -> Any:
    """Load a Parquet file or Hive-partitioned directory as a Spark DataFrame.

    Args:
        spark: Active Spark session.
        path: File or directory.
        columns: Columns to load.
        equals: Optional ``column -> value`` equality filters, pushed down to the reader.
    """
    equals = equals or {}
    if hadoop_native_io_available():
        from pyspark.sql import functions as F

        frame = spark.read.parquet(str(path))
        for column, value in equals.items():
            frame = frame.where(F.col(column) == value)
        return frame.select(*columns)

    expression = None
    for column, value in equals.items():
        clause = ds.field(column) == value
        expression = clause if expression is None else expression & clause
    dataset = ds.dataset(path, format="parquet", partitioning="hive")
    table = dataset.to_table(columns=list(columns), filter=expression)
    # Spark's Arrow conversion does not accept dictionary-encoded (categorical) columns.
    schema = pa.schema(
        pa.field(f.name, f.type.value_type) if pa.types.is_dictionary(f.type) else f
        for f in table.schema
    )
    return spark.createDataFrame(table.cast(schema))
