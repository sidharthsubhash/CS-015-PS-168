"""Integer-only length, draft, and contiguous quay fitting (BR-01, BR-02)."""

from dataclasses import dataclass
from typing import Iterable


def _require_nonnegative_integer(value: int, name: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"{name} must be an integer")
    if value < 0:
        raise ValueError(f"{name} cannot be negative")


def _require_positive_integer(value: int, name: str) -> None:
    _require_nonnegative_integer(value, name)
    if value == 0:
        raise ValueError(f"{name} must be positive")


@dataclass(frozen=True, order=True)
class Segment:
    """A half-open quay interval measured from its origin in decimetres."""

    start_dm: int
    end_dm: int

    def __post_init__(self) -> None:
        _require_nonnegative_integer(self.start_dm, "start_dm")
        _require_positive_integer(self.end_dm, "end_dm")
        if self.end_dm <= self.start_dm:
            raise ValueError("segment end_dm must be greater than start_dm")

    @property
    def length_dm(self) -> int:
        return self.end_dm - self.start_dm


def required_berth_length_dm(vessel_loa_dm: int) -> int:
    """Round the 10% length margin up to the next whole decimetre."""
    _require_positive_integer(vessel_loa_dm, "vessel_loa_dm")
    return (vessel_loa_dm * 11 + 9) // 10


def is_length_fit(vessel_loa_dm: int, available_length_dm: int) -> bool:
    """Apply the inclusive LOA x 1.10 <= available length rule (BR-01)."""
    _require_positive_integer(vessel_loa_dm, "vessel_loa_dm")
    _require_nonnegative_integer(available_length_dm, "available_length_dm")
    return vessel_loa_dm * 11 <= available_length_dm * 10


def is_draft_fit(
    vessel_draft_dm: int, berth_draft_dm: int, tide_level_cm: int
) -> bool:
    """Apply draft + 1 m <= berth draft + tide level using integer centimetres."""
    _require_nonnegative_integer(vessel_draft_dm, "vessel_draft_dm")
    _require_nonnegative_integer(berth_draft_dm, "berth_draft_dm")
    if isinstance(tide_level_cm, bool) or not isinstance(tide_level_cm, int):
        raise TypeError("tide_level_cm must be an integer")
    vessel_requirement_cm = (vessel_draft_dm + 10) * 10
    berth_capacity_cm = berth_draft_dm * 10 + tide_level_cm
    return vessel_requirement_cm <= berth_capacity_cm


def free_quay_segments(
    berth_length_dm: int, occupied_segments: Iterable[Segment] = ()
) -> tuple[Segment, ...]:
    """Return free half-open intervals after validating sorted occupied ranges."""
    _require_positive_integer(berth_length_dm, "berth_length_dm")
    occupied = tuple(occupied_segments)
    if any(not isinstance(segment, Segment) for segment in occupied):
        raise TypeError("occupied_segments must contain Segment values")
    occupied = tuple(sorted(occupied))
    previous_end = 0
    free: list[Segment] = []

    for segment in occupied:
        if segment.end_dm > berth_length_dm:
            raise ValueError("occupied segment extends beyond the berth")
        if segment.start_dm < previous_end:
            raise ValueError("occupied segments must not overlap")
        if segment.start_dm > previous_end:
            free.append(Segment(previous_end, segment.start_dm))
        previous_end = segment.end_dm

    if previous_end < berth_length_dm:
        free.append(Segment(previous_end, berth_length_dm))
    return tuple(free)


def find_contiguous_free_segment(
    berth_length_dm: int,
    vessel_loa_dm: int,
    occupied_segments: Iterable[Segment] = (),
) -> Segment | None:
    """Reserve the earliest contiguous free segment satisfying BR-01."""
    required_length = required_berth_length_dm(vessel_loa_dm)
    for segment in free_quay_segments(berth_length_dm, occupied_segments):
        if is_length_fit(vessel_loa_dm, segment.length_dm):
            return Segment(segment.start_dm, segment.start_dm + required_length)
    return None
