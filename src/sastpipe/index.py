"""Key index over accepted records.

The index keeps one payload per accepted record and key postings that point at
the payload positions, so a lookup walks only the candidates filed under the
requested 汇聚点 instead of the whole batch.  Severity floors are answered by
comparing a numeric rank stored next to each record, which is why the rank uses
all four documented levels.

Serialisation is a compact deterministic text form: a magic line, the 汇聚点 and
文件 vocabularies, then one row per record holding a base36 delta timestamp, a
vocabulary slot, a severity rank and a file slot.  Record ids are the row
positions; the postings are rebuilt on load.  Nothing depends on the clock, so
two runs over the same batch produce byte-identical output.
"""

from __future__ import annotations

from . import Meter

LEVELS = ("low", "moderate", "high", "severe")

_RANK = {"low": 0, "moderate": 1, "high": 2, "severe": 3}
_NAME = {rank: name for name, rank in _RANK.items()}

_MAGIC = "SA21"
_DIGITS = "0123456789abcdefghijklmnopqrstuvwxyz"


def severity_rank(severity):
    """Numeric rank for a severity name; unknown names rank below low."""
    return _RANK.get(severity, -1)


def _to_base36(value):
    if value < 0:
        return "-" + _to_base36(-value)
    if value == 0:
        return "0"
    out = []
    while value:
        value, rem = divmod(value, 36)
        out.append(_DIGITS[rem])
    return "".join(reversed(out))


def _from_base36(text):
    negative = text.startswith("-")
    if negative:
        text = text[1:]
    value = 0
    for char in text:
        value = value * 36 + _DIGITS.index(char)
    return -value if negative else value


def _structure(records, postings):
    return {"records": records, "postings": postings}


def _postings(records):
    postings = {}
    for position, record in enumerate(records):
        postings.setdefault(record["sink"], []).append(position)
    return postings


def build(records, meter=None):
    """Build the index; one unit is charged per record filed."""
    meter = meter if meter is not None else Meter()
    for _ in records:
        meter.charge(1)
    return _structure(records, _postings(records))


def serialize(index):
    """Write the index out as bytes."""
    records = index["records"]
    sinks = sorted(index["postings"])
    files = sorted({record["file"] for record in records})
    sink_slot = {name: position for position, name in enumerate(sinks)}
    file_slot = {name: position for position, name in enumerate(files)}
    lines = [_MAGIC, "S " + ",".join(sinks), "F " + ",".join(files)]
    previous = 0
    for record in records:
        stamp = record["ts"]
        lines.append(
            ":".join(
                (
                    _to_base36(stamp - previous),
                    _to_base36(sink_slot[record["sink"]]),
                    _to_base36(severity_rank(record["severity"])),
                    _to_base36(file_slot[record["file"]]),
                )
            )
        )
        previous = stamp
    return "\n".join(lines).encode("utf-8")


def deserialize(data):
    """Rebuild an index from :func:`serialize` output."""
    text = data.decode("utf-8")
    lines = text.split("\n")
    if not lines or lines[0] != _MAGIC:
        raise ValueError("unknown index payload")
    sinks = lines[1][2:].split(",") if len(lines[1]) > 2 else []
    files = lines[2][2:].split(",") if len(lines[2]) > 2 else []
    records = []
    previous = 0
    for position, line in enumerate(lines[3:]):
        if not line:
            continue
        delta_text, sink_text, rank_text, file_text = line.split(":")
        previous += _from_base36(delta_text)
        records.append(
            {
                "id": position,
                "ts": previous,
                "sink": sinks[_from_base36(sink_text)],
                "severity": _NAME[_from_base36(rank_text)],
                "file": files[_from_base36(file_text)],
            }
        )
    return _structure(records, _postings(records))
