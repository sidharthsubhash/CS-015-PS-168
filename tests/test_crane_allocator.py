import unittest

from port_scheduler.crane_allocator import CraneState, allocate_cranes, crane_count_for_loa

RAIL = ("C1", "C2", "C3", "C4")


class CraneAllocatorTests(unittest.TestCase):
    def test_BR09_loa_boundaries(self):
        counts = [crane_count_for_loa(x) for x in (1999, 2000, 3000, 3001)]
        self.assertEqual(counts, [2, 3, 3, 4])

    def test_BR10_block_is_contiguous(self):
        states = {c: CraneState(25) for c in RAIL}
        states["C2"].free_at = 100
        self.assertEqual(allocate_cranes(1800, RAIL, states, 0), ("C3", "C4"))

    def test_BR11_cranes_of_two_vessels_do_not_cross(self):
        states = {c: CraneState(25) for c in RAIL}
        first = allocate_cranes(1800, RAIL, states, 0)
        for c in first:
            states[c].free_at = 100
        second = allocate_cranes(1800, RAIL, states, 0)
        self.assertLess(max(map(RAIL.index, first)), min(map(RAIL.index, second)))
