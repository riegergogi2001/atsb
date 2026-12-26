# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""The S32 in the real window: only its original without a manifest, the page of a Test for a firmware, what comes after a write.
SIMULATED hardware only."""
from pathlib import Path

import pytest

from window_driver import open_window  # noqa: F401 - first: chooses the Qt platform; also a fixture

from PySide6.QtWidgets import QFileDialog

from atsb.packages.registry import Registry
from atsb.platform.paths import SOURCE
from s32_box import SimulatedS32, combined_parts, official, package, s32_root, s32_services, s32_unit, s32_usb  # noqa: F401
from simulated import SimulatedStagebox


@pytest.fixture
def gui(s32_services, s32_usb, open_window):  # noqa: F811
    window = open_window(s32_services)
    window.usb = s32_usb
    return window


def write(gui, name):
    gui.check(name)
    gui.read_all()
    gui.start()


def test_without_a_manifest_it_offers_only_the_original(gui, s32_unit):  # noqa: F811
    gui.connect(s32_unit)
    assert gui.box_name() == "Behringer S32" and list(gui.rows()) == ["Original Behringer"]
    assert "Behringer S32 Not supported" not in gui.entries() and "never written a real S32" in gui.said()
    gui.connect(SimulatedS32(pid=0x00D6))
    assert "This stagebox is not supported" in gui.said() and not gui.rows() and not gui.bar.write.isEnabled()
    assert not s32_unit.reports


def test_the_original_is_a_test_and_says_what_comes_after(gui, s32_unit, s32_services, official):  # noqa: F811
    s32_services.original.add(official)
    gui.connect(s32_unit)
    assert gui.button_for("Original Behringer").accessibleName().startswith("Check ") and not s32_unit.reports, "no one click"
    write(gui, "Original Behringer")
    assert "Disconnect USB, then switch off and on" in gui.seen() and "3.1 written" in gui.seen() and len(s32_unit.blocks) == 291


def test_a_firmware_is_a_test_too(gui, s32_unit, s32_services, tmp_path):  # noqa: F811
    package(s32_services, tmp_path, combined_parts(), "SoundGrid and AoIP")
    gui.connect(s32_unit)
    assert set(gui.rows()) == {"SoundGrid and AoIP", "Original Behringer"}
    write(gui, "SoundGrid and AoIP")
    assert s32_unit.blocks and not s32_unit.restarted and "written" in gui.seen()


def test_it_asks_for_the_official_update_first(gui, s32_unit, s32_services, tmp_path, official, monkeypatch):  # noqa: F811
    package(s32_services, tmp_path, combined_parts(), "SoundGrid and AoIP")
    Path(s32_services.original.path("behringer-s32-3.1")).unlink()
    asked = []
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a: (asked.append(a), (str(official), ""))[1])
    gui.connect(s32_unit)
    button = gui.button_for("SoundGrid and AoIP")
    gui.shot("s32-needs-the-official-file")
    assert button.text() == "Select file…" and "Needs the official file" in gui.text() and "Official file required" in gui.said()
    gui.choose_file("SoundGrid and AoIP")
    gui.idle()
    assert asked[0][1] == "Select S32 Firmware 3.1" and "*.zip" in asked[0][3] and "Needs the official file" not in gui.text()
    assert gui.button_for("SoundGrid and AoIP").text().startswith("Check ") and not s32_unit.reports, "the same file is the way back"
    write(gui, "SoundGrid and AoIP")
    assert s32_unit.blocks and "written" in gui.seen()


def test_after_an_interrupted_write_the_window_says_to_write_again(gui, s32_unit, s32_services, tmp_path):  # noqa: F811
    package(s32_services, tmp_path, combined_parts(), "SoundGrid and AoIP")
    gui.connect(s32_unit)
    s32_unit.unplug_after = 100
    write(gui, "SoundGrid and AoIP")
    assert "Incomplete" in gui.said() and "Write it again before you use the stagebox" in gui.said() and "will not start" not in gui.said()


def test_the_next_unit_without_a_serial_number_has_no_history(gui, s32_services, tmp_path):  # noqa: F811
    package(s32_services, tmp_path, combined_parts(), "SoundGrid and AoIP")
    first, second = SimulatedS32(serial=""), SimulatedS32(serial="")
    gui.connect(first)
    write(gui, "SoundGrid and AoIP")
    gui.w.operation.leave()
    gui.idle()
    assert "last written" in gui.text()
    gui.connect()
    assert "last written" not in gui.text()
    gui.connect(second)
    assert "last written" not in gui.text() and "Incomplete" not in gui.said() and not second.reports


def test_an_sd16_keeps_its_page_beside_it(gui, s32_unit):  # noqa: F811
    gui.connect(SimulatedStagebox("SD16 03.00"), s32_unit)
    assert not gui.bar.write.isEnabled() and "2 connected" in gui.text()
    gui.connect(SimulatedStagebox("SD16 03.00"))
    assert gui.box_name() == "Behringer SD16" and not s32_unit.reports


def test_a_program_without_images_does_not_begin_with_it(open_window, s32_services, s32_usb, monkeypatch):  # noqa: F811
    """No box connected and no file there: the page is that of a proven box, although the S32 comes first by its name."""
    monkeypatch.setattr(s32_services, "registry", Registry(SOURCE, s32_services.registry.local))
    s32_usb.devices.clear()
    gui = open_window(s32_services)
    assert gui.box_name() == "Behringer SD16"
