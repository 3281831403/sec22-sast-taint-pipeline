"""Key index over accepted records.

Every record is filed under its 汇聚点 in one posting list, pre-sorted in the
result order (newest timestamp first, id as the tie breaker) so a lookup never
re-sorts.  Severity is stored both as a name and as a numeric rank at build
time, which lets the query floor compare integers instead of strings.

Serialisation is a compact deterministic binary layout: no wall clock field,
no whitespace and interned text tables, so the same build always produces the
same bytes and the payload round-trips back to an index that answers every
condition identically.
"""

from __future__ import annotations

from . import Meter

LEVELS = ("low", "moderate", "high", "severe")
_RANK = {name: position for position, name in enumerate(LEVELS)}

_MAGIC = b"SA21"
_VERSION = 1


def severity_rank(severity):
    """Numeric rank for a severity name; unknown names sort with the lowest."""
    return _RANK.get(severity, 0)


def _structure(records, postings):
    ranks = [severity_rank(record["severity"]) for record in records]
    by_sev = {rank: [] for rank in range(len(LEVELS))}
    for record, rank in zip(records, ranks):
        by_sev[rank].append(record["id"])
    return {
        "records": list(records),
        "ranks": ranks,
        "by_sev": by_sev,
        "postings": postings,
        "vocab": sorted(postings),
    }


def build(records, meter=None):
    """Build the index; one unit is charged per record filed."""
    if meter is None:
        meter = Meter()
    postings = {}
    for record in records:
        meter.charge(1)
        postings.setdefault(record["sink"], []).append(record["id"])
    for ids in postings.values():
        ids.sort(key=lambda rid: (-records[rid]["ts"], rid))
    return _structure(records, postings)


def _write_varint(value):
    chunks = bytearray()
    while value >= 0x80:
        chunks.append((value & 0x7F) | 0x80)
        value >>= 7
    chunks.append(value)
    return bytes(chunks)


def _read_varint(data, position):
    value = 0
    shift = 0
    while True:
        byte = data[position]
        position += 1
        value |= (byte & 0x7F) << shift
        if not byte & 0x80:
            return value, position
        shift += 7


def _write_table(values):
    out = [_write_varint(len(values))]
    for value in values:
        raw = value.encode("utf-8")
        out.append(_write_varint(len(raw)))
        out.append(raw)
    return b"".join(out)


def _read_table(data, position):
    count, position = _read_varint(data, position)
    values = []
    for _ in range(count):
        size, position = _read_varint(data, position)
        values.append(data[position:position + size].decode("utf-8"))
        position += size
    return values, position


def serialize(index):
    """Write the index out as deterministic bytes."""
    records = index["records"]
    sinks = sorted({record["sink"] for record in records})
    files = sorted({record["file"] for record in records})
    hints = sorted({record["hint"] for record in records})
    sink_at = {name: position for position, name in enumerate(sinks)}
    file_at = {name: position for position, name in enumerate(files)}
    hint_at = {name: position for position, name in enumerate(hints)}

    out = [_MAGIC, bytes([_VERSION])]
    out.append(_write_varint(len(records)))
    out.append(_write_table(sinks))
    out.append(_write_table(files))
    out.append(_write_table(hints))

    body = bytearray()
    for record in records:
        body += _write_varint(record["id"])
        body += _write_varint(record["ts"])
        body += _write_varint(sink_at[record["sink"]])
        body += bytes([severity_rank(record["severity"])])
        body += _write_varint(file_at[record["file"]])
        body += _write_varint(record["line"])
        body += _write_varint(hint_at[record["hint"]])
    out.append(bytes(body))
    return b"".join(out)


def deserialize(data):
    """Rebuild an index from :func:`serialize` output."""
    if data[: len(_MAGIC)] != _MAGIC:
        raise ValueError("unknown index payload")
    position = len(_MAGIC)
    if data[position] != _VERSION:
        raise ValueError("unknown index version")
    position += 1

    count, position = _read_varint(data, position)
    sinks, position = _read_table(data, position)
    files, position = _read_table(data, position)
    hints, position = _read_table(data, position)

    records = []
    for _ in range(count):
        rid, position = _read_varint(data, position)
        stamp, position = _read_varint(data, position)
        sink_pos, position = _read_varint(data, position)
        rank = data[position]
        position += 1
        file_pos, position = _read_varint(data, position)
        line_value, position = _read_varint(data, position)
        hint_pos, position = _read_varint(data, position)
        records.append(
            {
                "id": rid,
                "ts": stamp,
                "sink": sinks[sink_pos],
                "severity": LEVELS[rank],
                "file": files[file_pos],
                "line": line_value,
                "hint": hints[hint_pos],
            }
        )

    postings = {}
    for record in records:
        postings.setdefault(record["sink"], []).append(record["id"])
    for ids in postings.values():
        ids.sort(key=lambda rid: (-records[rid]["ts"], rid))
    return _structure(records, postings)
