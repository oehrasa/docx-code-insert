"""Noise removal removes the marked occurrence, not every equal line."""
from insert_code_gui import _remove_noise_occurrences


def test_removes_only_the_marked_occurrence():
    lines = ["pass", "real code", "pass", "tail"]
    out = _remove_noise_occurrences(lines, [("pass", 2)])
    assert out == ["pass", "real code", "tail"]


def test_keeps_equal_lines_when_no_noise():
    lines = ["x = 1", "x = 1"]
    assert _remove_noise_occurrences(lines, []) == lines


def test_removes_each_marked_occurrence():
    lines = ["h", "h", "h"]
    assert _remove_noise_occurrences(lines, [("h", 1), ("h", 3)]) == ["h"]
