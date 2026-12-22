import unittest

from port_scheduler.tide import (
    TIDE_TABLE_HOURS,
    TideTable,
    TidalWindow,
    earliest_feasible_transit_start,
    is_transit_feasible,
    required_tide_level_cm,
    tidal_windows,
)


def make_tide_table(changes: dict[int, int]) -> TideTable:
    levels = [160] * TIDE_TABLE_HOURS
    for hour, level in changes.items():
        levels[hour] = level
    return TideTable(tuple(levels))


class TideTests(unittest.TestCase):
    def test_BR02_required_level_uses_integer_centimetres(self) -> None:
        self.assertEqual(required_tide_level_cm(120, 100), 300)

    def test_BR03_deep_vessel_waits_until_the_required_level_is_met(self) -> None:
        required = required_tide_level_cm(111, 100)
        low_tide = make_tide_table({7: 209, 8: 209})
        qualifying_tide = make_tide_table({7: 210, 8: 210})

        self.assertEqual(required, 210)
        self.assertFalse(is_transit_feasible(low_tide, required, 420))
        self.assertTrue(is_transit_feasible(qualifying_tide, required, 420))

    def test_BR04_transit_just_fits_two_qualifying_hours(self) -> None:
        tide = make_tide_table({7: 240, 8: 240})

        self.assertEqual(earliest_feasible_transit_start(tide, 230, 420), 420)
        self.assertTrue(is_transit_feasible(tide, 230, 420))

    def test_BR04_transit_just_fits(self) -> None:
        tide = make_tide_table({6: 200, 7: 240, 8: 240, 9: 160})

        self.assertEqual(earliest_feasible_transit_start(tide, 230, 0), 420)
        self.assertTrue(is_transit_feasible(tide, 230, 420))
        self.assertFalse(is_transit_feasible(tide, 230, 421))
        self.assertIsNone(earliest_feasible_transit_start(tide, 230, 421))

    def test_BR04_transit_cannot_overlap_the_first_low_tide_minute(self) -> None:
        tide = make_tide_table({7: 240, 8: 240})

        self.assertFalse(is_transit_feasible(tide, 230, 450))
        self.assertIsNone(earliest_feasible_transit_start(tide, 230, 421))

    def test_tidal_windows_are_half_open_and_merge_adjacent_hours(self) -> None:
        tide = make_tide_table({7: 230, 8: 240, 9: 230})

        self.assertEqual(
            tidal_windows(tide, 230),
            (TidalWindow(start_minute=420, end_minute=600),),
        )
        self.assertEqual(tide.level_at_minute(599), 230)
        self.assertEqual(tide.level_at_minute(600), 160)

    def test_table_requires_fourteen_days_of_hourly_levels(self) -> None:
        with self.assertRaises(ValueError):
            TideTable((0, 1))


if __name__ == "__main__":
    unittest.main()
