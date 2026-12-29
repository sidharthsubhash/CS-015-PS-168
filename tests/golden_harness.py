"""Byte-exact golden comparison.

Case layout: tests/golden/<case>/input/ and tests/golden/<case>/expected/.
A runner takes the input folder and returns {filename: report_text}.
"""

from pathlib import Path


def compare_case(case_dir, runner):
    """Return a list of mismatch messages; an empty list means a pass."""
    case_dir = Path(case_dir)
    expected = {p.name: p.read_bytes() for p in (case_dir / "expected").iterdir()}
    actual = {
        name: text.encode("utf-8")
        for name, text in runner(case_dir / "input").items()
    }
    problems = []
    for name in sorted(expected.keys() | actual.keys()):
        if name not in actual:
            problems.append(f"{name}: not produced")
        elif name not in expected:
            problems.append(f"{name}: unexpected output")
        elif actual[name] != expected[name]:
            want = expected[name].splitlines(keepends=True)
            got = actual[name].splitlines(keepends=True)
            line = next(
                (i for i, (w, g) in enumerate(zip(want, got)) if w != g),
                min(len(want), len(got)),
            )
            problems.append(
                f"{name}: line {line + 1}: expected {want[line:line + 1]}, "
                f"got {got[line:line + 1]}"
            )
    return problems
