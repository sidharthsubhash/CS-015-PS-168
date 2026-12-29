import tempfile
import unittest
from pathlib import Path

from tests.golden_harness import compare_case


class GoldenHarnessTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.case = Path(folder.name)
        (self.case / "input").mkdir()
        (self.case / "expected").mkdir()
        (self.case / "expected" / "a.txt").write_bytes(b"one\ntwo\n")

    def test_identical_output_passes(self):
        self.assertEqual(compare_case(self.case, lambda _: {"a.txt": "one\ntwo\n"}), [])

    def test_reports_first_different_line(self):
        problems = compare_case(self.case, lambda _: {"a.txt": "one\ntwO\n"})
        self.assertIn("line 2", problems[0])

    def test_line_ending_difference_fails(self):
        self.assertTrue(compare_case(self.case, lambda _: {"a.txt": "one\r\ntwo\r\n"}))

    def test_missing_output_fails(self):
        self.assertEqual(compare_case(self.case, lambda _: {}), ["a.txt: not produced"])


if __name__ == "__main__":
    unittest.main()
