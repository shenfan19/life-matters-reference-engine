"""Time and place in equations, and table equations (LM format 1.1, ADR 0178).

`year` is the calendar year of the current step and `lonlat` the place of the run as [longitude, latitude].
`in_box` and `near` judge the place. A table equation (`rows`) is expanded by the loader into one expression per
column that calls `rows_lookup`, so every solver path evaluates it like any other expression.
"""
import csv
import math
import os
from datetime import date, timedelta
from typing import Any, Dict, List, Optional, Tuple

# Symbols the engine gives every step besides the model variables.
TIME_PLACE_SYMS = frozenset({'year', 'lonlat'})
# Functions of 1.1 available to every expression.
TIME_PLACE_FUNCS = frozenset({'in_box', 'near', 'rows_lookup'})
# Columns of a table equation that are not variables.
ROW_TEXT_COLUMNS = ('reference', 'note', 'evidence_level')   # text of a row, not a variable (ADR 0181)
FILLS = ('none', 'hold', 'linear')

_NOWHERE = (float('nan'), float('nan'))


def _place(lonlat) -> Tuple[float, float]:
    try:
        lon, lat = float(lonlat[0]), float(lonlat[1])
    except (TypeError, ValueError, IndexError):
        return _NOWHERE
    return lon, lat


def in_box(lonlat, box) -> int:
    """1 when the place lies in [[lon_min, lon_max], [lat_min, lat_max]], else 0."""
    lon, lat = _place(lonlat)
    if math.isnan(lon) or math.isnan(lat):
        return 0
    (lon0, lon1), (lat0, lat1) = box
    return int(lon0 <= lon <= lon1 and lat0 <= lat <= lat1)


def near(lonlat, point, radius) -> int:
    """1 when the place lies within `radius` degrees of `point`, longitude taken the short way round, else 0."""
    lon, lat = _place(lonlat)
    if math.isnan(lon) or math.isnan(lat):
        return 0
    dlon = (lon - float(point[0]) + 180.0) % 360.0 - 180.0
    dlat = lat - float(point[1])
    return int(math.hypot(dlon, dlat) <= float(radius))


def parse_date(text) -> Optional[Tuple[int, int, int]]:
    """(year, month, day) of an ISO date, a leading sign allowed for years before AD 1."""
    s = str(text).strip()
    sign = 1
    if s[:1] in '+-':
        sign = -1 if s[0] == '-' else 1
        s = s[1:]
    try:
        y, m, d = (int(x) for x in s.split('-'))
    except ValueError:
        return None
    return sign * y, m, d


def calendar_year(start_date, elapsed_seconds: float) -> float:
    """The calendar year of a moment `elapsed_seconds` after `start_date`; NaN without a start date."""
    ymd = parse_date(start_date) if start_date else None
    if ymd is None:
        return float('nan')
    y, m, d = ymd
    days = elapsed_seconds / 86400.0
    if y >= 1:
        try:
            return float((date(y, m, d) + timedelta(days=days)).year)
        except (ValueError, OverflowError):
            pass
    # before AD 1 or past the range of datetime: a mean year of the Gregorian calendar
    doy = (m - 1) * 30.44 + (d - 1)
    return float(y + math.floor((doy + days) / 365.2425))


# ── table equations ─────────────────────────────────────────────────────────────

_TABLES: Dict[str, Dict[str, Any]] = {}


def _number(cell):
    if cell is None:
        return None
    if isinstance(cell, (int, float, list, tuple)):
        return cell
    text = str(cell).strip()
    if text == '':
        return None
    try:
        return float(text)
    except ValueError:
        raise ValueError(f"table cell '{text}' is not a number")


def read_rows(data, csv_root: str, where: str) -> List[Dict[str, Any]]:
    """The rows of a table equation, inline or from `{file: <path>.csv}` relative to `csv_root`."""
    if isinstance(data, dict) and 'file' in data:
        path = os.path.normpath(os.path.join(csv_root, str(data['file']).lstrip('/').replace('/', os.sep)))
        if not os.path.exists(path):
            raise FileNotFoundError(f"{where}: CSV file {data['file']} not found under {csv_root}")
        with open(path, encoding='utf-8', newline='') as fh:
            return [dict(r) for r in csv.DictReader(fh)]
    if not isinstance(data, list):
        raise ValueError(f"{where}: rows.data must be a list of rows or {{file: <path>.csv}}")
    return [dict(r) for r in data]


def register_table(table_id: str, spec: Dict[str, Any], csv_root: str, where: str) -> Tuple[str, List[str]]:
    """Read and register the table of an equation. Returns its key and the variables its columns assign."""
    key = spec.get('key')
    if not isinstance(key, str) or not key:
        raise ValueError(f"{where}: rows.key must name the symbol or variable to look up by")
    fill = spec.get('fill', 'none')
    if fill not in FILLS:
        raise ValueError(f"{where}: rows.fill must be one of {', '.join(FILLS)}")
    raw = read_rows(spec.get('data'), csv_root, where)
    rows: Dict[float, Dict[str, Any]] = {}
    columns: List[str] = []
    for r in raw:
        if key not in r:
            raise ValueError(f"{where}: a row has no {key}")
        k = _number(r[key])
        if k is None:
            raise ValueError(f"{where}: a row has an empty {key}")
        vals = {}
        for col, cell in r.items():
            if col == key or col in ROW_TEXT_COLUMNS:
                continue
            v = _number(cell)
            if v is not None:
                vals[col] = v
            if col not in columns:
                columns.append(col)
        rows[float(k)] = vals
    keys = sorted(rows)
    _TABLES[table_id] = {'keys': keys, 'rows': rows, 'fill': fill}
    return key, columns


def rows_lookup(table_id: str, column: str, key_value, current):
    """The value a table gives `column` at `key_value`, or `current` where the table assigns nothing."""
    t = _TABLES[table_id]
    try:
        k = float(key_value)
    except (TypeError, ValueError):
        return current
    if math.isnan(k):
        return current
    rows, keys, fill = t['rows'], t['keys'], t['fill']
    if fill == 'none':
        row = rows.get(k)
        return row.get(column, current) if row else current
    if fill == 'hold':
        below = [x for x in keys if x <= k]
        for x in reversed(below):
            if column in rows[x]:
                return rows[x][column]
        return current
    # linear: between the nearest rows that give the column, nothing outside them
    have = [x for x in keys if column in rows[x]]
    lo = [x for x in have if x <= k]
    hi = [x for x in have if x >= k]
    if not lo or not hi:
        return current
    a, b = lo[-1], hi[0]
    va, vb = rows[a][column], rows[b][column]
    if a == b:
        return va
    return va + (vb - va) * (k - a) / (b - a)


def rows_dynamics(table_id: str, key: str, columns: List[str]) -> Dict[str, str]:
    """One expression per column, each reading the table at the current value of the key."""
    return {c: f"rows_lookup('{table_id}', '{c}', {key}, {c})" for c in columns}


def uses_time_place(expr) -> bool:
    """Whether an expression reads a symbol or function of 1.1, which only the reference solver provides."""
    if not isinstance(expr, str):
        return False
    import re
    return bool(re.search(r'\b(year|lonlat|in_box|near|rows_lookup)\b', expr))
