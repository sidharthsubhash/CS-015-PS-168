import unittest

from port_scheduler.reporter import (
    Account, Assignment, Wait, anchorage_wait_report, berth_plan, format_money,
    format_time, gantt, vessel_accounts,
)


class ReporterTests(unittest.TestCase):
    def test_formats(self):
        self.assertEqual(format_time(1890), "D02 07:30")
        self.assertEqual(format_money(5), "0.05")
        self.assertEqual(format_money(-150), "-1.50")

    def test_plan_does_not_depend_on_input_order(self):
        a = Assignment("V1", "B2", 0, 120, 120, 300)
        b = Assignment("V2", "B1", 60, 180, 180, 240, ("C1", "C2"))
        self.assertEqual(berth_plan([a, b]), berth_plan([b, a]))
        self.assertTrue(berth_plan([a, b]).splitlines()[1].startswith("B1|V2|"))

    def test_gantt_bar(self):
        chart = gantt([Assignment("V1", "B1", 0, 120, 120, 241)])
        self.assertEqual(chart.splitlines()[1], "B1|V1|>>###")

    def test_wait_report_splits_tide_and_congestion(self):
        row = anchorage_wait_report([Wait("V1", 0, 1440, 180)]).splitlines()[1]
        self.assertTrue(row.endswith("|1440|180|1260"))

    def test_account_total(self):
        row = vessel_accounts([Account("V1", 10000, 200, 0, 50, 1000)]).splitlines()[1]
        self.assertEqual(row, "V1|100.00|2.00|0.00|0.50|10.00|91.50")


if __name__ == "__main__":
    unittest.main()
