"""Bounded store for assembled result lists.

The store is a small LRU keyed by the validated condition tuple.  Moving a
resident to the end on a hit means the store always evicts the condition that
has gone unused the longest, so a burst of distinct conditions cannot grow it
without bound and a working set that repeats is answered from memory.

Values are stored and returned by copy: the caller owns its list and a mutation
on it can never change what a later lookup sees.
"""

from __future__ import annotations

from collections import OrderedDict


class Cache:
    """A small key/value store with bounded resident count."""

    def __init__(self, capacity=8):
        self.capacity = max(0, int(capacity))
        self._data = OrderedDict()
        self.hits = 0
        self.misses = 0

    def get(self, key):
        try:
            value = self._data.pop(key)
        except KeyError:
            self.misses += 1
            return None
        self._data[key] = value
        self.hits += 1
        return [dict(item) for item in value]

    def put(self, key, value):
        if self.capacity <= 0:
            return
        if key in self._data:
            self._data.pop(key)
        elif len(self._data) >= self.capacity:
            self._data.popitem(last=False)
        self._data[key] = [dict(item) for item in value]

    def stats(self):
        return {"hits": self.hits, "misses": self.misses, "size": len(self._data)}

    def keys(self):
        return list(self._data)
