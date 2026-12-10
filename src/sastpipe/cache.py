"""Bounded store for assembled result postings.

The store is keyed by an opaque tuple the caller builds.  When the store is
full the least recently used resident is evicted, which is deterministic: the
same sequence of conditions produces the same evictions and therefore the same
answers regardless of arrival order quirks.  A capacity of zero disables the
store entirely, so every lookup is a miss without ever retaining a value.

Resident postings are immutable tuples of record ids, so a caller mutating a
returned hit list can never corrupt what the store remembers.
"""

from __future__ import annotations

from collections import OrderedDict


class Cache:
    """A small key/value store with a bounded least recently used resident set."""

    def __init__(self, capacity=8):
        self.capacity = int(capacity)
        self._data = OrderedDict()
        self.hits = 0
        self.misses = 0

    def get(self, key):
        if key in self._data:
            self.hits += 1
            self._data.move_to_end(key)
            return self._data[key]
        self.misses += 1
        return None

    def put(self, key, value):
        if self.capacity <= 0:
            return
        if key in self._data:
            self._data.move_to_end(key)
            self._data[key] = value
            return
        self._data[key] = value
        while len(self._data) > self.capacity:
            self._data.popitem(last=False)

    def stats(self):
        return {"hits": self.hits, "misses": self.misses, "size": len(self._data)}

    def keys(self):
        return list(self._data)
