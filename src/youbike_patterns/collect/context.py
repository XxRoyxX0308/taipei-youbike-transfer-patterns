"""Shared state passed to every collector."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import requests

from youbike_patterns.collect.http import download_to_file, write_bytes_atomic
from youbike_patterns.collect.manifest import Manifest, ManifestEntry, utc_now_iso
from youbike_patterns.config import Config, SourceInfo
from youbike_patterns.layout import DataLayout

logger = logging.getLogger(__name__)


@dataclass
class CollectContext:
    config: Config
    layout: DataLayout
    session: requests.Session
    manifest: Manifest
    force: bool = False

    def should_skip(self, destination: Path) -> bool:
        """Skip files that are already on disk and match their recorded hash."""
        if self.force:
            return False
        if self.manifest.is_current(destination):
            logger.info("Up to date: %s", self.manifest.key_for(destination))
            return True
        return False

    def fetch(
        self,
        source: SourceInfo,
        url: str,
        destination: Path,
        *,
        method: str = "GET",
        data: dict[str, Any] | None = None,
    ) -> None:
        """Download ``url`` to ``destination`` and record it in the manifest."""
        logger.info("Downloading %s -> %s", url, self.manifest.key_for(destination))
        sha256, size = download_to_file(
            self.session,
            url,
            destination,
            timeout=self.config.http.timeout_seconds,
            method=method,
            data=data,
        )
        self._record(source, url, destination, sha256, size, data or {})

    def store(
        self,
        source: SourceInfo,
        url: str,
        payload: bytes,
        destination: Path,
        request: dict[str, Any] | None = None,
    ) -> None:
        """Write an already-assembled payload (e.g. merged API pages) and record it."""
        sha256, size = write_bytes_atomic(payload, destination)
        self._record(source, url, destination, sha256, size, request or {})

    def _record(
        self,
        source: SourceInfo,
        url: str,
        destination: Path,
        sha256: str,
        size: int,
        request: dict[str, Any],
    ) -> None:
        self.manifest.record(
            destination,
            ManifestEntry(
                source=source.key,
                url=url,
                retrieved_at=utc_now_iso(),
                sha256=sha256,
                size_bytes=size,
                license=source.license,
                license_url=source.license_url,
                catalogue_url=source.catalogue_url,
                request=request,
            ),
        )
