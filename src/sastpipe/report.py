"""Run summary.

The summary is the only thing most operators look at, so it stays small, flat
and clock free: eleven fields that are a pure function of the batch and the
requests answered so far.  Because nothing here reads the wall clock, rebuilding
the same batch renders byte-identical text.
"""

from __future__ import annotations

import json

FIELDS = (
    "accepted",
    "rejected",
    "reject_reasons",
    "records",
    "sinks",
    "requests",
    "hits",
    "cache_hits",
    "cache_misses",
    "top_files",
    "version",
)

VERSION = "1"
TOP_FILES = 3


def _top_files(records, count=TOP_FILES):
    counts = {}
    for record in records:
        name = record["file"]
        counts[name] = counts.get(name, 0) + 1
    ordered = sorted(counts, key=lambda name: (-counts[name], name))
    return ordered[:count]


def build(state):
    """Collect the counters for a run."""
    stats = state["stats"]
    records = state["records"]
    cache_stats = state["cache"].stats()
    accepted = int(stats.get("accepted", 0))
    rejected = int(stats.get("rejected", 0))
    return {
        "accepted": accepted,
        "rejected": rejected,
        "reject_reasons": dict(stats.get("reject_reasons", {})),
        "records": accepted,
        "sinks": len(state["index"]["postings"]),
        "requests": int(stats.get("requests", 0)),
        "hits": int(stats.get("hits", 0)),
        "cache_hits": int(cache_stats["hits"]),
        "cache_misses": int(cache_stats["misses"]),
        "top_files": _top_files(records),
        "version": VERSION,
    }


def render(report):
    """Render a summary as text."""
    return json.dumps(report, indent=1, sort_keys=True, ensure_ascii=False)
