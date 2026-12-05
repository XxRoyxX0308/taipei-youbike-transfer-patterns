"""Station-name normalisation and matching.

Trip files identify stations only by their Chinese name, while the station lists carry
IDs and coordinates. The two disagree in small ways:

* station-list names carry a ``YouBike2.0_`` prefix;
* full-width and half-width punctuation are mixed (``（`` vs ``(``);
* ``臺`` and ``台`` are used interchangeably, as are ``-`` and ``_``;
* rare characters were lost as ``?`` in the trip files (e.g. ``糖?文化園區``);
* stations were renamed, added or removed between 2023 and the station-list snapshot.

Matching runs in order: curated alias table, exact match on a normalised key, a
wildcard match where ``?`` stands for one lost character, fuzzy matching above a
similarity cutoff (never across different house or lane numbers), then "unmatched".
"""

from __future__ import annotations

import csv
import difflib
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

STATION_PREFIX = "YouBike2.0_"
_WHITESPACE = re.compile(r"\s+")
_KEY_TRANSLATION = str.maketrans({"臺": "台", "－": "-", "—": "-", "_": "-", "‧": "·", "・": "·"})
_DIGITS = re.compile(r"\d+")
LOST_CHARACTER = "?"

MATCH_EXACT = "exact"
MATCH_ALIAS = "alias"
MATCH_WILDCARD = "wildcard"
MATCH_FUZZY = "fuzzy"
MATCH_NONE = "unmatched"


def display_name(raw: str) -> str:
    """Human-readable canonical name: prefix removed, NFKC-normalised, trimmed."""
    name = unicodedata.normalize("NFKC", raw).strip()
    if name.startswith(STATION_PREFIX):
        name = name[len(STATION_PREFIX) :]
    return _WHITESPACE.sub(" ", name).strip()


def match_key(raw: str) -> str:
    """Aggressive normalisation used only for comparing names."""
    name = display_name(raw).translate(_KEY_TRANSLATION)
    return _WHITESPACE.sub("", name).lower()


@dataclass(frozen=True)
class StationMatch:
    raw_name: str
    station_id: str | None
    method: str
    score: float
    candidate_name: str | None = None
    ambiguous: bool = False


def load_aliases(path: Path) -> dict[str, str]:
    """Read ``raw_name,station_id[,note]`` overrides; a missing file means no aliases."""
    if not path.exists():
        return {}
    with path.open(encoding="utf-8", newline="") as handle:
        rows = [row for row in csv.DictReader(handle) if row.get("raw_name")]
    return {match_key(row["raw_name"]): row["station_id"].strip() for row in rows}


class StationMatcher:
    """Map raw station names from trip files to station IDs.

    Args:
        stations: Table with ``station_id``, ``name`` and ``city`` columns.
        aliases: Normalised-key -> station-ID overrides.
        fuzzy_cutoff: Minimum ``difflib`` similarity ratio for a fuzzy match.
        preferred_city: When a name exists in several cities, prefer this one.
    """

    def __init__(
        self,
        stations: pd.DataFrame,
        aliases: dict[str, str] | None = None,
        fuzzy_cutoff: float = 0.9,
        preferred_city: str = "Taipei City",
    ) -> None:
        self.fuzzy_cutoff = fuzzy_cutoff
        self.aliases = aliases or {}
        self._names = dict(zip(stations["station_id"], stations["name"], strict=True))
        ranked = stations.assign(
            _rank=(stations["city"] != preferred_city).astype(int)
        ).sort_values(["_rank", "station_id"])
        self._by_key: dict[str, list[str]] = {}
        for station_id, name in zip(ranked["station_id"], ranked["name"], strict=True):
            self._by_key.setdefault(match_key(name), []).append(station_id)
        self._keys = list(self._by_key)
        unknown = set(self.aliases.values()) - set(self._names)
        if unknown:
            raise ValueError(f"Station aliases point to unknown station IDs: {sorted(unknown)}")

    def match(self, raw_name: str) -> StationMatch:
        key = match_key(raw_name)
        if key in self.aliases:
            station_id = self.aliases[key]
            return StationMatch(raw_name, station_id, MATCH_ALIAS, 1.0, self._names[station_id])
        if key in self._by_key:
            ids = self._by_key[key]
            return StationMatch(
                raw_name, ids[0], MATCH_EXACT, 1.0, self._names[ids[0]], ambiguous=len(ids) > 1
            )
        if LOST_CHARACTER in key:
            pattern = re.compile(".".join(re.escape(part) for part in key.split(LOST_CHARACTER)))
            hits = [candidate for candidate in self._keys if pattern.fullmatch(candidate)]
            if len(hits) == 1:
                ids = self._by_key[hits[0]]
                return StationMatch(
                    raw_name, ids[0], MATCH_WILDCARD, 1.0, self._names[ids[0]], len(ids) > 1
                )
        for candidate in difflib.get_close_matches(key, self._keys, n=3, cutoff=self.fuzzy_cutoff):
            # Lane and house numbers identify different stations on the same road.
            if _DIGITS.findall(candidate) != _DIGITS.findall(key):
                continue
            score = difflib.SequenceMatcher(None, key, candidate).ratio()
            ids = self._by_key[candidate]
            return StationMatch(
                raw_name, ids[0], MATCH_FUZZY, round(score, 4), self._names[ids[0]], len(ids) > 1
            )
        return StationMatch(raw_name, None, MATCH_NONE, 0.0)

    def match_many(self, raw_names: pd.Series) -> pd.DataFrame:
        """Match unique names; returns one row per distinct raw name."""
        matches = [self.match(name) for name in pd.unique(raw_names.dropna())]
        return pd.DataFrame(
            matches,
            columns=["raw_name", "station_id", "method", "score", "candidate_name", "ambiguous"],
        )
