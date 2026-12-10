"""Run summary.

The summary is the only thing most operators look at, so it stays small and
flat: intake counters, request counters, cache counters, the distinct 汇聚点
seen and the busiest 文件 (at most three, ties broken by name).  It carries no
wall clock or other run-specific value, which makes the rendered text for two
builds of the same batch byte-for-byte identical.
"""

from __future__ import annotations

import json


def build(state):
    """Collect the counters for a run."""
    stats = state["stats"]
    cache = state["cache"]
    index = state["index"]
    records = index["records"]

    file_counts = {}
    for record in records:
        name = record["file"]
        file_counts[name] = file_counts.get(name, 0) + 1
    top_files = sorted(file_counts, key=lambda name: (-file_counts[name], name))[:3]

    cache_stats = cache.stats()
    return {
        "accepted": int(stats.get("accepted", 0)),
        "rejected": int(stats.get("rejected", 0)),
        "reject_reasons": dict(sorted(stats.get("reject_reasons", {}).items())),
        "records": int(stats.get("accepted", 0)),
        "sinks": len(index["postings"]),
        "requests": int(stats.get("requests", 0)),
        "hits": int(stats.get("hits", 0)),
        "cache_hits": int(cache_stats["hits"]),
        "cache_misses": int(cache_stats["misses"]),
        "top_files": top_files,
        "version": "1",
    }


def render(report):
    """Render a summary as deterministic text."""
    return json.dumps(report, sort_keys=True, ensure_ascii=False)
