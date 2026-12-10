"""Intake for raw 静态污点分析 output.

The collector hands over one text line per event, six pipe separated segments:
timestamp, 汇聚点, severity, 文件, 行号 and 说明.  A line is only kept when it
carries exactly six segments and every segment satisfies its documented shape;
anything else is rejected and accounted under a short reason code, so a malformed
segment can never reach the payload list.

Each input line is charged one unit for the read and split, whether it is kept
or dropped.  Accepted lines share one interned copy of each repeated text value,
which keeps the resident footprint flat when the same 汇聚点 or 文件 shows up
thousands of times in a busy batch.
"""

from __future__ import annotations

import re

from . import Meter

LEVELS = ("low", "moderate", "high", "severe")
_RANK = {name: position for position, name in enumerate(LEVELS)}

MSG_MAX = 100
FILE_MAX = 64
TS_MIN = 1600000000
TS_MAX = 1900000000
LINE_MIN = 1
LINE_MAX = 99999

_TS = re.compile(r"[0-9]{10}\Z")
_KEY = re.compile(r"[a-z][a-z0-9_]{2,24}\Z")
KEY_PATTERN = _KEY
_FILE = re.compile(r"[A-Za-z0-9_./-]{1,60}\.(?:py|js|go|java)\Z")
_LINE = re.compile(r"[0-9]{1,6}\Z")


def clean_message(message):
    """Collapse runs of whitespace inside a message."""
    return " ".join(message.split())


def _intern(pool, value):
    shared = pool.get(value)
    if shared is None:
        pool[value] = value
        return value
    return shared


def parse_lines(lines, meter=None):
    """Split raw lines into validated records.

    Returns ``(records, reasons)``.  ``reasons`` maps a short code to the number
    of lines dropped for it; the reason counts always sum to the rejected total.
    Ids are assigned in acceptance order starting at 0.
    """
    if meter is None:
        meter = Meter()
    records = []
    reasons = {}
    sink_pool = {}
    severity_pool = {}
    file_pool = {}
    hint_pool = {}

    def reject(code):
        reasons[code] = reasons.get(code, 0) + 1

    for line in lines:
        meter.charge(1)
        parts = line.strip().split("|")
        if len(parts) != 6:
            reject("bad_fields")
            continue
        ts_text, sink, severity_text, file, line_text, message = parts

        if not _TS.match(ts_text) or not TS_MIN <= int(ts_text) <= TS_MAX:
            reject("bad_ts")
            continue
        if not _KEY.match(sink):
            reject("bad_sink")
            continue
        severity = severity_text.lower()
        if severity not in _RANK:
            reject("bad_severity")
            continue
        if not _FILE.match(file) or len(file) > FILE_MAX:
            reject("bad_file")
            continue
        if not _LINE.match(line_text) or not LINE_MIN <= int(line_text) <= LINE_MAX:
            reject("bad_line")
            continue
        hint = clean_message(message)
        if not hint or len(hint) > MSG_MAX:
            reject("bad_hint")
            continue

        records.append(
            {
                "id": len(records),
                "ts": int(ts_text),
                "sink": _intern(sink_pool, sink),
                "severity": _intern(severity_pool, severity),
                "file": _intern(file_pool, file),
                "line": int(line_text),
                "hint": _intern(hint_pool, hint),
            }
        )
    return records, reasons
