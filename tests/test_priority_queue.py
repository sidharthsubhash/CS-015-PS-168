import unittest

from port_scheduler.priority_queue import (
    PriorityClass,
    QueueEntry,
    VesselState,
    can_displace,
    effective_priority,
    order_waiting_queue,
)


class PriorityQueueTests(unittest.TestCase):
    def test_BR07_p2_is_retained_through_six_hour_boundary(self) -> None:
        start = 100
        at_boundary = QueueEntry("p2-on-time", PriorityClass.P2, 460, 0, start)
        one_minute_late = QueueEntry("p2-late", PriorityClass.P2, 461, 1, start)

        self.assertEqual(effective_priority(at_boundary), PriorityClass.P2)
        self.assertEqual(effective_priority(one_minute_late), PriorityClass.P3)

    def test_BR05_BR08_priority_precedes_arrival_and_ties_use_submission_order(
        self,
    ) -> None:
        entries = (
            QueueEntry("p3-second", PriorityClass.P3, 10, 2),
            QueueEntry("p1", PriorityClass.P1, 20, 1),
            QueueEntry("p3-first", PriorityClass.P3, 10, 0),
            QueueEntry("p2", PriorityClass.P2, 0, 3, 0),
        )

        self.assertEqual(
            [entry.vessel_id for entry in order_waiting_queue(entries)],
            ["p1", "p2", "p3-first", "p3-second"],
        )

    def test_BR06_only_pre_transit_p3_can_be_displaced_by_p1(self) -> None:
        self.assertTrue(
            can_displace(
                PriorityClass.P1, PriorityClass.P3, VesselState.ANCHORAGE
            )
        )
        self.assertFalse(
            can_displace(PriorityClass.P1, PriorityClass.P3, VesselState.TRANSIT)
        )
        self.assertFalse(
            can_displace(PriorityClass.P1, PriorityClass.P3, VesselState.MOORING)
        )
        self.assertFalse(
            can_displace(PriorityClass.P1, PriorityClass.P2, VesselState.ANCHORAGE)
        )

    def test_BR06_p1_vs_mid_mooring(self) -> None:
        self.assertFalse(
            can_displace(PriorityClass.P1, PriorityClass.P3, VesselState.MOORING)
        )
        self.assertFalse(
            can_displace(PriorityClass.P1, PriorityClass.P3, VesselState.WORKING)
        )
        self.assertFalse(
            can_displace(PriorityClass.P1, PriorityClass.P3, VesselState.COMPLETE)
        )
        self.assertFalse(
            can_displace(PriorityClass.P1, PriorityClass.P3, VesselState.DEPARTED)
        )
        self.assertTrue(
            can_displace(PriorityClass.P1, PriorityClass.P3, VesselState.SCHEDULED)
        )

    def test_BR07_p2_late_by_one_minute(self) -> None:
        start = 600
        on_time = QueueEntry("on-time", PriorityClass.P2, start + 360, 0, start)
        late = QueueEntry("late", PriorityClass.P2, start + 361, 1, start)
        early = QueueEntry("early", PriorityClass.P2, start - 1, 2, start)

        self.assertEqual(effective_priority(on_time), PriorityClass.P2)
        self.assertEqual(effective_priority(late), PriorityClass.P3)
        self.assertEqual(effective_priority(early), PriorityClass.P3)

    def test_BR08_same_minute_tie(self) -> None:
        entries = (
            QueueEntry("third", PriorityClass.P3, 120, 2),
            QueueEntry("first", PriorityClass.P3, 120, 0),
            QueueEntry("second", PriorityClass.P3, 120, 1),
        )

        self.assertEqual(
            [entry.vessel_id for entry in order_waiting_queue(entries)],
            ["first", "second", "third"],
        )

    def test_queue_requires_unique_submission_order(self) -> None:
        entries = (
            QueueEntry("one", PriorityClass.P3, 10, 0),
            QueueEntry("two", PriorityClass.P3, 10, 0),
        )

        with self.assertRaises(ValueError):
            order_waiting_queue(entries)


if __name__ == "__main__":
    unittest.main()
