from __future__ import annotations

import json
from pathlib import Path

from youbike_patterns.collect.http import write_bytes_atomic
from youbike_patterns.collect.manifest import Manifest, ManifestEntry, sha256_of_file


def _entry(sha256: str, size: int) -> ManifestEntry:
    return ManifestEntry(
        source="trips",
        url="https://example.org/file.csv",
        retrieved_at="2026-01-01T00:00:00Z",
        sha256=sha256,
        size_bytes=size,
        license="Open Government Data License, version 1.0",
        license_url="https://data.gov.tw/license",
        catalogue_url="https://data.gov.tw/dataset/169174",
    )


def test_record_and_reload(tmp_path: Path) -> None:
    data_file = tmp_path / "raw" / "trips" / "file.csv"
    digest, size = write_bytes_atomic(b"a,b\n1,2\n", data_file)
    manifest = Manifest(tmp_path / "manifest.json")
    manifest.record(data_file, _entry(digest, size))

    payload = json.loads((tmp_path / "manifest.json").read_text(encoding="utf-8"))
    assert list(payload["files"]) == ["raw/trips/file.csv"]
    reloaded = Manifest(tmp_path / "manifest.json")
    assert reloaded.get(data_file).sha256 == sha256_of_file(data_file)
    assert reloaded.is_current(data_file)


def test_verify_detects_changes_and_missing_files(tmp_path: Path) -> None:
    manifest = Manifest(tmp_path / "manifest.json")
    kept = tmp_path / "raw" / "kept.csv"
    changed = tmp_path / "raw" / "changed.csv"
    removed = tmp_path / "raw" / "removed.csv"
    for path in (kept, changed, removed):
        manifest.record(path, _entry(*write_bytes_atomic(b"original", path)))
    changed.write_bytes(b"tampered")
    removed.unlink()

    status = {result.path: result.status for result in manifest.verify()}
    assert status == {
        "raw/kept.csv": "ok",
        "raw/changed.csv": "mismatch",
        "raw/removed.csv": "missing",
    }
    assert not manifest.is_current(changed)
