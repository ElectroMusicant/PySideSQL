from PySide6.QtWidgets import QApplication
from decimal import Decimal, InvalidOperation
from typing import Any, Sequence

import asyncio
import sys
import base64
import datetime as dt
import ipaddress
import json
import re
import uuid

from .constants import *

__all__ = ("create_qt_app", "EventLoop", "decode_str", "decode_row")

# ---------------------------------------------------------------------------
# PostgreSQL type name -> decoder function
# ---------------------------------------------------------------------------

def _decode_int(s: str) -> int:
    return int(s.strip())

def _decode_float(s: str) -> float:
    return float(s.strip())

def _decode_decimal(s: str) -> Decimal:
    return Decimal(s.strip())

def _decode_bool(s: str) -> bool:
    v = s.strip().lower()
    if v in ("t", "true", "yes", "y", "on", "1"):
        return True
    if v in ("f", "false", "no", "n", "off", "0"):
        return False
    raise ValueError(f"invalid boolean literal: {s!r}")

def _decode_uuid(s: str) -> uuid.UUID:
    return uuid.UUID(s.strip())

def _decode_bytea(s: str) -> bytes:
    """Accept hex (\\x...) or base64-encoded bytea literals."""
    v = s.strip()
    if v.startswith("\\x") or v.startswith("\\X"):
        return bytes.fromhex(v[2:])
    # PostgreSQL bytea escape format and base64 both appear in practice;
    # try base64 first, then latin-1 as a last resort.
    try:
        return base64.b64decode(v, validate=True)
    except Exception:
        return v.encode("latin-1")

def _decode_json(s: str) -> Any:
    return json.loads(s)

def _decode_date(s: str) -> dt.date:
    return dt.date.fromisoformat(s.strip())

def _decode_time(s: str) -> dt.time:
    return dt.time.fromisoformat(s.strip())

def _decode_timetz(s: str) -> dt.time:
    return dt.time.fromisoformat(s.strip())

def _decode_timestamp(s: str) -> dt.datetime:
    return dt.datetime.fromisoformat(s.strip())

def _decode_timestamptz(s: str) -> dt.datetime:
    # fromisoformat handles "2024-01-15T10:30:00+03:00"
    return dt.datetime.fromisoformat(s.strip())

def _decode_interval(s: str) -> dt.timedelta:
    """Parse a PostgreSQL interval literal into timedelta.

    Supports forms such as:
        '1 day'
        '2 hours 30 minutes'
        '1 year 2 mons 3 days 04:05:06'
        '04:05:06'
        '@ 1 day 2 hours ago'
    """
    v = s.strip()
    if v.startswith("@"):
        v = v[1:].strip()
    negative = v.endswith(" ago")
    if negative:
        v = v[:-4].strip()

    total = dt.timedelta(0)

    # HH:MM:SS[.ffffff] fragment
    time_match = re.search(r"(\d+):(\d+):(\d+(?:\.\d+)?)", v)
    if time_match:
        h, m, sec = time_match.groups()
        total += dt.timedelta(hours=int(h), minutes=int(m), seconds=float(sec))
        v = v[: time_match.start()] + v[time_match.end():]

    units = {
        "year": 365, "years": 365, "yr": 365, "yrs": 365,
        "mon": 30, "mons": 30, "month": 30, "months": 30,
        "week": 7, "weeks": 7, "w": 7,
        "day": 1, "days": 1, "d": 1,
        "hour": 1 / 24, "hours": 1 / 24, "h": 1 / 24,
        "minute": 1 / 1440, "minutes": 1 / 1440, "min": 1 / 1440, "mins": 1 / 1440,
        "second": 1 / 86400, "seconds": 1 / 86400, "sec": 1 / 86400, "secs": 1 / 86400,
    }
    for num, unit in re.findall(r"(-?\d+(?:\.\d+)?)\s*([a-zA-Z]+)", v):
        factor = units.get(unit.lower())
        if factor is None:
            continue
        total += dt.timedelta(days=float(num) * factor)

    return -total if negative else total

def _decode_inet(s: str) -> ipaddress.IPv4Address | ipaddress.IPv6Address | ipaddress.IPv4Network | ipaddress.IPv6Network:
    v = s.strip()
    if "/" in v:
        return ipaddress.ip_network(v, strict=False)
    return ipaddress.ip_address(v)

def _decode_macaddr(s: str) -> str:
    # asyncpg accepts a string for macaddr; validate loosely.
    v = s.strip().lower()
    if not re.fullmatch(r"([0-9a-f]{2}[:-]){5}[0-9a-f]{2}", v):
        raise ValueError(f"invalid macaddr: {s!r}")
    return v

def _decode_money(s: str) -> Decimal:
    cleaned = re.sub(r"[^\d.\-]", "", s)
    return Decimal(cleaned)

def _decode_bit(s: str) -> str:
    v = s.strip()
    if not re.fullmatch(r"[01]+", v):
        raise ValueError(f"invalid bit string: {s!r}")
    return v

def _decode_xml(s: str) -> str:
    return s.strip()

def _decode_point(s: str) -> tuple[float, float]:
    m = re.fullmatch(r"\(\s*([-\d.eE+]+)\s*,\s*([-\d.eE+]+)\s*\)", s.strip())
    if not m:
        raise ValueError(f"invalid point: {s!r}")
    return float(m.group(1)), float(m.group(2))

def _decode_box(s: str) -> tuple[tuple[float, float], tuple[float, float]]:
    m = re.fullmatch(
        r"\(\s*([-\d.eE+]+)\s*,\s*([-\d.eE+]+)\s*\)\s*,\s*"
        r"\(\s*([-\d.eE+]+)\s*,\s*([-\d.eE+]+)\s*\)",
        s.strip(),
    )
    if not m:
        raise ValueError(f"invalid box: {s!r}")
    p1 = (float(m.group(1)), float(m.group(2)))
    p2 = (float(m.group(3)), float(m.group(4)))
    return p1, p2

def _decode_lseg(s: str) -> tuple[tuple[float, float], tuple[float, float]]:
    return _decode_box(s)  # same syntax: ((x1,y1),(x2,y2))

def _decode_line(s: str) -> tuple[float, float, float]:
    # PostgreSQL line literal: {A,B,C}
    m = re.fullmatch(r"\{\s*([-\d.eE+]+)\s*,\s*([-\d.eE+]+)\s*,\s*([-\d.eE+]+)\s*\}", s.strip())
    if not m:
        raise ValueError(f"invalid line: {s!r}")
    return float(m.group(1)), float(m.group(2)), float(m.group(3))

def _decode_circle(s: str) -> tuple[tuple[float, float], float]:
    m = re.fullmatch(
        r"<\s*\(\s*([-\d.eE+]+)\s*,\s*([-\d.eE+]+)\s*\)\s*,\s*([-\d.eE+]+)\s*>",
        s.strip(),
    )
    if not m:
        raise ValueError(f"invalid circle: {s!r}")
    return (float(m.group(1)), float(m.group(2))), float(m.group(3))

def _decode_path(s: str) -> list[tuple[float, float]]:
    v = s.strip().strip("[]()")
    pts = re.findall(r"\(\s*([-\d.eE+]+)\s*,\s*([-\d.eE+]+)\s*\)", v)
    return [(float(x), float(y)) for x, y in pts]

def _decode_polygon(s: str) -> list[tuple[float, float]]:
    return _decode_path(s)

def _decode_tsvector(s: str) -> str:
    return s

def _decode_tsquery(s: str) -> str:
    return s

def _decode_range(s: str, elem_decoder) -> Any:
    """Parse a PostgreSQL range literal like [1,10) or (,5] or empty."""
    v = s.strip()
    if v == "empty":
        return None
    m = re.fullmatch(r"([\[(])\s*(.*?)\s*,\s*(.*?)\s*([\])])", v)
    if not m:
        raise ValueError(f"invalid range: {s!r}")
    lower_inc, lower_s, upper_s, upper_inc = m.groups()
    lower = elem_decoder(lower_s) if lower_s else None
    upper = elem_decoder(upper_s) if upper_s else None
    return {
        "lower": lower,
        "upper": upper,
        "lower_inc": lower_inc == "[",
        "upper_inc": upper_inc == "]",
    }

# Decoder registry keyed by information_schema.columns.data_type /
# pg_type.typname (lowercased).
DECODERS: dict[str, Any] = {
    # numeric
    "smallint": _decode_int,
    "int2": _decode_int,
    "integer": _decode_int,
    "int": _decode_int,
    "int4": _decode_int,
    "bigint": _decode_int,
    "int8": _decode_int,
    "serial": _decode_int,
    "bigserial": _decode_int,
    "real": _decode_float,
    "float4": _decode_float,
    "double precision": _decode_float,
    "float8": _decode_float,
    "numeric": _decode_decimal,
    "decimal": _decode_decimal,
    "money": _decode_money,
    # boolean
    "boolean": _decode_bool,
    "bool": _decode_bool,
    # text-like
    "text": str,
    "character varying": str,
    "varchar": str,
    "character": str,
    "char": str,
    "bpchar": str,
    "name": str,
    "citext": str,
    # binary
    "bytea": _decode_bytea,
    # date/time
    "date": _decode_date,
    "time": _decode_time,
    "time without time zone": _decode_time,
    "time with time zone": _decode_timetz,
    "timetz": _decode_timetz,
    "timestamp": _decode_timestamp,
    "timestamp without time zone": _decode_timestamp,
    "timestamptz": _decode_timestamptz,
    "timestamp with time zone": _decode_timestamptz,
    "interval": _decode_interval,
    # uuid
    "uuid": _decode_uuid,
    # json
    "json": _decode_json,
    "jsonb": _decode_json,
    # network
    "inet": _decode_inet,
    "cidr": _decode_inet,
    "macaddr": _decode_macaddr,
    "macaddr8": _decode_macaddr,
    # bit strings
    "bit": _decode_bit,
    "bit varying": _decode_bit,
    "varbit": _decode_bit,
    # xml
    "xml": _decode_xml,
    # geometric
    "point": _decode_point,
    "box": _decode_box,
    "lseg": _decode_lseg,
    "line": _decode_line,
    "circle": _decode_circle,
    "path": _decode_path,
    "polygon": _decode_polygon,
    # full-text search
    "tsvector": _decode_tsvector,
    "tsquery": _decode_tsquery,
}

# Range types need a known element decoder.
_RANGE_ELEMENTS = {
    "int4range": _decode_int,
    "int8range": _decode_int,
    "numrange": _decode_decimal,
    "tsrange": _decode_timestamp,
    "tstzrange": _decode_timestamptz,
    "daterange": _decode_date,
}


# ---------------------------------------------------------------------------
# Array parsing
# ---------------------------------------------------------------------------

def _split_array_literal(s: str) -> list[str]:
    """Split a PostgreSQL array literal (without outer braces) on
    top-level commas, respecting quotes and nested braces."""
    parts: list[str] = []
    buf: list[str] = []
    in_quote = False
    depth = 0
    i = 0
    while i < len(s):
        ch = s[i]
        if in_quote:
            if ch == "\\" and i + 1 < len(s):
                buf.append(s[i + 1])
                i += 2
                continue
            if ch == '"':
                in_quote = False
            else:
                buf.append(ch)
        else:
            if ch == '"':
                in_quote = True
            elif ch == "{":
                depth += 1
                buf.append(ch)
            elif ch == "}":
                depth -= 1
                buf.append(ch)
            elif ch == "," and depth == 0:
                parts.append("".join(buf).strip())
                buf = []
            else:
                buf.append(ch)
        i += 1
    parts.append("".join(buf).strip())
    return parts


def _decode_array(s: str, element_decoder) -> list:
    v = s.strip()
    if not v.startswith("{") or not v.endswith("}"):
        raise ValueError(f"invalid array literal: {s!r}")
    inner = v[1:-1]
    if inner == "":
        return []
    result = []
    for part in _split_array_literal(inner):
        if part == "NULL" or part == "":
            result.append(None)
        elif part.startswith("{") and part.endswith("}"):
            result.append(_decode_array(part, element_decoder))
        else:
            result.append(element_decoder(part))
    return result


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

_ARRAY_SUFFIX = "[]"


def decode_str(value: str, type_name: str | None) -> Any:
    """Decode a string into the Python value asyncpg expects for `type_name`.

    `type_name` is the value from information_schema.columns.data_type
    (e.g. 'integer', 'timestamp without time zone') or a pg_type.typname
    (e.g. 'int4', 'timestamptz'). Array types end with '[]'.

    Unknown types and unparsable values return the original string so
    that PostgreSQL or asyncpg can still attempt its own parsing.
    """
    if value is None:
        return None
    if not isinstance(value, str):
        return value
    if type_name is None:
        return value

    t = type_name.strip().lower()

    # Arrays
    if t.endswith(_ARRAY_SUFFIX):
        elem_type = t[: -len(_ARRAY_SUFFIX)]
        elem_decoder = DECODERS.get(elem_type)
        if elem_decoder is None:
            return value  # unknown element type: let server try
        try:
            return _decode_array(value, elem_decoder)
        except Exception:
            return value

    # Ranges
    if t in _RANGE_ELEMENTS:
        try:
            return _decode_range(value, _RANGE_ELEMENTS[t])
        except Exception:
            return value

    # Scalar
    decoder = DECODERS.get(t)
    if decoder is None:
        return value
    try:
        return decoder(value)
    except Exception:
        return value


def decode_row(data: dict, column_types: dict[str, str]) -> dict:
    """Decode every value in `data` using `column_types` (column -> type)."""
    return {col: decode_str(val, column_types.get(col)) for col, val in data.items()}

def create_qt_app(args:Sequence[str]) -> QApplication:
    app = QApplication(args)
    app.setApplicationName(MAIN_APP_NAME)

    return app
