# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""The box is a part of what a press means: another one, or none, at the release writes nothing. SIMULATED stageboxes."""
import pytest

from one_click_page import box, gui, open_window  # noqa: F401 - first: the Qt platform
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

from atsb.ui.one_click import State  # noqa: E402
from simulated import SimulatedStagebox  # noqa: E402

CHANGED = "The stagebox changed. Nothing was written."
SHORT = "Nothing written: the stagebox changed"


@pytest.mark.parametrize("before, after", [("first", "other"), ("first", None)])
def test_another_box_between_press_and_release(gui, box, before, after):  # noqa: F811
    units = {"first": box, "other": SimulatedStagebox("SD16 03.00", serial="SIM2")}
    gui.connect(*([units[before]] if before else []))
    b = gui.button_for("Second")
    QTest.mousePress(b, Qt.LeftButton)
    gui.connect(*([units[after]] if after else []))
    QTest.mouseRelease(b, Qt.LeftButton)
    gui.idle()
    assert gui.click_state.state is State.ENDED and gui.click_state.outcome[1] == CHANGED and SHORT in gui.seen()
    gui.connect(*units.values())
    assert not any(u.reports for u in units.values())


def test_without_a_box_there_is_nothing_to_press(gui, box):  # noqa: F811
    """A box that comes under the finger is not written by a press that began before it was there."""
    b = gui.button_for("Second")
    QTest.mousePress(b, Qt.LeftButton)
    gui.connect(box)
    QTest.mouseRelease(b, Qt.LeftButton)
    gui.idle()
    assert not box.reports and gui.click_state.state is State.IDLE


def test_the_same_box_between_press_and_release_is_written(gui, box):  # noqa: F811
    gui.connect(box)
    b = gui.button_for("Second")
    QTest.mousePress(b, Qt.LeftButton)
    gui.connect(box)
    QTest.mouseRelease(b, Qt.LeftButton)
    gui.idle()
    assert gui.click_state.outcome[0] == "ok"


def test_a_changed_box_does_not_hide_an_interrupted_write(gui, box):  # noqa: F811
    gui.connect(box)
    box.unplug_after = 400
    gui.write("Second")
    box.unplug_after, box.connected = None, True
    gui.connect(box)
    count = len(box.reports)
    b = gui.w.home.choices.bar.write
    QTest.mousePress(b, Qt.LeftButton)
    gui.connect()
    QTest.mouseRelease(b, Qt.LeftButton)
    gui.idle()
    _, title, lines, _ = gui.click_state.outcome
    assert title.startswith("Interrupted") and lines[-1] == "The stagebox changed. Nothing more was written." and gui.again_offered()
    gui.connect(box)
    assert len(box.reports) == count
    gui.again()
    assert gui.click_state.outcome[0] == "ok"


def test_another_box_blocks_the_button_under_a_result_too(gui, box, usb):  # noqa: F811
    gui.connect(box)
    usb.busy = True
    gui.write("Second")
    usb.busy = False
    b = gui.w.home.choices.bar.write
    assert gui.click_state.state is State.ENDED and b.isEnabled()
    gui.connect(SimulatedStagebox())                # an SD8
    assert b.isVisible() and not b.isEnabled() and "Connected: Behringer SD8." in gui.behind()
    gui.connect(box)
    assert b.isEnabled() and "Connected: Behringer SD8." not in gui.behind()


def test_nothing_ends_a_write_as_unwritten(gui, box):  # noqa: F811
    gui.connect(box)
    seen = []

    def during():
        if gui.click_state.writing and not seen:
            gui.click_state.end_unwritten("The selection changed.")
            seen.append(gui.click_state.state)
    gui.click_state.moved.connect(during)
    gui.write("Second")
    assert seen == [State.WRITING] and gui.click_state.outcome[0] == "ok"


def test_a_release_counts_only_while_the_firmware_side_is_visible(gui, box):  # noqa: F811
    """The live side, or another page, comes by its key between the press and the release."""
    for leave in (gui.w.open_live, gui.w.open_details):
        gui.connect(box)
        b = gui.button_for("Second")
        QTest.mousePress(b, Qt.LeftButton)
        leave()
        b.clicked.emit()                            # as Qt does, wherever the mouse is let go
        gui.idle()
        assert not box.reports and gui.click_state.state is not State.WRITING
        gui.w.open_firmware()
        gui.idle()
        assert not box.reports and "Nothing written: the page was closed" in gui.seen()
        gui.w._escape()


def test_a_result_never_stands_beside_another_box(gui, box):  # noqa: F811
    other = SimulatedStagebox("SD16 03.00", serial="SIM2")
    gui.connect(box)
    gui.write("Second")
    gui.connect(box)
    assert "0.1.0 written" in gui.seen() and "Connected" in gui.text()
    gui.connect()
    assert "0.1.0 written" in gui.seen() and "Not connected" in gui.text()
    gui.connect(other)
    assert gui.click_state.state is State.IDLE and "written" not in gui.seen(), "the user goes on with the next box"
    assert gui.can("Second") and "Last written from this computer" not in gui.rows()["Second"].info._info().text()


def test_an_incomplete_write_does_not_stand_beside_another_box(gui, box):  # noqa: F811
    other = SimulatedStagebox("SD16 03.00", serial="SIM2")
    gui.connect(box)
    box.unplug_after = 400
    gui.write("Second")
    gui.connect(other)
    assert gui.seen() == "Incomplete: 0.1.0  Different stagebox connected" and "Not connected" in gui.text()
    assert not gui.bar.write.isEnabled() and "serial SIM2" not in gui.w.home.header.box.text()
    gui.pick_box("SIM2")
    assert gui.can("Second") and not other.reports
    box.unplug_after, box.connected = None, True
    gui.connect(box)
    assert "The last write did not complete" in gui.seen()
