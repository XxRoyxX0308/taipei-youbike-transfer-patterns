"""Provenance manifest for raw files.

Every raw file is recorded with its source, URL, retrieval time (UTC), SHA-256 hash,
size and licence. The manifest is a small JSON file that is committed to Git while the
data files themselves are not, so anyone can re-download the sources and verify that
they obtained byte-identical copies.
"""

from __future__ import annotations

import hashlib
import json
import logging
import threading
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

SCHEMA_VERSION = 1
_CHUNK_SIZE = 1 << 20


def sha256_of_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(_CHUNK_SIZE):
            digest.update(chunk)
    return digest.hexdigest()


def utc_now_iso() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


@dataclass(frozen=True)
class ManifestEntry:
    source: str
    url: str
    retrieved_at: str
    sha256: str
    size_bytes: int
    license: str
    license_url: str
    catalogue_url: str
    request: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class VerificationResult:
    path: str
    status: str  # "ok", "missing" or "mismatch"
    expected_sha256: str
    actual_sha256: str | None


class Manifest:
    """Read, update and verify ``data/manifest.json``.

    ``record`` is thread-safe, so parallel downloads can share one instance.
    """

    def __init__(self, path: Path) -> None:
        self.path = path
        self.base_dir = path.parent
        self._entries: dict[str, ManifestEntry] = {}
        self._lock = threading.Lock()
        if path.exists():
            self._load()

    def _load(self) -> None:
        payload = json.loads(self.path.read_text(encoding="utf-8"))
        if payload.get("schema_version") != SCHEMA_VERSION:
            raise ValueError(
                f"Unsupported manifest schema {payload.get('schema_version')!r} in {self.path}"
            )
        self._entries = {key: ManifestEntry(**value) for key, value in payload["files"].items()}

    def key_for(self, file_path: Path) -> str:
        return file_path.resolve().relative_to(self.base_dir.resolve()).as_posix()

    def get(self, file_path: Path) -> ManifestEntry | None:
        return self._entries.get(self.key_for(file_path))

    def is_current(self, file_path: Path) -> bool:
        """True if the file exists and matches the recorded hash."""
        entry = self.get(file_path)
        return (
            entry is not None and file_path.exists() and sha256_of_file(file_path) == entry.sha256
        )

    def record(self, file_path: Path, entry: ManifestEntry) -> None:
        key = self.key_for(file_path)
        with self._lock:
            previous = self._entries.get(key)
            if previous is not None and previous.sha256 != entry.sha256:
                logger.warning("Content of %s changed since %s", key, previous.retrieved_at)
            self._entries[key] = entry
            self._save_unlocked()

    def entries(self) -> dict[str, ManifestEntry]:
        return dict(self._entries)

    def save(self) -> None:
        with self._lock:
            self._save_unlocked()

    def _save_unlocked(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "schema_version": SCHEMA_VERSION,
            "files": {key: asdict(self._entries[key]) for key in sorted(self._entries)},
        }
        tmp_path = self.path.with_suffix(".json.tmp")
        tmp_path.write_text(
            json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
            newline="\n",
        )
        tmp_path.replace(self.path)

    def verify(self) -> list[VerificationResult]:
        results = []
        for key, entry in sorted(self._entries.items()):
            file_path = self.base_dir / key
            if not file_path.exists():
                results.append(VerificationResult(key, "missing", entry.sha256, None))
                continue
            actual = sha256_of_file(file_path)
            status = "ok" if actual == entry.sha256 else "mismatch"
            results.append(VerificationResult(key, status, entry.sha256, actual))
        return results
