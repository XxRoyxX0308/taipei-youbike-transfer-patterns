"""HTTP helpers: a retrying session and hash-while-writing downloads."""

from __future__ import annotations

import hashlib
import logging
from pathlib import Path
from typing import Any

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from youbike_patterns.config import HttpSettings

logger = logging.getLogger(__name__)

_CHUNK_SIZE = 1 << 20


def build_session(settings: HttpSettings) -> requests.Session:
    retry = Retry(
        total=settings.max_retries,
        backoff_factor=settings.backoff_factor,
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=frozenset({"GET", "POST"}),
        raise_on_status=False,
    )
    pool_size = max(10, settings.max_parallel_downloads)
    adapter = HTTPAdapter(max_retries=retry, pool_connections=pool_size, pool_maxsize=pool_size)
    session = requests.Session()
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    session.headers["User-Agent"] = settings.user_agent
    return session


def download_to_file(
    session: requests.Session,
    url: str,
    destination: Path,
    *,
    timeout: float,
    method: str = "GET",
    data: dict[str, Any] | None = None,
) -> tuple[str, int]:
    """Stream ``url`` to ``destination`` atomically.

    The response is written to a ``.part`` file and hashed while streaming; the file
    is renamed into place only after the full body has been received.

    Returns:
        The SHA-256 hex digest and the size of the written file in bytes.
    """
    destination.parent.mkdir(parents=True, exist_ok=True)
    partial = destination.with_name(destination.name + ".part")
    digest = hashlib.sha256()
    size = 0
    with session.request(method, url, data=data, stream=True, timeout=timeout) as response:
        response.raise_for_status()
        with partial.open("wb") as handle:
            for chunk in response.iter_content(chunk_size=_CHUNK_SIZE):
                handle.write(chunk)
                digest.update(chunk)
                size += len(chunk)
    # Content-Length counts encoded bytes; it only matches the decoded body when the
    # response is not compressed.
    encoding = response.headers.get("Content-Encoding", "identity").lower()
    expected = response.headers.get("Content-Length")
    if encoding == "identity" and expected is not None and int(expected) != size:
        partial.unlink(missing_ok=True)
        raise OSError(f"Truncated download from {url}: expected {expected} bytes, got {size}")
    partial.replace(destination)
    logger.debug("Saved %s (%d bytes)", destination, size)
    return digest.hexdigest(), size


def write_bytes_atomic(payload: bytes, destination: Path) -> tuple[str, int]:
    """Write ``payload`` atomically and return its SHA-256 digest and size."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    partial = destination.with_name(destination.name + ".part")
    partial.write_bytes(payload)
    partial.replace(destination)
    return hashlib.sha256(payload).hexdigest(), len(payload)
