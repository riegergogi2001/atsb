"""The checks page and the other pages, driven without a screen on the SIMULATED stagebox. Pictures: see window_driver.py."""
import argparse
import json
import sys
from dataclasses import replace

import pytest

from window_driver import open_window  # noqa: F401 - first: chooses the Qt platform; also a fixture
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox  # noqa: E402

from firmware_files import make  # noqa: E402
from atsb import selftest  # noqa: E402
from atsb.flashing.backends import sdx_hid  # noqa: E402
from atsb.operations.base import Event  # noqa: E402
from atsb.ui import operation  # noqa: E402
from simulated import SimulatedStagebox  # noqa: E402

NAME = "ATSB for SoundGrid"


@pytest.fixture
def box():
    return SimulatedStagebox("SD16 03.00")


@pytest.fixture
def gui(services, tmp_path, open_window, usb, box):  # noqa: F811
    """An SD16 is connected, and there is a ATSB for SoundGrid image that nobody has proven."""
    make(services, tmp_path)
    usb.devices[:] = [box]
    return open_window(services)


def test_installation(gui, box):
    gui.check(NAME)
    assert "ATSB for SoundGrid 1.2.0 (local)" in gui.text() and "Note of ATSB for SoundGrid" in gui.behind()
    assert "Not proven on this stagebox" in gui.text() and "Unplug all XLRs, keep USB" in gui.text()
    for words in ("Unplug all XLRs.", "Keep power and USB connected.", "This firmware is not proven on a Behringer SD16"):
        assert words in gui.text(), "all of it stands there before the button works"
    gui.read_all()
    assert gui.op.go.isEnabled()
    states = []
    gui.w.worker.event.connect(lambda e: states.append((gui.op.back.isVisible(), gui.op.go.isVisible(), gui.w.close(), gui.op.bar.words.text()))
                               if e.critical else None)
    gui.start()
    assert box.restarted
    assert set(states) == {(False, False, False, "Do not switch off")}, "no way out while programming"
    assert all(a.isEnabled() for a in gui.w._busy), "menus are available again after the operation"
    assert "1.2.0 written" in gui.text() and "Connect AES50 port A" in gui.behind()
    gui.click("Yes")
    assert "Recorded: the stagebox starts normally." in gui.text()
    assert gui.w.s.state.device(box.info["serial_number"])["status"] == "confirmed"
    gui.click("Done")
    assert "Last written from this computer: 1.2.0" in gui.behind()


def test_it_does_not_start(gui):
    gui.check(NAME)
    gui.read_all()
    gui.start()
    gui.click("No")
    assert "It does not start" in gui.text() and "always remains available" in gui.behind() and "1. Switch the stagebox off." in gui.behind()


def test_progress(gui):
    gui.check(NAME)
    gui.op.running = True
    gui.op._progress(Event("Writing firmware", 120, 291, True))
    assert "41 %" in gui.text() and "Do not switch off" in gui.text() and "120 of 291" in gui.behind()
    gui.op.running = False


def test_blocked_then_solved(gui, usb, box):
    """The stagebox goes between the look and the press: the page waits, and says how to connect the model that was chosen."""
    usb.devices.clear()
    gui.check(NAME)
    assert "No stagebox detected" in gui.text() and "LED of port A lights red" in gui.behind()
    assert not gui.op.go.isEnabled() and gui.op._poll.isActive()
    usb.devices.append(box)
    gui.op._recheck()
    gui.idle()
    assert len(gui.op.acks) == 3 and not gui.op._poll.isActive()


def test_another_model_instead(gui, usb):
    usb.devices.clear()
    gui.check(NAME)
    usb.devices.append(sd8 := SimulatedStagebox())
    gui.op._recheck()
    gui.idle()
    assert "does not match the stagebox" in gui.text() and not gui.op.go.isEnabled() and not sd8.reports


def test_failure_page(gui, box):
    box.unplug_after = 2000
    gui.check(NAME)
    gui.read_all()
    gui.start()
    assert "Incomplete: 1.2.0" in gui.seen() and "partly written" in gui.behind() and "always remains available" in gui.behind()
    assert "written" not in gui.seen()
    gui.click("Check again")
    assert "No stagebox detected" in gui.text() and gui.op.choice.version == "1.2.0"
    box.unplug_after, box.connected = None, True
    gui.op._recheck()
    gui.idle()
    assert len(gui.op.acks) == 3 and "Unplug all XLRs." in gui.text(), "every statement again"


def test_a_double_click_does_not_write(gui, box, monkeypatch):
    """The button that writes stands where “Check …” was: it is off when the second click comes, and nothing is written by it."""
    monkeypatch.setattr(operation, "READ_MS", 1000)
    gui.check(NAME)
    gui.op.go.click()
    gui.idle()
    assert not box.reports and not gui.op.go.isEnabled() and not gui.op.running
    gui.wait(ms=400)
    assert not gui.op.go.isEnabled()
    gui.wait(gui.op.go.isEnabled, ms=3000)
    assert gui.op.go.isEnabled() and not box.reports


def test_original_that_was_never_tried(gui, services, factory_file, box):
    """An official update without a proof on this revision takes the same way."""
    devices = services.registry.devices
    untried = {"level": "simulated", "caution": "Not tried on this box yet."}
    devices[:] = [replace(d, revisions=tuple(replace(r, original=r.original and replace(r.original, **untried))
                                             for r in d.revisions)) for d in devices]
    services.original.add(factory_file[0])
    gui.connect(box)
    gui.check("Original Behringer")
    assert "Not tried on this box yet." in gui.behind()
    gui.read_all()
    gui.start()
    assert "3.1 written" in gui.seen() and box.loaded_image(510716) == factory_file[1]


def test_the_controller_update_is_said_before_and_after(gui, services, factory_file):
    """Beside the statements of the checks page, and in the result: not only behind an (i)."""
    devices = services.registry.devices
    devices[:] = [replace(d, revisions=tuple(replace(r, original=r.original and replace(r.original, level="simulated"))
                                             for r in d.revisions)) for d in devices]
    services.original.add(factory_file[0])
    gui.connect(old := SimulatedStagebox("SD16 01.02"))
    gui.check("Original Behringer")
    assert "Also updates the controller to 03.00" in gui.text() and len(gui.op.acks) == 3
    gui.read_all()
    gui.start()
    assert old.controller and gui.seen().startswith("3.1 and controller 03.00 written")


def test_documentation_is_embedded(gui):
    gui.w.action("Original firmware").trigger()
    assert "Going back" not in gui.w.way_back.text.toPlainText(), "the title stands on the page already"
    assert all(x in gui.w.way_back.text.toPlainText() for x in ("Behringer_SD8_SD16_Firmware_3_1.zip", "Rev B", "unplug all XLRs"))
    gui.click("Back")
    gui.w.action("User guide").trigger()
    gui.idle()
    assert "Before any firmware change" in gui.w.manual.text.toPlainText()
    gui.click("Back")
    gui.w.action("Details and log...").trigger()
    gui.idle()
    assert "SIMULATED session" in gui.w.details.log.toPlainText()


def test_only_about_names_people(gui, monkeypatch):
    """The developer, then every other author of the packed firmwares, each once, and the notices of the licence. No other page has a name."""
    shown = []
    monkeypatch.setattr(QMessageBox, "about", lambda *a: shown.append(a[2]))
    gui.w._about()
    credits = shown[0].split("Includes work by\n")[1].split("\n\n")[0].splitlines()
    authors = {a for p in gui.w.s.registry.firmware for a in p.data.get("authors", ())}
    assert "Developed by Rieger Gergő" in shown[0] and authors and sorted(credits) == sorted(authors - {"Rieger Gergő"})
    assert "Noncommercial" in shown[0] and shown[0].count("Required Notice:") == 2
    for page in range(gui.w.pages.count()):
        gui.w.pages.setCurrentIndex(page)
        gui.idle()
        assert not [a for a in authors if a in gui.text() + gui.behind()]


def test_details(gui, usb, monkeypatch, tmp_path):
    usb.devices.append(SimulatedStagebox("SD16 03.00", serial="SIM0000000000002"))
    gui.w.refresh()
    gui.idle()
    gui.pick_box("SIM0000000000002")
    assert gui.w.s.selected_key == "SIM0000000000002"
    gui.w.open_details()
    gui.idle()
    details = gui.w.details
    assert "none since the program was started" in gui.text()
    for name in ("Stagebox", "Packages", "Data", "Log"):
        gui.click(name)
        gui.shot(f"details-{name.lower()}")
    gui.click("Stagebox")
    assert "SIM0000000000002" in gui.text() and "confirmed block by block" in gui.text()
    gui.click("Packages")
    gui.click("Check embedded files")
    assert "intact" in gui.message() and "intact" in gui.text(), "the answer is on the page"
    gui.click("Log")
    assert "SIMULATED session" in details.log.toPlainText()
    gui.click("Copy report")
    out = tmp_path / "r.txt"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a: (str(out), ""))
    gui.click("Save report…")
    assert "SIM0000000000002" in out.read_text("utf-8")


def test_escape_leaves_the_checks_page(gui, box):
    from PySide6.QtTest import QTest
    gui.check(NAME)
    QTest.keyClick(gui.w, Qt.Key_Escape)
    gui.idle()
    assert gui.w.pages.currentWidget() is gui.w.home and not box.reports


def test_self_test_of_the_packaged_program(monkeypatch, usb, resources, tmp_path):
    """On a simulated USB port. The real one is only looked at by the finished program."""
    monkeypatch.setattr(sys, "excepthook", sys.excepthook)          # the self-test sets its own
    monkeypatch.setattr(sdx_hid, "HidApi", lambda usb_ids: usb)
    monkeypatch.setenv("ATSB_RESOURCES", str(resources))
    out = tmp_path / "result.json"
    assert selftest.run(argparse.Namespace(output=str(out), screenshots=str(tmp_path / "shots"))) == 0, out.read_text()
    if dialog := QApplication.activeModalWidget():          # its window asks for the disclaimer; outside a test its process ends
        dialog.close()
    assert "1 stagebox(es)" in json.loads(out.read_text("utf-8"))["checks"]["usb"]
    assert len(list((tmp_path / "shots").iterdir())) == 5 and not usb.devices[0].reports
