# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""The revisions of a box at the top right: that of a connected stagebox is on and the others are grey; without one, each can be looked at.
SIMULATED stagebox."""
import pytest

from window_driver import open_window  # noqa: F401 - first: chooses the Qt platform; also a fixture

from simulated import SimulatedStagebox


@pytest.fixture
def gui(open_window, services):  # noqa: F811
    d = open_window(services)
    d.connect()
    d.w.home.pick_model("behringer-sd16")
    d.idle()
    return d


def buttons(gui):
    """(text, on, can be pressed) of each, None if they are not shown."""
    r = gui.w.home.header.revisions
    return [(b.text(), b.isChecked(), b.isEnabled()) for b in r.switch.buttons] if r.isVisible() else None


def test_the_connected_one_is_on_and_the_other_grey(gui):
    gui.connect(SimulatedStagebox("SD16 03.00"))
    assert buttons(gui) == [("Rev A", True, True), ("Rev B", False, False)]
    gui.shot("revision-a")
    gui.w.home.header.revisions.switch.buttons[1].click()
    gui.idle()
    assert buttons(gui) == [("Rev A", True, True), ("Rev B", False, False)] and gui.can("ATSB for SoundGrid") is not None


def test_revision_b_offers_nothing_to_write(gui):
    b = SimulatedStagebox("SD16 03.00", pid=0x00F5)
    gui.connect(b)
    assert buttons(gui) == [("Rev A", False, False), ("Rev B", True, True)]
    assert not gui.rows() and not gui.bar.write.isEnabled() and "not supported" in gui.said() and not b.reports
    gui.shot("revision-b")


def test_without_a_box_both_can_be_looked_at(gui):
    assert buttons(gui) == [("Rev A", True, True), ("Rev B", False, True)] and "Original Behringer" in gui.rows()
    gui.w.home.header.revisions.switch.buttons[1].click()
    gui.idle()
    assert buttons(gui) == [("Rev A", False, True), ("Rev B", True, True)] and not gui.rows()
    assert "No firmware for revision B yet" in gui.text() and not gui.bar.write.isEnabled()
    gui.shot("revision-b-looked-at")
    gui.connect(SimulatedStagebox("SD16 03.00"))
    assert buttons(gui)[0] == ("Rev A", True, True) and gui.rows(), "what is connected comes first"


def test_not_on_the_live_side_nor_for_an_unknown_box(gui):
    gui.w.home.open_side(1)
    gui.idle()
    assert buttons(gui) is None
    gui.w.home.open_side(0)
    gui.w.home.pick_model("midas-dl8")
    gui.idle()
    assert buttons(gui) is None
