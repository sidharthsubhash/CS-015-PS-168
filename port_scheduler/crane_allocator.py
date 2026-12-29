"""Crane count, contiguity, no-crossing and breakdown replacement (BR-09 to BR-11, BR-14).

A "rail" is the tuple of crane ids that reach a berth, in rail-position order.
"""

from dataclasses import dataclass
from typing import Iterable, Mapping

REPLACEMENT_LOOKAHEAD_MINUTES = 2 * 60


@dataclass
class CraneState:
    moves_per_hour: int
    free_at: int = 0
    broken: bool = False


def crane_count_for_loa(vessel_loa_dm: int) -> int:
    """Under 200 m: 2, 200-300 m: 3, over 300 m: 4 (BR-09)."""
    if vessel_loa_dm < 2000:
        return 2
    return 3 if vessel_loa_dm <= 3000 else 4


def rail_for_berth(berths: Iterable, cranes: Iterable, berth_id: str) -> tuple[str, ...]:
    """Build a rail from loader Berth and Crane records."""
    order = {berth.id: index for index, berth in enumerate(berths)}
    target = order[berth_id]
    reaching = [c for c in cranes if order[c.first_berth] <= target <= order[c.last_berth]]
    return tuple(c.id for c in sorted(reaching, key=lambda c: (c.position, c.id)))


def allocate_cranes(
    vessel_loa_dm: int, rail: tuple[str, ...], states: Mapping[str, CraneState], minute: int
) -> tuple[str, ...]:
    """Return the first free contiguous block, or () if there is none (BR-10).

    Fixed contiguous blocks can never cross each other (BR-11).
    """
    needed = crane_count_for_loa(vessel_loa_dm)
    for start in range(len(rail) - needed + 1):
        block = rail[start : start + needed]
        if all(not states[c].broken and states[c].free_at <= minute for c in block):
            return block
    return ()


def find_replacement(
    active: tuple[str, ...],
    rail: tuple[str, ...],
    states: Mapping[str, CraneState],
    minute: int,
) -> str | None:
    """A neighbour of the block that is free within two hours (BR-14).

    Assumes a broken crane is parked clear, so it does not block the rail.
    """
    healthy = [c for c in rail if not states[c].broken]
    if active:
        low, high = healthy.index(active[0]), healthy.index(active[-1])
        options = healthy[max(low - 1, 0) : low] + healthy[high + 1 : high + 2]
    else:
        options = healthy
    latest = minute + REPLACEMENT_LOOKAHEAD_MINUTES
    ready = [c for c in options if states[c].free_at <= latest]
    return min(
        ready, key=lambda c: (max(states[c].free_at, minute), rail.index(c)), default=None
    )
