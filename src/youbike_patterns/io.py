"""Small I/O helpers shared by every stage.

Text outputs (CSV, JSON, Markdown) always use LF line endings, so files generated on
Windows and on Linux are byte-identical.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

PARQUET_COMPRESSION = "zstd"


def write_parquet(frame: pd.DataFrame, path: Path) -> None:
    """Write a DataFrame to Parquet atomically (zstd, no pandas index)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    table = pa.Table.from_pandas(frame, preserve_index=False)
    partial = path.with_name(path.name + ".tmp")
    pq.write_table(table, partial, compression=PARQUET_COMPRESSION)
    partial.replace(path)


def read_parquet(path: Path, columns: list[str] | None = None, **kwargs: Any) -> pd.DataFrame:
    """Read a Parquet file or a Hive-partitioned directory."""
    if not path.exists():
        raise FileNotFoundError(f"{path} not found; run the earlier pipeline stages first")
    return pd.read_parquet(path, columns=columns, **kwargs)


def write_text(path: Path, text: str) -> None:
    """Write UTF-8 text with LF line endings."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def write_csv(frame: pd.DataFrame, path: Path) -> None:
    """Write a DataFrame to UTF-8 CSV with LF line endings and no index."""
    path.parent.mkdir(parents=True, exist_ok=True)
    frame.to_csv(path, index=False, encoding="utf-8", lineterminator="\n")


def _json_default(value: Any) -> Any:
    if isinstance(value, np.integer):
        return int(value)
    if isinstance(value, np.floating):
        return None if math.isnan(value) else float(value)
    if isinstance(value, np.bool_):
        return bool(value)
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, pd.Timestamp):
        return value.isoformat()
    if isinstance(value, Path):
        return value.as_posix()
    raise TypeError(f"Object of type {type(value).__name__} is not JSON serialisable")


def _clean_nans(value: Any) -> Any:
    if isinstance(value, float) and math.isnan(value):
        return None
    if isinstance(value, dict):
        return {k: _clean_nans(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [_clean_nans(v) for v in value]
    return value


def write_json(payload: Any, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(_clean_nans(payload), indent=2, ensure_ascii=False, default=_json_default)
    write_text(path, text + "\n")


def read_json(path: Path) -> Any:
    if not path.exists():
        raise FileNotFoundError(f"{path} not found; run the earlier pipeline stages first")
    return json.loads(path.read_text(encoding="utf-8"))
