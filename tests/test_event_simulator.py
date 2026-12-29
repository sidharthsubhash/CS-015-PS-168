import unittest

from port_scheduler.crane_allocator import CraneState
from port_scheduler.event_simulator import EventSimulator, Job

RAIL = ("C1", "C2", "C3", "C4")


def run(teu=850, *events):
    sim = EventSimulator({c: CraneState(25) for c in RAIL})
    job = Job("V1", 0, teu, cranes=("C1", "C2"), rail=RAIL)
    sim.start_job(job)
    for event in events:
        sim.push(*event)
    sim.run()
    return sim, job


class EventSimulatorTests(unittest.TestCase):
    def test_BR12_handling_time_rounds_up(self):
        self.assertEqual(run(870)[1].completion, 21 * 60)

    def test_BR14_replacement_and_port_delay(self):
        sim, job = run(850, (600, "CRANE_BREAKDOWN", "C2"))
        self.assertEqual(job.cranes, ("C1", "C3"))
        self.assertEqual(sim.times("V1")[2], job.completion - 1200)

    def test_BR14_breakdown_last_hour(self):
        self.assertEqual(run(850, (1190, "CRANE_BREAKDOWN", "C2"))[1].cranes, ("C1",))

    def test_BR15_weather_stop_keeps_hour_rounding(self):
        sim, job = run(870, (630, "WEATHER_STOP", 120))
        self.assertEqual(job.completion, 1380)
        self.assertEqual(sim.times("V1"), (1380, 120, 0))

    def test_BR14_BR15_weather_after_breakdown_does_not_change_rounding(self):
        for stop_at in (720, 750):
            events = ((600, "CRANE_BREAKDOWN", "C2"), (stop_at, "WEATHER_STOP", 120))
            self.assertEqual(run(850, *events)[1].completion, 1380)

    def test_BR13_bulk_berth_uses_handling_rate(self):
        sim = EventSimulator({})
        job = Job("B1", 0, 12000, bulk_rate=800)
        sim.start_job(job)
        self.assertEqual(job.completion, 15 * 60)

    def test_BR22_shift_is_excluded_from_laytime_and_allowed_once(self):
        sim = EventSimulator({c: CraneState(25) for c in RAIL})
        job = Job("V1", 0, 850, cranes=("C1", "C2"), rail=RAIL)
        sim.start_job(job)
        sim.shift_vessel(600, "V1", 60, 3, 1, cranes=("C3", "C4"), rail=RAIL)
        with self.assertRaises(ValueError):
            sim.shift_vessel(700, "V1", 60, 3, 1, cranes=("C1", "C2"), rail=RAIL)
        sim.run()
        self.assertEqual(job.completion, 1260)
        self.assertEqual(sim.shift_minutes("V1"), 60)
        self.assertEqual(sim.times("V1"), (1260, 0, 0))

    def test_BR22_only_for_a_higher_priority_class(self):
        sim, _ = two_vessels(850)
        with self.assertRaises(ValueError):
            sim.shift_vessel(600, "V1", 60, 1, 3, cranes=("C1", "C2"), rail=RAIL)


def two_vessels(second_teu, dispatch=None):
    sim = EventSimulator({c: CraneState(25) for c in RAIL}, dispatch=dispatch)
    sim.start_job(Job("V1", 0, 850, cranes=("C1", "C2"), rail=RAIL))
    sim.start_job(Job("V2", 0, second_teu, cranes=("C3", "C4"), rail=RAIL))
    return sim, sim.jobs


class SharedCraneTests(unittest.TestCase):
    def test_BR14_reserved_crane_waits_for_its_delayed_vessel(self):
        joined = []

        def watch(sim, minute):
            if "C3" in sim.jobs["V1"].cranes and not joined:
                joined.append(minute)
            if minute == 630:
                self.assertEqual(sim.cranes["C3"].free_at, sim.jobs["V1"].completion)

        sim, jobs = two_vessels(467, watch)  # V2 ends at 660
        sim.push(600, "CRANE_BREAKDOWN", "C2")
        sim.push(630, "WEATHER_STOP", 120)  # V2 now ends at 780
        sim.run()
        self.assertEqual(jobs["V2"].completion, 780)
        self.assertEqual(joined, [840])

    def test_BR14_rejected_replacement_stays_busy(self):
        sim, jobs = two_vessels(880)  # V2 ends at 1260
        sim.push(1190, "CRANE_BREAKDOWN", "C2")

        def watch(sim, minute):
            if minute == 1190:
                self.assertEqual(sim.cranes["C3"].free_at, 1260)

        sim.dispatch = watch
        sim.run()
        self.assertEqual(jobs["V1"].cranes, ("C1",))
