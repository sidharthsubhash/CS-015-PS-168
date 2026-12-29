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
