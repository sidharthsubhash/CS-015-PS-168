"""Deterministic text reports. Takes finished results and schedules nothing.

Layouts are provisional until the organisers' expected files are known.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Assignment:
    vessel_id: str
    berth_id: str
    entry_start: int
    all_fast: int
    work_start: int
    completion: int
    cranes: tuple = ()


@dataclass(frozen=True)
class Wait:
    vessel_id: str
    arrival: int
    entry_start: int
    tide_blocked_minutes: int  # D-09, computed by the simulator


@dataclass(frozen=True)
class Account:
    """All amounts in paise. despatch is a credit; rebate is subtracted."""

    vessel_id: str
    berth_hire: int
    overstay: int = 0
    demurrage: int = 0
    despatch: int = 0
    rebate: int = 0

    @property
    def total(self):
        return (
            self.berth_hire + self.overstay + self.demurrage
            - self.despatch - self.rebate
        )


def format_time(minute):
    day, rest = divmod(minute, 1440)
    hour, mins = divmod(rest, 60)
    return f"D{day + 1:02d} {hour:02d}:{mins:02d}"


def format_money(paise):
    sign = "-" if paise < 0 else ""
    rupees, rest = divmod(abs(paise), 100)
    return f"{sign}{rupees}.{rest:02d}"


def _lines(rows):
    return "".join("|".join(str(cell) for cell in row) + "\n" for row in rows)


def berth_plan(assignments):
    rows = [("BERTH", "VESSEL", "ENTRY", "ALL_FAST", "WORK_START", "COMPLETION", "CRANES")]
    for a in sorted(assignments, key=lambda a: (a.berth_id, a.entry_start, a.vessel_id)):
        times = (a.entry_start, a.all_fast, a.work_start, a.completion)
        rows.append(
            (a.berth_id, a.vessel_id, *map(format_time, times), ",".join(a.cranes) or "-")
        )
    return _lines(rows)


def gantt(assignments, slot_minutes=60):
    """One row per assignment: '>' entry and mooring, '#' cargo work."""
    if not assignments:
        return ""
    origin = min(a.entry_start for a in assignments) // slot_minutes * slot_minutes
    out = [f"START {format_time(origin)} SLOT {slot_minutes}m\n"]
    for a in sorted(assignments, key=lambda a: (a.berth_id, a.entry_start, a.vessel_id)):
        first = (a.entry_start - origin) // slot_minutes
        work = (a.work_start - origin) // slot_minutes
        end = -((origin - a.completion) // slot_minutes)  # ceiling division
        bar = " " * first + ">" * (work - first) + "#" * (end - work)
        out.append(f"{a.berth_id}|{a.vessel_id}|{bar}\n")
    return "".join(out)


def anchorage_wait_report(waits):
    rows = [("VESSEL", "ARRIVAL", "ENTRY", "WAIT_MIN", "TIDE_MIN", "CONGESTION_MIN")]
    for w in sorted(waits, key=lambda w: (w.arrival, w.vessel_id)):
        total = w.entry_start - w.arrival
        rows.append(
            (w.vessel_id, format_time(w.arrival), format_time(w.entry_start),
             total, w.tide_blocked_minutes, total - w.tide_blocked_minutes)
        )
    return _lines(rows)


def vessel_accounts(accounts):
    rows = [("VESSEL", "BERTH_HIRE", "OVERSTAY", "DEMURRAGE", "DESPATCH", "REBATE", "TOTAL")]
    for a in sorted(accounts, key=lambda a: a.vessel_id):
        amounts = (a.berth_hire, a.overstay, a.demurrage, a.despatch, a.rebate, a.total)
        rows.append((a.vessel_id, *map(format_money, amounts)))
    return _lines(rows)


def write_report(path, text):
    """Fixed encoding and newlines so Windows and Linux give identical bytes."""
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)
