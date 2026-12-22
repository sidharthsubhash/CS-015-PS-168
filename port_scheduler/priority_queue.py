"""Priority classification, queue ordering, and pre-transit displacement."""

from dataclasses import dataclass
from enum import Enum, IntEnum
from typing import Iterable

P2_WINDOW_MINUTES = 6 * 60


class PriorityClass(IntEnum):
    P1 = 1
    P2 = 2
    P3 = 3


class VesselState(str, Enum):
    SCHEDULED = "SCHEDULED"
    ANCHORAGE = "ANCHORAGE"
    TRANSIT = "TRANSIT"
    MOORING = "MOORING"
    WORKING = "WORKING"
    COMPLETE = "COMPLETE"
    DEPARTED = "DEPARTED"


@dataclass(frozen=True)
class QueueEntry:
    """The ordering fields needed by the priority manager."""

    vessel_id: str
    declared_priority: PriorityClass
    actual_arrival_minute: int
    submission_order: int
    p2_window_start_minute: int | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.vessel_id, str):
            raise TypeError("vessel_id must be a string")
        if not self.vessel_id.strip():
            raise ValueError("vessel_id cannot be empty")
        if not isinstance(self.declared_priority, PriorityClass):
            raise TypeError("declared_priority must be a PriorityClass")
        _require_nonnegative_integer(
            self.actual_arrival_minute, "actual_arrival_minute"
        )
        _require_nonnegative_integer(self.submission_order, "submission_order")
        if self.declared_priority is PriorityClass.P2:
            if self.p2_window_start_minute is None:
                raise ValueError("P2 entries require p2_window_start_minute")
        elif self.p2_window_start_minute is not None:
            raise ValueError("only P2 entries may have a P2 window start")
        if self.p2_window_start_minute is not None:
            _require_nonnegative_integer(
                self.p2_window_start_minute, "p2_window_start_minute"
            )


def _require_nonnegative_integer(value: int, name: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"{name} must be an integer")
    if value < 0:
        raise ValueError(f"{name} cannot be negative")


def effective_priority(entry: QueueEntry) -> PriorityClass:
    """Downgrade a P2 arriving outside its six-hour window to P3 (BR-07)."""
    if entry.declared_priority is not PriorityClass.P2:
        return entry.declared_priority

    window_start = entry.p2_window_start_minute
    if window_start is None:
        raise ValueError("P2 entries require p2_window_start_minute")
    window_end = window_start + P2_WINDOW_MINUTES
    if window_start <= entry.actual_arrival_minute <= window_end:
        return PriorityClass.P2
    return PriorityClass.P3


def order_waiting_queue(entries: Iterable[QueueEntry]) -> tuple[QueueEntry, ...]:
    """Order by effective priority, actual arrival, then file submission order."""
    queue = tuple(entries)
    if any(not isinstance(entry, QueueEntry) for entry in queue):
        raise TypeError("entries must contain QueueEntry values")
    orders = [entry.submission_order for entry in queue]
    if len(orders) != len(set(orders)):
        raise ValueError("submission_order values must be unique")

    return tuple(
        sorted(
            queue,
            key=lambda entry: (
                effective_priority(entry),
                entry.actual_arrival_minute,
                entry.submission_order,
            ),
        )
    )


def can_displace(
    requesting_priority: PriorityClass,
    incumbent_priority: PriorityClass,
    incumbent_state: VesselState,
) -> bool:
    """Only a P1 can displace a P3 that has not started transit (BR-06, D-06)."""
    if not isinstance(requesting_priority, PriorityClass):
        raise TypeError("requesting_priority must be a PriorityClass")
    if not isinstance(incumbent_priority, PriorityClass):
        raise TypeError("incumbent_priority must be a PriorityClass")
    if not isinstance(incumbent_state, VesselState):
        raise TypeError("incumbent_state must be a VesselState")

    return (
        requesting_priority is PriorityClass.P1
        and incumbent_priority is PriorityClass.P3
        and incumbent_state in {VesselState.SCHEDULED, VesselState.ANCHORAGE}
    )
