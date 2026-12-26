# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""The time that a write still takes, as the bar says it."""
from window_driver import open_window  # noqa: F401 - first: chooses the Qt platform

from atsb.ui.write_bar import Pace  # noqa: E402


def test_time_left():
    now = [100.0]
    pace = Pace(lambda: now[0])
    assert pace.left(0, 0) == "" and pace.left(1, 201) == ""
    now[0] += 1
    assert pace.left(11, 201) == "", "too early to say"
    now[0] += 9
    assert pace.left(101, 201) == "0:10"
    now[0] += 10
    assert pace.left(201, 201) == "0:00"


def test_a_second_part_starts_anew():
    now = [0.0]
    pace = Pace(lambda: now[0])
    pace.left(0, 100)
    now[0] = 50
    assert pace.left(50, 100) == "0:50"
    assert pace.left(0, 40) == ""
    now[0] = 60
    assert pace.left(10, 40) == "0:30"
    assert pace.left(0, 0) == "" and pace.left(20, 40) == "", "another write"


def test_no_block_no_time():
    now = [0.0]
    pace = Pace(lambda: now[0])
    pace.left(5, 100)
    now[0] = 30
    assert pace.left(5, 100) == ""
