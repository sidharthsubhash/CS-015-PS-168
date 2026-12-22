import unittest

from port_scheduler.berth_fit import (
    Segment,
    find_contiguous_free_segment,
    free_quay_segments,
    is_draft_fit,
    is_length_fit,
)


class BerthFitTests(unittest.TestCase):
    def test_BR01_exact_ten_percent_margin_passes_inclusively(self) -> None:
        self.assertTrue(is_length_fit(1000, 1100))
        self.assertFalse(is_length_fit(1000, 1099))

    def test_BR01_loa_exactly_10pct_under(self) -> None:
        self.assertTrue(is_length_fit(2000, 2200))
        self.assertEqual(
            find_contiguous_free_segment(2200, 2000),
            Segment(0, 2200),
        )

    def test_BR01_loa_rounded_up_by_one_decimetre_does_not_fit(self) -> None:
        self.assertFalse(is_length_fit(2001, 2201))
        self.assertTrue(is_length_fit(2001, 2202))

    def test_BR02_draft_fit_includes_tide_and_one_metre_margin(self) -> None:
        self.assertTrue(is_draft_fit(110, 100, 200))
        self.assertFalse(is_draft_fit(110, 100, 199))

    def test_linear_quay_uses_one_contiguous_free_segment(self) -> None:
        occupied = (Segment(0, 2000), Segment(3100, 5000))

        self.assertEqual(
            free_quay_segments(5000, occupied),
            (Segment(2000, 3100),),
        )
        self.assertEqual(
            find_contiguous_free_segment(5000, 1000, occupied),
            Segment(2000, 3100),
        )

    def test_free_lengths_cannot_be_combined_across_occupied_space(self) -> None:
        occupied = (Segment(900, 2000), Segment(2900, 4100))

        self.assertIsNone(find_contiguous_free_segment(5000, 1000, occupied))

    def test_overlapping_occupied_segments_are_rejected(self) -> None:
        with self.assertRaises(ValueError):
            free_quay_segments(5000, (Segment(0, 2000), Segment(1900, 3000)))


if __name__ == "__main__":
    unittest.main()
