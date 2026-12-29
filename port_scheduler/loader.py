"""Load and validate the input files. Every rejection names the file and line.

The file layouts here are provisional until the organisers' samples are known.
Lengths/drafts become integer decimetres, tides integer centimetres and times
integer minutes from D01 00:00.
"""

import csv
import json
import re
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

from .priority_queue import PriorityClass
from .tide import TIDE_TABLE_DAYS, TideTable

EVENT_TYPES = ("ACTUAL_ARRIVAL", "CRANE_BREAKDOWN", "WEATHER_STOP", "WORK_COMPLETE")


class LoadError(ValueError):
    def __init__(self, filename, line, message):
        super().__init__(f"{filename}:{line}: {message}")
        self.filename, self.line = filename, line


@dataclass(frozen=True)
class Berth:
    id: str
    length_dm: int
    draft_dm: int
    cargo_types: tuple
    kind: str  # "linear" or "single"
    rail_positions: tuple
    handling_rate: int | None  # bulk berths only


@dataclass(frozen=True)
class Crane:
    id: str
    moves_per_hour: int
    first_berth: str
    last_berth: str
    position: int


@dataclass(frozen=True)
class Vessel:
    id: str
    name: str
    loa_dm: int
    draft_dm: int
    cargo_type: str
    quantity: int
    priority: PriorityClass
    eta_minute: int
    laytime_minutes: int
    grt: int
    p2_window_start_minute: int | None
    submission_order: int  # file order, used for ties (D-12)


@dataclass(frozen=True)
class Event:
    minute: int
    type: str
    target: str
    params: dict
    file_order: int


@dataclass(frozen=True)
class Scenario:
    berths: tuple
    cranes: tuple
    vessels: tuple
    tides: TideTable
    events: tuple


def parse_time(text):
    """'D02 07:30' -> minutes from D01 00:00."""
    match = re.fullmatch(r"D(\d{2}) (\d{2}):(\d{2})", str(text))
    if match:
        day, hour, minute = map(int, match.groups())
        if day >= 1 and hour < 24 and minute < 60:
            return (day - 1) * 1440 + hour * 60 + minute
    raise ValueError(f"bad time {text!r}, expected 'Dnn HH:MM'")


def _scaled(value, factor, name):
    """Exact unit conversion; reject values finer than the storage unit."""
    if isinstance(value, bool) or not isinstance(value, (int, Decimal, str)):
        raise ValueError(f"{name} must be a number")
    try:
        scaled = Decimal(value) * factor
        if scaled != int(scaled):
            raise ValueError(f"{name} has too many decimal places")
    except (ArithmeticError, OverflowError):
        raise ValueError(f"{name} must be a number") from None
    return int(scaled)


def _positive_int(value, name):
    if type(value) is not int or value <= 0:
        raise ValueError(f"{name} must be a positive integer")
    return value


def _positive_scaled(value, factor, name):
    result = _scaled(value, factor, name)
    if result <= 0:
        raise ValueError(f"{name} must be positive")
    return result


def _text(value, name):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a non-empty string")
    return value


def _read(path):
    try:
        return Path(path).read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError) as error:
        raise LoadError(Path(path).name, 1, f"cannot read file: {error}") from None


def _json_records(path):
    """Yield (line, object) for a top-level JSON array, keeping line numbers."""
    name, text = Path(path).name, _read(path)
    decoder = json.JSONDecoder(parse_float=Decimal)
    space = re.compile(r"\s*")

    def skip(i):
        return space.match(text, i).end()

    def line(i):
        return text.count("\n", 0, i) + 1

    i = skip(0)
    if text[i : i + 1] != "[":
        raise LoadError(name, line(i), "expected a JSON array")
    i = skip(i + 1)
    while text[i : i + 1] != "]":
        try:
            record, end = decoder.raw_decode(text, i)
        except json.JSONDecodeError as error:
            raise LoadError(name, error.lineno, error.msg) from None
        if not isinstance(record, dict):
            raise LoadError(name, line(i), "each entry must be an object")
        yield line(i), record
        i = skip(end)
        if text[i : i + 1] == ",":
            i = skip(i + 1)
            if text[i : i + 1] == "]":
                raise LoadError(name, line(i), "trailing comma")
        elif text[i : i + 1] != "]":
            raise LoadError(name, line(i), "expected ',' or ']'")
    if skip(i + 1) != len(text):
        raise LoadError(name, line(skip(i + 1)), "unexpected text after array")


def _load_json(path, build):
    name, items, seen = Path(path).name, [], set()
    for order, (line, record) in enumerate(_json_records(path)):
        try:
            item = build(record, order)
        except KeyError as error:
            raise LoadError(name, line, f"missing field {error.args[0]!r}") from None
        except (ValueError, TypeError) as error:
            raise LoadError(name, line, str(error)) from None
        if item.id in seen:
            raise LoadError(name, line, f"duplicate id {item.id!r}")
        seen.add(item.id)
        items.append(item)
    return tuple(items)


def _berth(r, _order):
    kind = r["type"]
    if kind not in ("linear", "single"):
        raise ValueError("type must be 'linear' or 'single'")
    cargo = r["allowed_cargo_types"]
    if not isinstance(cargo, list) or not cargo:
        raise ValueError("allowed_cargo_types must be a non-empty list")
    rails = r.get("rail_positions", [])
    if not isinstance(rails, list) or any(type(p) is not int for p in rails):
        raise ValueError("rail_positions must be a list of integers")
    rate = r.get("handling_rate")
    bulk = any(c != "container" for c in cargo)
    if bulk and rate is None:
        raise ValueError("a bulk berth needs handling_rate")
    if not bulk and rate is not None:
        raise ValueError("a container berth must not have handling_rate")
    return Berth(
        _text(r["id"], "id"),
        _positive_scaled(r["length_m"], 10, "length_m"),
        _positive_scaled(r["draft_m"], 10, "draft_m"),
        tuple(_text(c, "cargo type") for c in cargo),
        kind,
        tuple(rails),
        None if rate is None else _positive_int(rate, "handling_rate"),
    )


def _crane(r, _order):
    if type(r["position"]) is not int:
        raise ValueError("position must be an integer")
    return Crane(
        _text(r["id"], "id"),
        _positive_int(r["moves_per_hour"], "moves_per_hour"),
        _text(r["first_berth"], "first_berth"),
        _text(r["last_berth"], "last_berth"),
        r["position"],
    )


def _vessel(r, order):
    try:
        priority = PriorityClass[r["priority"]]
    except KeyError:
        if "priority" not in r:
            raise
        raise ValueError("priority must be P1, P2 or P3") from None
    window = r.get("berthing_window_start")
    if (priority is PriorityClass.P2) != (window is not None):
        raise ValueError("berthing_window_start is required for P2 and only P2")
    return Vessel(
        _text(r["id"], "id"),
        _text(r["name"], "name"),
        _positive_scaled(r["loa_m"], 10, "loa_m"),
        _positive_scaled(r["draft_m"], 10, "draft_m"),
        _text(r["cargo_type"], "cargo_type"),
        _positive_int(r["quantity"], "quantity"),
        priority,
        parse_time(r["eta"]),
        _positive_scaled(r["laytime_hours"], 60, "laytime_hours"),
        _positive_int(r["grt"], "grt"),
        None if window is None else parse_time(window),
        order,
    )


def load_berths(path):
    return _load_json(path, _berth)


def load_cranes(path, berth_ids=None):
    """berth_ids, in quay order, enables the berth range checks."""
    if berth_ids is None:
        return _load_json(path, _crane)
    order = {berth_id: i for i, berth_id in enumerate(berth_ids)}

    def build(record, index):
        crane = _crane(record, index)
        for berth_id in (crane.first_berth, crane.last_berth):
            if berth_id not in order:
                raise ValueError(f"crane {crane.id}: unknown berth {berth_id!r}")
        if order[crane.first_berth] > order[crane.last_berth]:
            raise ValueError(f"crane {crane.id}: first_berth comes after last_berth")
        return crane

    return _load_json(path, build)


def load_vessels(path):
    return _load_json(path, _vessel)


def load_tides(path):
    """CSV with header day,hour,level_m and exactly one row per hour."""
    name = Path(path).name
    rows = csv.reader(_read(path).splitlines())
    if next(rows, None) != ["day", "hour", "level_m"]:
        raise LoadError(name, 1, "header must be day,hour,level_m")
    levels = []
    for row in rows:
        line, index = rows.line_num, len(levels)
        if index >= TIDE_TABLE_DAYS * 24:
            raise LoadError(name, line, "more than 14 days of rows")
        try:
            day, hour, level = row
            if (int(day), int(hour)) != (index // 24 + 1, index % 24):
                raise ValueError(f"expected day {index // 24 + 1} hour {index % 24}")
            levels.append(_scaled(level, 100, "level_m"))
        except ValueError as error:
            raise LoadError(name, line, str(error)) from None
    try:
        return TideTable(tuple(levels))
    except ValueError as error:
        raise LoadError(name, rows.line_num, str(error)) from None


def load_events(path, vessel_ids, crane_ids):
    """Lines: 'Dnn HH:MM TYPE TARGET [key=positive_integer ...]'; '#' comments."""
    name, events = Path(path).name, []
    targets = {
        "ACTUAL_ARRIVAL": set(vessel_ids),
        "WORK_COMPLETE": set(vessel_ids),
        "CRANE_BREAKDOWN": set(crane_ids),
    }
    arrived = set()
    for line, raw in enumerate(_read(path).splitlines(), 1):
        parts = raw.split("#", 1)[0].split()
        if not parts:
            continue
        try:
            if len(parts) < 4:
                raise ValueError("expected: Dnn HH:MM TYPE TARGET")
            minute = parse_time(f"{parts[0]} {parts[1]}")
            kind, target = parts[2], parts[3]
            if kind not in EVENT_TYPES:
                raise ValueError(f"unknown event type {kind!r}")
            if kind in targets and target not in targets[kind]:
                raise ValueError(f"unknown target {target!r} for {kind}")
            if kind == "ACTUAL_ARRIVAL":
                if target in arrived:
                    raise ValueError(f"{target!r} has already arrived")
                arrived.add(target)
            params = {}
            for token in parts[4:]:
                key, sep, value = token.partition("=")
                if not sep or not key or key in params:
                    raise ValueError(f"bad parameter {token!r}")
                params[key] = _positive_int(int(value), key)
            if kind == "WEATHER_STOP" and "minutes" not in params:
                raise ValueError("WEATHER_STOP needs minutes=N")
        except ValueError as error:
            raise LoadError(name, line, str(error)) from None
        events.append(Event(minute, kind, target, params, len(events)))
    return tuple(events)


def load_scenario(folder):
    folder = Path(folder)
    berths = load_berths(folder / "berths.json")
    cranes = load_cranes(folder / "cranes.json", [b.id for b in berths])
    vessels = load_vessels(folder / "vessels.json")
    return Scenario(
        berths,
        cranes,
        vessels,
        load_tides(folder / "tides.csv"),
        load_events(
            folder / "events.txt", [v.id for v in vessels], [c.id for c in cranes]
        ),
    )
