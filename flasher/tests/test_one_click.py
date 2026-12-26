# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
"""One click, one write: the home page of the SD16 driven without a screen on SIMULATED stageboxes."""
import pytest

from one_click_page import KEY, WRITE, box, cards, gui, marked, open_window  # noqa: F401 - first: the Qt platform
from PySide6.QtWidgets import QFileDialog  # noqa: E402

from conftest import UPDATE  # noqa: E402
from atsb.ui.one_click import ARMED_SECONDS, State  # noqa: E402
from simulated import SimulatedStagebox  # noqa: E402


def test_three_equal_choices(gui, box):
    assert list(cards(gui)) == ["ATSB for SoundGrid", "Second", "Original Behringer"]
    assert not any(map(gui.can, cards(gui))) and "Connect USB, then power on" in gui.text(), "nothing to press without a box"
    assert marked(gui) == [], "nothing is guessed"
    gui.connect(box)
    assert all(map(gui.can, cards(gui))) and "Connected" in gui.text()
    assert "Unplug all XLRs, keep USB" in gui.text() and "Keep power and USB connected" in gui.behind()
    gui.w.resize(gui.w.minimumSize())
    gui.wait(ms=40)
    cards(gui)


def test_connected_box_is_written_by_one_click(gui, box):
    gui.connect(box)
    gui.write("Second")
    assert box.restarted and len(box.reports) == WRITE
    assert "Done. Second 0.1.0 is written." in gui.said() and "291 of 291 blocks confirmed by the stagebox." in gui.said() and marked(gui) == ["Second"]
    assert gui.seen() == "0.1.0 written  Disconnect USB, then restart" and "restarts automatically" in gui.behind()
    assert not any(map(gui.can, cards(gui))), "no click while its statements are hidden"
    for _ in range(3):
        gui.connect(box)                # still in update mode, seen again and again
    assert len(box.reports) == WRITE, "one click never gives two writes"
    gui.click("Done")
    gui.connect(box)
    assert len(box.reports) == WRITE and gui.click_state.state is State.IDLE


def test_original_by_one_click(gui, box, factory_file):
    gui.connect(box)
    gui.write("Original Behringer")
    assert box.loaded_image(510716) == factory_file[1] and marked(gui) == ["Original Behringer"]


def test_armed_click_waits_for_the_box(gui, box):
    gui.arm("ATSB for SoundGrid")
    assert gui.click_state.state is State.ARMED and "Switch the stagebox off." in gui.behind() and "Waiting for the stagebox, 5:00" in gui.text()
    assert "Unplug all XLRs, keep USB" in gui.text()
    assert not any(map(gui.can, cards(gui))), "no second choice while one waits"
    gui.connect()
    assert gui.click_state.state is State.ARMED
    gui.connect(box)
    assert len(box.reports) == WRITE and "Done." in gui.said()
    gui.connect()
    gui.connect(other := SimulatedStagebox("SD16 03.00", serial="SIM2"))
    assert not other.reports


@pytest.mark.parametrize("end", ["cancel", "escape", "page", "close"])
def test_armed_click_ends(gui, box, end):
    gui.arm("ATSB for SoundGrid")
    {"cancel": lambda: gui.click("Cancel"), "escape": gui.w._escape, "page": gui.w.open_details,
     "close": gui.w.close}[end]()
    assert gui.click_state.state is State.IDLE
    if end != "close":
        gui.idle()
        gui.connect(box)
        gui.w.open_home()
        gui.idle()
    assert not box.reports


@pytest.mark.parametrize("passed, written", [(ARMED_SECONDS - 1, True), (ARMED_SECONDS, False), (ARMED_SECONDS + 60, False), (-60, False)])
def test_armed_click_times_out(gui, box, passed, written):
    now = [1000.0]
    gui.click_state._clock = lambda: now[0]
    gui.arm("ATSB for SoundGrid")
    step = max(-60, min(10, passed))             # seconds go by one after the other, as long as the computer is awake
    while step > 0 and now[0] + step < 1000 + passed:
        now[0] += step
        gui.click_state.check_time()
    now[0] = 1000 + passed
    gui.connect(box)
    assert bool(box.reports) is written
    assert written or "Nothing written: the wait timed out" in gui.seen()


def test_time_out_without_any_scan(gui):
    now = [1000.0]
    gui.click_state._clock = lambda: now[0]
    gui.arm("ATSB for SoundGrid")
    now[0] += 9e5
    assert gui.wait(lambda: gui.click_state.state is State.ENDED, 3000)


@pytest.mark.parametrize("product, pid", [("SD8  03.00", 0x00D5), ("SD16 03.00", 0x00F5), ("??", 0x00D5),
                                          ("SD16 01.02", 0x00D5)])
def test_wrong_box_ends_the_click(gui, box, product, pid):
    gui.arm("ATSB for SoundGrid")
    gui.connect(wrong := SimulatedStagebox(product, pid))
    assert gui.click_state.state is State.ENDED and gui.seen().startswith("Nothing written: ")
    gui.connect(box)
    assert not wrong.reports and not box.reports


def test_original_is_not_written_to_another_model(gui):
    """The same official file serves the SD8 too: only the click says which stagebox was meant."""
    gui.arm("Original Behringer")
    gui.connect(sd8 := SimulatedStagebox("SD8  03.00"))
    assert not sd8.reports and "Nothing written: another stagebox detected" in gui.seen() and "was selected for another model" in gui.behind()


def test_two_boxes(gui, box):
    second = SimulatedStagebox("SD16 03.00", serial="SIM2")
    gui.arm("ATSB for SoundGrid")
    gui.connect(box, second)
    assert "2 connected" in gui.text() and "Select a stagebox first" in gui.text() and gui.click_state.state is State.IDLE
    gui.connect(second)
    assert not box.reports and not second.reports, "the click has ended"
    gui.connect(box, second)
    gui.w.s.selected_key = "SIM2"
    gui.connect(box, second)
    gui.write("ATSB for SoundGrid")
    assert second.reports and not box.reports


def test_second_box_between_scan_and_click(gui, box, usb):
    gui.connect(box)
    usb.devices.append(second := SimulatedStagebox("SD16 03.00", serial="SIM2"))
    gui.write("ATSB for SoundGrid")
    assert not box.reports and not second.reports


def test_box_replaced_between_scan_and_click(gui, box, usb):
    gui.connect(box)
    usb.devices[:] = [other := SimulatedStagebox("SD16 03.00", serial="SIM2")]
    gui.write("ATSB for SoundGrid")
    assert not box.reports and not other.reports and "Nothing written: another stagebox detected" in gui.seen()


def test_waiting_does_not_fill_the_log(gui, caplog):
    """The page checks the files at every scan: the log of a report must stay readable."""
    caplog.set_level("INFO")
    for _ in range(3):
        gui.connect()
    assert not caplog.records


def test_double_click(gui, box):
    gui.connect(box)
    b = gui.button_for("ATSB for SoundGrid")
    b.click()
    b.click()
    gui.w.one_click.click(gui.w.one_click.choice, frozenset({"audio-safe", "keep-power"}), KEY)
    gui.idle()
    assert len(box.reports) == WRITE


def test_unplugged_while_writing_then_tried_again(gui, box):
    gui.w.s.state.set_device(KEY, model="behringer-sd16", firmware="Second 0.1.0", version="0.1.0", status="written")
    gui.connect(box)
    assert marked(gui) == ["Second"]
    box.unplug_after = 4000
    seen = []
    gui.click_state.moved.connect(lambda: seen.append((marked(gui), gui.w.close(), gui.text()))
                                    if gui.click_state.progress.total and gui.click_state.writing else None)
    gui.write("ATSB for SoundGrid")
    assert seen and all(m == [] and not closed and "Do not switch off" in text for m, closed, text in seen)
    assert gui.seen() == "Incomplete: 1.2.0  Unplug all XLRs, keep USB" and "update mode always remains available" in gui.behind()
    gui.connect()
    assert marked(gui) == [] and gui.seen() == "Incomplete: 1.2.0  Unplug all XLRs, keep USB"
    box.unplug_after, before = None, len(box.reports)
    gui.again()
    assert gui.click_state.state is State.ARMED and len(box.reports) == before
    box.connected = True
    gui.connect(box)
    assert "Done." in gui.said() and len(box.reports) == before + WRITE and marked(gui) == ["ATSB for SoundGrid"]


def test_try_again_is_for_the_same_box(gui, box):
    gui.connect(box)
    box.unplug_after = 100
    gui.write("ATSB for SoundGrid")
    gui.connect()
    gui.again()
    gui.connect(other := SimulatedStagebox("SD16 03.00", serial="SIM2"))
    assert not other.reports and "Nothing written: another stagebox detected" in gui.seen()


def test_interrupted_write_of_an_earlier_session(gui, box):
    gui.w.s.state.set_device(KEY, model="behringer-sd16", firmware="ATSB for SoundGrid 1.2.0", version="1.2.0", status="writing")
    gui.connect()
    assert marked(gui) == [] and gui.seen().startswith("Incomplete: ATSB for SoundGrid")
    gui.connect(box)
    assert "The last write did not complete" in gui.seen() and "Unplug all XLRs, keep USB" in gui.text()


def test_refused_before_the_first_block_keeps_the_record(gui, box, usb):
    gui.w.s.state.set_device(KEY, model="behringer-sd16", firmware="Second 0.1.0", version="0.1.0", status="written")
    gui.connect(box)
    usb.busy = True
    gui.write("ATSB for SoundGrid")
    assert "Nothing written: The stagebox is in use" in gui.seen() and marked(gui) == ["Second"] and not box.reports


def test_file_changed_or_missing(gui, box, services):
    gui.connect(box)
    package = cards(gui)["ATSB for SoundGrid"].choice.package
    original = services.original.path(UPDATE)
    for name, file in (("ATSB for SoundGrid", package.file), ("Original Behringer", original)):
        b = gui.button_for(name)
        file.write_bytes(b"x")
        b.click()                       # changed after the page was drawn: the operation refuses
        gui.idle()
        assert not box.reports and "Nothing written: " in gui.seen() and gui.click_state.state is State.ENDED
    assert gui.button_for("ATSB for SoundGrid").accessibleName().startswith("Select file for ")


def test_choose_the_original_file(gui, services, factory_file, monkeypatch, tmp_path):
    services.original.path(UPDATE).unlink()
    gui.connect()
    bad = tmp_path / "bad.exe"
    bad.write_bytes(b"MZ")
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a: (str(bad), ""))
    gui.choose_file("Original Behringer")
    assert "not a recognised factory firmware file" in gui.said() and not services.original.path(UPDATE).exists()
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a: (str(factory_file[0]), ""))
    gui.choose_file("Original Behringer")
    assert cards(gui)["Original Behringer"].choice.ready and gui.click_state.state is State.IDLE


def test_older_version_is_said_before_the_click(gui, box):
    gui.w.s.state.set_device(KEY, model="behringer-sd16", firmware="ATSB for SoundGrid 2.0", version="2.0", status="written")
    gui.connect()
    gui.connect(box)
    assert gui.seen() == "Older than the last one written  Unplug all XLRs, keep USB"
    gui.write("ATSB for SoundGrid")
    assert len(box.reports) == WRITE


def test_older_version_known_only_after_the_click(gui, box):
    for key in (KEY, "SIM9"):           # two known stageboxes: which one comes is not known
        gui.w.s.state.set_device(key, model="behringer-sd16", firmware="ATSB for SoundGrid 2.0", version="2.0", status="written")
    gui.connect()
    gui.arm("ATSB for SoundGrid")
    gui.connect(box)
    assert not box.reports and "Review, then click again: " in gui.seen() and "Replace version 2.0" in gui.behind()


def test_page_left_during_the_checks(gui, box):
    gui.connect(box)
    gui.button_for("ATSB for SoundGrid").click()
    gui.w.open_details()
    gui.idle()
    assert not box.reports and gui.click_state.state is State.IDLE


def test_nothing_else_starts_during_the_write(gui, box):
    gui.connect(box)
    seen = []
    gui.click_state.moved.connect(lambda: seen.append(any(a.isEnabled() for a in gui.w._busy))
                                    if gui.click_state.writing and gui.click_state.progress.total else None)
    gui.write("ATSB for SoundGrid")
    assert seen and not any(seen) and all(a.isEnabled() for a in gui.w._busy)


def test_unsupported_revision_has_no_button(gui):
    gui.connect(SimulatedStagebox("SD16 03.00", 0x00F5))
    assert not gui.rows() and not gui.bar.write.isEnabled() and "not supported" in gui.text()


def test_without_any_file_the_page_explains_how_to_connect(make_services, resource_copy, open_window, box, usb):  # noqa: F811
    services = make_services(root=resource_copy)
    services.registry.firmware[0].file.unlink()         # as shipped: the program holds no image
    usb.devices.clear()
    gui = open_window(services)
    for unit in ((), (box,)):
        gui.connect(*unit)
        assert all(gui.button_for(n).accessibleName().startswith("Select file for ") for n in cards(gui))
        assert "Firmware file required" in gui.text() and "“SD8/SD16 Firmware 3.1”" in gui.behind()


def test_a_short_sleep_ends_the_click(gui, box):
    now = [1000.0]
    gui.click_state._clock = lambda: now[0]
    gui.arm("ATSB for SoundGrid")
    now[0] += 60                        # far from the time limit, but the computer was not there
    gui.connect(box)
    assert not box.reports and "Nothing written: the computer was asleep" in gui.seen()


@pytest.mark.parametrize("away", ["minimised", "hidden", "dialog", "report"])
def test_click_ends_when_the_page_is_out_of_sight(gui, box, away, monkeypatch):
    from PySide6.QtCore import QEvent
    from PySide6.QtWidgets import QApplication
    gui.arm("ATSB for SoundGrid")
    if away == "minimised":
        gui.w.showMinimized()
    elif away == "hidden":
        gui.w.hide()
    elif away == "dialog":
        QApplication.sendEvent(gui.w, QEvent(QEvent.WindowBlocked))
    else:
        monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a: ("", ""))
        gui.w.action("Save diagnostic report...").trigger()
    gui.idle()
    gui.w.showNormal()
    gui.w.open_home()
    gui.connect(box)
    assert not box.reports and "Nothing written: " in gui.seen()


def test_result_survives_a_minimised_window(gui, box):
    gui.connect(box)
    gui.write("ATSB for SoundGrid")
    gui.w.showMinimized()
    gui.wait(ms=40)
    gui.w.showNormal()
    assert "Done." in gui.said()


def test_mark_says_only_what_this_computer_wrote(gui, box):
    """Another program can have written since: the card never says what is in the box."""
    gui.w.s.state.set_device(KEY, model="behringer-sd16", firmware="Second 0.1.0", version="0.1.0", status="written")
    for units in ((), (box,)):
        gui.connect(*units)
        assert marked(gui) == ["Second"]


def test_no_scan_while_another_program_writes(gui, box):
    """The lock is that of OpenStagebox Manager too."""
    with gui.w.s.lock():
        gui.connect(box)
        assert "Not connected" in gui.said()
    gui.connect(box)
    assert "Not connected" not in gui.said()


def test_original_says_that_it_updates_the_controller(gui):
    gui.connect(old := SimulatedStagebox("SD16 01.02"))
    assert gui.button_for("Original Behringer") and "Also updates the controller" in gui.seen() and "Unplug all XLRs, keep USB" in gui.text()
    gui.write("Original Behringer")
    assert old.controller and "3.1 and controller 03.00 written" in gui.seen()
    gui.click("Done")
    gui.connect(SimulatedStagebox("SD16 03.00"))
    assert "updates the controller" not in gui.said()


def test_controller_update_known_only_after_the_click(gui):
    gui.arm("Original Behringer")
    gui.connect(old := SimulatedStagebox("SD16 01.02"))
    assert not old.reports and "Review, then click again: Also updates" in gui.seen() and "Nothing was written" in gui.behind()
    gui.write("Original Behringer")
    assert old.controller


def test_hash_is_shown(gui, box):
    c = cards(gui)["ATSB for SoundGrid"]
    short = c.choice.package.sha256[:8]
    gui.w.open_details()
    tree = gui.w.details.packages
    assert any(tree.topLevelItem(i).text(3).startswith(short) for i in range(tree.topLevelItemCount()))
    gui.w.open_home()
    gui.connect(box)
    gui.write("ATSB for SoundGrid")
    assert short in gui.message()


@pytest.mark.parametrize("reports, interrupted", [(0, False), (1, True), (20, True), (100, True)])
def test_interrupted_as_soon_as_one_report_was_sent(gui, box, reports, interrupted):
    gui.w.s.state.set_device(KEY, model="behringer-sd16", firmware="Second 0.1.0", version="0.1.0", status="written")
    gui.connect(box)
    box.unplug_after = reports
    gui.write("ATSB for SoundGrid")
    assert ("Incomplete: 1.2.0" in gui.seen()) is interrupted and ("Nothing written: " in gui.seen()) is not interrupted
    assert "will not start normally" not in gui.said()
    assert marked(gui) == ([] if interrupted else ["Second"])


def test_changed_file_names_its_firmware(gui, box):
    gui.connect(box)
    gui.button_for("Second")
    cards(gui)["Second"].choice.package.file.write_bytes(b"x")
    gui.write("Second")
    assert "Second 0.1.0" in "\n".join(gui.click_state.outcome[2]) and "original" not in gui.click_state.outcome[2][-1]


def test_packages_of_the_details_are_read_again(gui, services, tmp_path):
    from firmware_files import make
    make(services, tmp_path, "Third")
    gui.w.open_details()
    gui.idle()
    tree = gui.w.details.packages
    assert "Third (local)" in [tree.topLevelItem(i).text(0) for i in range(tree.topLevelItemCount())]
