"""Condition validation and hit assembly.

A condition is ``{"sink", "min_severity", "limit"}`` and every one of the three
keys must be present with the documented type; a condition carrying an extra
key or an out of range value is rejected before any state is touched, so a bad
request can never change the counters, the cache or the summary.

The cache holds, per 汇聚点, the full pre-sorted posting tuple straight from
the index; the severity floor is applied at every query and the list is only
then trimmed to the limit, which is the only order that returns the same
entries as a full scan.  On a cache miss one unit is charged per posting
candidate examined; a warm answer is served without touching the meter, so
replaying the same condition costs nothing and returns exactly the same hits.
Cached tuples are immutable and every returned hit is a freshly built dict, so
a caller mutating a result list cannot corrupt later answers.
"""

from __future__ import annotations

from . import Meter
from .ingest import KEY_PATTERN

LEVELS = ("low", "moderate", "high", "severe")
_RANK = {name: position for position, name in enumerate(LEVELS)}
LIMIT_MAX = 50
_SPEC_KEYS = frozenset(("sink", "min_severity", "limit"))
_HIT_KEYS = ("id", "ts", "sink", "severity", "file")


def validate(spec):
    """Return ``(ok, reason)`` for a condition."""
    if not isinstance(spec, dict) or set(spec) != _SPEC_KEYS:
        return False, "bad_spec"
    key = spec["sink"]
    if not isinstance(key, str) or not KEY_PATTERN.match(key):
        return False, "bad_sink"
    severity = spec["min_severity"]
    if not isinstance(severity, str) or severity not in _RANK:
        return False, "bad_severity"
    limit = spec["limit"]
    if isinstance(limit, bool) or not isinstance(limit, int):
        return False, "bad_limit"
    if limit < 1 or limit > LIMIT_MAX:
        return False, "bad_limit"
    return True, ""


def run(index, cache, spec, meter=None):
    """Assemble the hits for an already validated condition."""
    if meter is None:
        meter = Meter()
    key = spec["sink"]
    limit = spec["limit"]
    floor = _RANK[spec["min_severity"]]

    ids = cache.get(key)
    if ids is None:
        # Cache the complete pre-sorted posting, never a floor-filtered view:
        # a later query with a lower floor must still see every record.
        ids = tuple(index["postings"].get(key, ()))
        for _rid in ids:
            meter.charge(1)
        cache.put(key, ids)

    records = index["records"]
    ranks = index["ranks"]
    chosen = [rid for rid in ids if ranks[rid] >= floor][:limit]

    return [
        {field: records[rid][field] for field in _HIT_KEYS}
        for rid in chosen
    ]
