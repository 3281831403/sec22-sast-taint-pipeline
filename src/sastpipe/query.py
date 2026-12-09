"""Condition validation and hit assembly.

A condition is ``{"sink", "min_severity", "limit"}``.  Validation is strict
because a malformed condition must never reach assembly: the 汇聚点 has to be a
non-empty string that also matches the intake grammar, the severity floor a
documented level name, and the limit an integer (never a bool) inside the
documented range.  Unknown keys are rejected too, so a typo cannot silently
change the answer.

Assembly looks only at the postings for the requested 汇聚点, ranks the
candidates newest first and trims to the limit after the severity floor has
narrowed the set, so the floor never discards a candidate the caller would
have received and the limit always bounds the final page.  Ids are the record
positions, which makes the ordering stable.
"""

from __future__ import annotations

import re

from . import Meter

LEVELS = ("low", "moderate", "high", "severe")
RANK = {name: position for position, name in enumerate(LEVELS)}

LIMIT_MAX = 50
FIELDS = ("sink", "min_severity", "limit")

_KEY = re.compile(r"[a-z][a-z0-9_]{2,24}\Z")


def validate(spec):
    """Return ``(ok, reason)`` for a condition."""
    if not isinstance(spec, dict):
        return False, "bad_spec"
    if set(spec) != set(FIELDS):
        return False, "bad_fields"
    key = spec["sink"]
    if not isinstance(key, str) or not _KEY.match(key):
        return False, "bad_sink"
    severity = spec["min_severity"]
    if not isinstance(severity, str) or severity.lower() not in RANK:
        return False, "bad_severity"
    limit = spec["limit"]
    if isinstance(limit, bool) or not isinstance(limit, int):
        return False, "bad_limit"
    if limit < 1 or limit > LIMIT_MAX:
        return False, "bad_limit"
    return True, ""


def _rank(hit):
    return RANK.get(hit["severity"], -1)


def _hit(record):
    return {
        "id": record["id"],
        "ts": record["ts"],
        "sink": record["sink"],
        "severity": record["severity"],
        "file": record["file"],
    }


def run(index, cache, spec, meter=None):
    """Assemble the hits for an already validated condition."""
    meter = meter if meter is not None else Meter()
    key = spec["sink"]
    limit = spec["limit"]
    floor = RANK.get(spec["min_severity"], -1)
    cache_key = (key, floor, limit)
    hits = cache.get(cache_key)
    if hits is None:
        records = index["records"]
        candidates = [
            _hit(records[position]) for position in index["postings"].get(key, ())
        ]
        meter.charge(len(candidates))
        candidates.sort(key=lambda item: (-item["ts"], item["id"]))
        hits = [item for item in candidates if _rank(item) >= floor][:limit]
        cache.put(cache_key, hits)
    return [dict(item) for item in hits]
