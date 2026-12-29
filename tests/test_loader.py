import json
import tempfile
import unittest
from pathlib import Path

from port_scheduler.loader import LoadError, load_scenario, parse_time

BERTH = dict(id="B1", length_m=300, draft_m=12.5, allowed_cargo_types=["container"],
             type="linear", rail_positions=[1, 2])
CRANE = dict(id="C1", moves_per_hour=25, first_berth="B1", last_berth="B1", position=1)
VESSEL = dict(id="V1", name="Asha", loa_m=199.9, draft_m=11.2, cargo_type="container",
              quantity=500, priority="P3", eta="D01 06:00", laytime_hours=24, grt=30000)
TIDES = "day,hour,level_m\n" + "".join(
    f"{d},{h},2.4\n" for d in range(1, 15) for h in range(24))


class LoaderTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.dir = Path(folder.name)
        self.write("berths.json", json.dumps([BERTH]))
        self.write("cranes.json", json.dumps([CRANE]))
        self.write("vessels.json", json.dumps([VESSEL]))
        self.write("tides.csv", TIDES)
        self.write("events.txt", "D01 06:00 ACTUAL_ARRIVAL V1\n")

    def write(self, name, text):
        (self.dir / name).write_text(text, encoding="utf-8")

    def assert_rejected(self, name, line):
        with self.assertRaises(LoadError) as caught:
            load_scenario(self.dir)
        self.assertEqual((caught.exception.filename, caught.exception.line), (name, line))

    def test_units_are_exact_integers(self):
        scenario = load_scenario(self.dir)
        self.assertEqual(scenario.vessels[0].loa_dm, 1999)
        self.assertEqual(scenario.berths[0].draft_dm, 125)
        self.assertEqual(scenario.tides.hourly_levels_cm[0], 240)
        self.assertEqual(scenario.events[0].minute, 360)

    def test_parse_time(self):
        self.assertEqual(parse_time("D02 07:30"), 1890)
        with self.assertRaises(ValueError):
            parse_time("D00 07:30")

    def test_bad_second_vessel_reports_its_line(self):
        bad = dict(VESSEL, id="V2", loa_m=-1)
        self.write("vessels.json", f"[\n{json.dumps(VESSEL)},\n{json.dumps(bad)}\n]")
        self.assert_rejected("vessels.json", 3)

    def test_duplicate_id(self):
        self.write("berths.json", f"[\n{json.dumps(BERTH)},\n{json.dumps(BERTH)}\n]")
        self.assert_rejected("berths.json", 3)

    def test_bulk_berth_without_handling_rate(self):
        bulk = dict(BERTH, allowed_cargo_types=["coal"])
        self.write("berths.json", json.dumps([bulk]))
        self.assert_rejected("berths.json", 1)

    def test_container_berth_with_handling_rate(self):
        self.write("berths.json", json.dumps([dict(BERTH, handling_rate=500)]))
        self.assert_rejected("berths.json", 1)

    def test_mixed_berth_with_handling_rate(self):
        mixed = dict(BERTH, allowed_cargo_types=["container", "coal"], handling_rate=500)
        self.write("berths.json", json.dumps([mixed]))
        self.assertEqual(load_scenario(self.dir).berths[0].handling_rate, 500)

    def test_unknown_berth_reports_crane_line(self):
        bad = dict(CRANE, id="C2", last_berth="B9")
        self.write("cranes.json", f"[\n{json.dumps(CRANE)},\n{json.dumps(bad)}\n]")
        self.assert_rejected("cranes.json", 3)

    def test_reversed_crane_range(self):
        self.write("berths.json", json.dumps([BERTH, dict(BERTH, id="B2")]))
        bad = dict(CRANE, first_berth="B2", last_berth="B1")
        self.write("cranes.json", json.dumps([bad]))
        self.assert_rejected("cranes.json", 1)

    def test_too_precise_length(self):
        self.write("vessels.json", json.dumps([dict(VESSEL, loa_m=199.95)]))
        self.assert_rejected("vessels.json", 1)

    def test_p2_without_window(self):
        self.write("vessels.json", json.dumps([dict(VESSEL, priority="P2")]))
        self.assert_rejected("vessels.json", 1)

    def test_tide_gap(self):
        self.write("tides.csv", TIDES.replace("1,1,2.4\n", ""))
        self.assert_rejected("tides.csv", 3)

    def test_unknown_event_target(self):
        self.write("events.txt", "# comment\nD01 06:00 ACTUAL_ARRIVAL V9\n")
        self.assert_rejected("events.txt", 2)


if __name__ == "__main__":
    unittest.main()
