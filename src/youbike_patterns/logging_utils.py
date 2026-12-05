"""Logging setup shared by the CLI and scripts."""

from __future__ import annotations

import logging
import sys

LOG_FORMAT = "%(asctime)s | %(levelname)-7s | %(name)s | %(message)s"
DATE_FORMAT = "%Y-%m-%d %H:%M:%S"


def configure_logging(verbosity: int = 0) -> None:
    """Configure root logging.

    Args:
        verbosity: 0 for INFO, 1 or more for DEBUG, negative for WARNING.
    """
    if verbosity >= 1:
        level = logging.DEBUG
    elif verbosity < 0:
        level = logging.WARNING
    else:
        level = logging.INFO
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(logging.Formatter(LOG_FORMAT, DATE_FORMAT))
    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(level)
    # Third-party libraries are noisy at INFO.
    for name in ("urllib3", "py4j", "matplotlib", "PIL"):
        logging.getLogger(name).setLevel(logging.WARNING)
