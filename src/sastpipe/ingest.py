"""Intake for raw 静态污点分析 output.

The collector hands over one text line per event, six pipe separated segments
in a fixed order::

    timestamp|汇聚点|severity|文件|行号|说明

Intake is strict about that shape: a line is only kept when the timestamp is
ten digits inside the documented epoch window, the 汇聚点 matches the
lower-snake-case grammar, the severity is one of the four levels (case
insensitive; it is folded to lower case), the 文件 is a known source
extension no longer than the documented limit, the 行号 is a decimal in range,
and the collapsed 说明 is non-empty and short enough.  Anything else is dropped
with a reason code so a run can explain itself.

The grammar is compiled once at import.  Intake charges one unit for each line
it inspects, accepted or dropped; the field conversions themselves are free.
Ids are assigned in acceptance order starting at zero.
"""

from __future__ import annotations

import re

from . import Meter

LEVELS = ("low", "moderate", "high", "severe")

MSG_MAX = 100
E1_MAX = 60
LINE_MAX = 99999
TS_MIN = 1600000000
TS_MAX = 1900000000

_SEPARATORS = "|"

_TS = re.compile(r"[0-9]{10}\Z")
_KEY = re.compile(r"[a-z][a-z0-9_]{2,24}\Z")
_E1 = re.compile(r"[A-Za-z0-9_./-]{1,60}\.(?:py|js|go|java)\Z")
_E2 = re.compile(r"[0-9]{1,6}\Z")

_SEVERITY = {"low": "low", "moderate": "moderate", "high": "high", "severe": "severe"}


def clean_message(message):
    """Collapse runs of whitespace inside a message."""
    return " ".join(message.split())


def parse_lines(lines, meter=None):
    """Split raw lines into records.

    Returns ``(records, reasons)``.  ``reasons`` maps a short code to the number
    of lines dropped for it; ids are assigned in acceptance order starting at 0.
    """
    meter = meter if meter is not None else Meter()
    charge = meter.charge
    records = []
    reasons = {}
    for line in lines:
        charge(1)
        text = line.strip()
        if _SEPARATORS not in text:
            reasons["bad_shape"] = reasons.get("bad_shape", 0) + 1
            continue
        parts = text.split(_SEPARATORS)
        count = len(parts)
        if count != 6:
            code = "short_fields" if count < 6 else "extra_fields"
            reasons[code] = reasons.get(code, 0) + 1
            continue
        ts_text, key, raw_level, e1, e2, message = parts
        stamp = int(ts_text) if _TS.match(ts_text) else None
        if stamp is None or not TS_MIN <= stamp <= TS_MAX:
            reasons["bad_ts"] = reasons.get("bad_ts", 0) + 1
            continue
        level = raw_level.lower() if raw_level.isalpha() else ""
        level = _SEVERITY.get(level)
        if level is None:
            reasons["bad_severity"] = reasons.get("bad_severity", 0) + 1
            continue
        if not _KEY.match(key):
            reasons["bad_key"] = reasons.get("bad_key", 0) + 1
            continue
        if len(e1) > E1_MAX or not _E1.match(e1):
            reasons["bad_file"] = reasons.get("bad_file", 0) + 1
            continue
        if not _E2.match(e2):
            reasons["bad_line"] = reasons.get("bad_line", 0) + 1
            continue
        line_no = int(e2)
        if not 1 <= line_no <= LINE_MAX:
            reasons["bad_line"] = reasons.get("bad_line", 0) + 1
            continue
        hint = clean_message(message)
        if not hint or len(hint) > MSG_MAX:
            reasons["bad_hint"] = reasons.get("bad_hint", 0) + 1
            continue
        records.append(
            {
                "id": len(records),
                "ts": stamp,
                "sink": key,
                "severity": level,
                "file": e1,
                "line": line_no,
                "hint": hint,
            }
        )
    return records, reasons
