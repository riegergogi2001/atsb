# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""Which stagebox the first page shows, and which of its firmwares are written at once. SIMULATED stageboxes, the real levels."""
from dataclasses import replace

import pytest

from window_driver import open_window  # noqa: F401 - first: chooses the Qt platform; also a fixture

from PySide6.QtCore import QEvent, QPointF, Qt  # noqa: E402
from PySide6.QtGui import QMouseEvent  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from conftest import UPDATE, placeholder_bit  # noqa: E402
from firmware_files import make  # noqa: E402
from invented import LanternBackend, Unit, bare_services, files, lantern_services  # noqa: E402, F401
from atsb.operations.package_maker import make_package  # noqa: E402
from atsb.ui.one_click import State  # noqa: E402
from simulated import SimulatedStagebox  # noqa: E402


@pytest.fixture
def gui(services, open_window, usb):  # noqa: F811
    """The SD8 has its proven firmware, the SD16 has no file. Nothing connected."""
    usb.devices.clear()
    return open_window(services)


@pytest.fixture
def lantern(lantern_services, open_window):  # noqa: F811
    """The window of a program that also knows the invented box, whose three files are there. Nothing connected."""
    return open_window(lantern_services)


def cards(gui):
    return {c.choice.name: c for c in gui.w.home.choices.rows if c.isVisible()}


def scan(gui):
    gui.w._poll()
    gui.idle()


def test_every_box_gets_its_own_cards(gui, unit):
    gui.connect(unit)
    assert list(cards(gui)) == ["ATSB for SoundGrid", "ATSB for AoIP", "SoundGrid for SD8", "Original Behringer"] and gui.box_name() == "Behringer SD8"
    gui.connect(SimulatedStagebox("SD16 03.00"))
    assert list(cards(gui)) == ["ATSB for SoundGrid", "Original Behringer"] and gui.box_name() == "Behringer SD16"


def test_an_invented_box_works_like_the_real_ones(lantern):
    """Its cards, its words, its write: nothing of the page was made for it."""
    lantern.w.home.show_model("lantern-lb4")
    LanternBackend.bus.append(unit := Unit())
    scan(lantern)
    assert list(cards(lantern)) == ["Bridge", "Mixer", "Original Lantern"]
    text = lantern.said()
    assert lantern.box_name() == "Lantern LB4" and "Connected" in text
    assert not [x for x in ("Behringer", "SD16", "SD8", "port A", "ATSB for SoundGrid", "None") if x in text], text
    lantern.write("Bridge")
    assert unit.memory == LanternBackend.payload(None, files(lantern.w.s.paths.root)["Bridge"].read_bytes())
    assert "Done. Bridge 1.0 is written" in lantern.said() and "Press MENU to leave the update mode." in lantern.said()
    lantern.click("Done")
    lantern.write("Original Lantern")
    assert "Done. Original Lantern 7.0" in lantern.said()


def test_steps_and_way_back_of_the_model_on_the_page(lantern):
    lantern.w.home.show_model("lantern-lb4")
    scan(lantern)
    assert "Hold MENU." in lantern.said() and "Switch the stagebox off." not in lantern.said()
    lantern.arm("Bridge")
    assert "Waiting for the stagebox" in lantern.said() and "Connect USB when the display says LOAD." in lantern.said()
    LanternBackend.bus.append(unit := Unit())
    unit.unplug_after = 2
    scan(lantern)
    assert "Incomplete: 1.0" in lantern.seen() and "MENU always brings the update mode back." in lantern.said()


def test_only_proven_firmware_is_written_by_one_click(gui, services, tmp_path, unit):
    make(services, tmp_path, "Second", "0.1.0")
    gui.connect(box := SimulatedStagebox("SD16 03.00"))
    c = cards(gui)["Second"]
    assert gui.button_for("Second").accessibleName() == "Check Second 0.1.0…" and c.level.text() == "Test" and "not yet proven" in c.info._info().text()
    assert "Unplug all XLRs, keep USB" in gui.text() and gui.button_for("Second").property("role") != "primary"
    gui.shot("home-simulated")
    gui.check("Second")
    assert gui.w.pages.currentWidget() is gui.op and not box.reports
    assert "not proven on a Behringer SD16 of this type" in gui.text()       # its button waits: test_interface.py
    assert len(gui.op.acks) == 3
    gui.read_all()
    gui.start()
    assert box.restarted
    gui.w.open_home()
    gui.connect(unit)
    b = gui.button_for("SoundGrid for SD8")
    assert b.accessibleName() == "Write SoundGrid for SD8 1.1.1" and b.property("role") == "primary"
    gui.write("SoundGrid for SD8")
    assert unit.restarted and "Done." in gui.said()


def test_a_click_that_meets_other_hardware_than_the_proof(gui, services, monkeypatch):
    """Proven for controller 03.00. The box and the package accept another one too, and that is what comes."""
    devices = services.registry.devices
    devices[:] = [replace(d, controller_versions=("03.00", "03.01")) if d.enabled else d for d in devices]
    services.registry.firmware[0].data["controller_versions"].append("03.01")
    monkeypatch.setattr(services.registry, "proven", lambda payload, device, revision=None, controller=None:
                        controller in (None, "03.00"))
    gui.connect()
    gui.arm("SoundGrid for SD8")
    assert gui.w.one_click.state is State.ARMED
    gui.connect(box := SimulatedStagebox("SD8  03.01"))
    assert not box.reports and "Review, then click again: This firmware" in gui.seen() and "not proven" in gui.behind()
    assert gui.button_for("SoundGrid for SD8").accessibleName().startswith("Check ")


def test_several_boxes_and_one_is_picked(gui, unit):
    second = SimulatedStagebox("SD16 03.00", serial="SIM2")
    gui.connect(unit, second)
    assert "2 connected" in gui.text() and "Select a stagebox first" in gui.text() and not cards(gui)
    assert "Behringer SD16 serial SIM2" in gui.entries()
    gui.shot("home-two")
    gui.pick_box("SIM2")
    assert list(cards(gui)) == ["ATSB for SoundGrid", "Original Behringer"] and gui.w.s.selected_key == "SIM2"
    gui.pick_box("SIM0000000000001")
    gui.write("SoundGrid for SD8")
    assert unit.restarted and not second.reports


def test_picked_box_is_unplugged(gui, unit):
    """What is left is shown as what it is. The earlier choice does not come back by itself."""
    second, third = (SimulatedStagebox(serial=f"SIM{n}") for n in (2, 3))
    gui.connect(unit, second, third)
    gui.pick_box("SIM2")
    gui.connect(unit, third)
    assert "2 connected" in gui.text() and gui.w.s.selected_key is None
    gui.connect(unit, second, third)
    assert "3 connected" in gui.text() and not gui.w.home.choices.bar.write.isEnabled()


def test_two_boxes_with_the_same_number_cannot_be_picked(gui, unit):
    other = SimulatedStagebox("SD16 03.00")
    other.info["path"] = b"another port"
    gui.connect(unit, other)
    twins = [e for e in gui.w.home.header.heading.entries if "duplicate serial number" in e.more]
    assert len(twins) == 2 and not any(e.enabled for e in twins)
    gui.connect(unit, SimulatedStagebox(serial="SIM5"))
    assert gui.box_name() == "Select a stagebox" and "Select a stagebox first" in gui.text()
    assert not cards(gui) and not gui.bar.write.isVisible(), "the model does not say which of the two is meant"


def test_model_is_picked_without_a_box(gui):
    """The one with a file comes first; every supported one can be looked at."""
    assert gui.box_name() == "Behringer SD8" and "Not connected" in gui.said()
    gui.pick_box("Behringer SD16")
    assert all(gui.button_for(n).accessibleName().startswith("Select file for ") for n in cards(gui)) and gui.box_name() == "Behringer SD16"
    gui.connect(SimulatedStagebox())
    gui.connect()
    assert gui.box_name() == "Behringer SD8", "the last one that was connected stays on the page"


def test_revision_that_is_refused(gui):
    gui.connect(u := SimulatedStagebox("SD16 03.00", 0x00F5))
    assert not any(map(gui.can, cards(gui))) and not u.reports
    assert "not supported" in gui.seen()


@pytest.mark.parametrize("product, pid, problem", [("??", 0x00D5, "revision not recognised"), ("Other", 0x1234, "Unknown device")])
def test_unknown_device(gui, product, pid, problem):
    gui.connect(u := SimulatedStagebox(product, pid))
    assert problem.lower() in f"{gui.text()} {gui.seen()}".lower() and not cards(gui) and not u.reports


def test_box_that_is_only_known(gui, services):
    devices = services.registry.devices
    devices[:] = [replace(d, enabled=False, firmware_choices=(), revisions=tuple(replace(r, original=None) for r in d.revisions))
                  if d.model == "SD16" else d for d in devices]
    gui.connect(SimulatedStagebox("SD16 03.00"))
    assert "This stagebox is not supported" in gui.seen() and not cards(gui)


def test_many_firmwares(gui, services, tmp_path):
    """One row each, columns one below the other, whatever the length of the names. The version is never shortened."""
    box = SimulatedStagebox("SD16 03.00")
    for n in range(3):
        bit = tmp_path / f"{n}.bit"
        bit.write_bytes(placeholder_bit(bytes([n, 255 - n]) * 128))
        make_package(services, bit, name=f"A firmware with quite a long name, number {n}", version=f"1.{n}", purpose="x " * 20 * n + ".",
                     device="behringer-sd16", revision="A", note="n")
        gui.connect(box)
        shown = list(cards(gui).values())
        assert len(shown) == n + 3 and len({(c.x(), c.width(), c.mark.parent().x()) for c in shown}) == 1
        b = gui.button_for(f"A firmware with quite a long name, number {n}")
        assert b.accessibleName().endswith(f" 1.{n}…") and b.text() == f"Check 1.{n}…"
    gui.w.resize(gui.w.minimumSize())
    gui.wait(ms=40)
    assert all(c.width() <= gui.w.home.choices.width() for c in shown)
    b = gui.w.home.choices.bar.write
    assert b.mapTo(gui.w, b.rect().bottomRight()).x() < gui.w.width() and b.mapTo(gui.w, b.rect().bottomRight()).y() < gui.w.height()


def test_a_model_of_the_list_while_another_box_is_connected(gui, services, factory_file, unit):
    """It can be looked at. Nothing can be written from its page, and what is plugged in next comes first again."""
    services.original.add(factory_file[0])
    gui.connect(unit)
    gui.pick_box("Behringer SD16")
    assert gui.box_name() == "Behringer SD16" and "Different stagebox connected" in gui.text()
    assert not any(map(gui.can, cards(gui)))
    gui.connect(unit)
    assert gui.box_name() == "Behringer SD16", "a scan that finds the same changes nothing"
    gui.pick_box("Behringer SD8")
    assert gui.box_name() == "Behringer SD8" and gui.can("Original Behringer"), "the connected one of that model"
    gui.pick_box("Behringer SD16")
    gui.connect()
    gui.connect(unit)
    assert gui.box_name() == "Behringer SD8" and not unit.reports


def test_the_menu_has_every_model_and_says_which_have_no_firmware(gui, unit):
    """Those come last. Nothing can be written on their page, with or without another box connected."""
    assert [x for x in gui.entries() if x != "This Mac ATSB VSC"] == ["Behringer SD16", "Behringer SD8", *(f"{name} Not supported" for name in (
        "Behringer S16", "Behringer S32", "Midas DL16", "Midas DL32", "Midas DL8"))]
    gui.w.action("Supported stageboxes").trigger()
    gui.idle()
    text = gui.text()
    for word in ("Behringer SD8", "Behringer S32", "Proven", "Not supported"):
        assert word in text, word
    gui.w.open_home()
    for connected in ((), (unit,), (unit, SimulatedStagebox("SD16 03.00", serial="SIM2"))):
        gui.connect(*connected)
        for name in ("S16", "S32", "DL16", "DL32", "DL8"):
            gui.pick_box(f" {name} Not supported")
            assert gui.box_name().endswith(f" {name}") and "Not supported" in gui.text()
            assert "No firmware available for this stagebox" in gui.text() and not cards(gui) and not gui.bar.write.isVisible()
    assert not unit.reports


def test_the_mac_has_a_page_with_nothing_to_install_in_a_build_without_the_package(gui, unit, monkeypatch):
    monkeypatch.setattr("atsb.ui.home.sys.platform", "darwin")
    gui.connect(unit)
    gui.pick_box("This Mac")
    assert gui.w.pages.currentWidget() is gui.w.mac and "does not include the installer" in gui.text() and not gui.w.mac.install.isEnabled()
    gui.click("Back")
    assert gui.box_name() == "Behringer SD8" and gui.can("SoundGrid for SD8") and not unit.reports


def test_other_systems_have_no_page_for_a_mac(gui, monkeypatch):
    monkeypatch.setattr("atsb.ui.home.sys", type("Other", (), {"platform": "win32"}))
    gui.connect()
    assert not any("This Mac" in x for x in gui.entries())


def test_usb_error_is_shown(gui, monkeypatch):
    from atsb.core.errors import ManagerError

    def broken():
        raise ManagerError("USB_SUPPORT_MISSING")
    monkeypatch.setattr(gui.w.s, "scan", broken)
    scan(gui)
    assert "USB access is not available" in gui.text() and "USB error" in gui.text() and not any(map(gui.can, cards(gui)))


def test_original_file_of_another_model_is_known_here_too(gui, services, factory_file):
    """One official update serves both boxes: it is selected once."""
    services.original.add(factory_file[0], UPDATE)
    for product in ("SD8  03.00", "SD16 03.00"):
        gui.connect(SimulatedStagebox(product))
        assert gui.button_for("Original Behringer").accessibleName().startswith("Write ")


def test_a_box_is_chosen_by_its_tile(gui, unit):
    """Several boxes stand side by side, each with its serial number. A press chooses one and writes nothing."""
    second, home = SimulatedStagebox("SD16 03.00", serial="SIM2"), gui.w.home
    gui.connect(unit, second)
    tiles = [t for t in home.connected.tiles if t.isVisible()]
    assert [(t.name.accessibleName(), t.more.accessibleName()) for t in tiles] == [
        ("Behringer SD16", "serial SIM2"), ("Behringer SD8", "serial SIM0000000000001")]
    assert len({(t.width(), t.height()) for t in tiles}) == 1 and not home.front.isVisible() and not gui.bar.write.isEnabled()
    tiles[0].click()
    gui.idle()
    assert gui.w.s.selected_key == "SIM2" and home.front.isVisible() and gui.box_name() == "Behringer SD16"
    assert not unit.reports and not second.reports


def test_boxes_that_cannot_be_told_apart_have_dead_tiles(gui, unit):
    other = SimulatedStagebox("SD16 03.00")
    other.info["path"] = b"another port"
    gui.connect(unit, other)
    tiles = [t for t in gui.w.home.connected.tiles if t.isVisible()]
    assert len(tiles) == 2 and not any(t.isEnabled() for t in tiles) and gui.text().count("duplicate serial number") == 2


def test_everything_can_be_viewed_without_a_box_and_its_arrival_enables_the_button(gui, unit):
    front = gui.w.home.front
    assert front.isVisible() and front._there and "power" not in front._lit
    gui.pick_box("S32")
    assert not gui.bar.write.isVisible()
    gui.connect(unit)
    assert gui.box_name() == "Behringer SD8" and "power" in front._lit and gui.can("SoundGrid for SD8") and not unit.reports


def test_the_firmware_that_fits_is_chosen_when_the_box_arrives(gui, services, unit):
    """Not one for another revision, even if it was chosen before. Later it can be looked at, and says why it is refused."""
    data = services.registry.firmware[0].data
    assert "SD8 revision A (XC3S1400A)" in cards(gui)["SoundGrid for SD8"]._explain().text()
    before, data["controller_versions"] = data["controller_versions"], ["09.00"]
    gui.button_for("SoundGrid for SD8")
    make = services.registry.firmware
    other = type(make[0])(data | {"id": "other-1.0.0", "name": "Other", "short": "Other", "controller_versions": before}, make[0].root)
    make.append(other)
    gui.connect(unit)
    assert gui.w.home.choices._row.choice.name == "Other" and not unit.reports
    assert not gui.can("SoundGrid for SD8")
    scan(gui)
    assert gui.w.home.choices._row.choice.name == "SoundGrid for SD8", "stays where the user went"


def test_the_row_says_what_was_written_last(gui, unit):
    gui.connect(unit)
    assert "last written" not in gui.text()
    gui.write("SoundGrid for SD8")
    gui.click("Done")
    assert cards(gui)["SoundGrid for SD8"].purpose.accessibleName().endswith("last written")
    assert gui.text().count("last written") == 1


def test_the_window_opens_as_large_as_it_was_left(services, open_window, usb):  # noqa: F811
    usb.devices.clear()
    first = open_window(services)
    first.w.resize(720, 490)          # the simulated screen has no room for more
    first.w.close()
    assert services.state.setting("window_size") == [720, 490]
    second = open_window(services).w
    assert (second.width(), second.height()) == (720, 490)
    for wrong in ("x", [1], [0, 5], [True, 3], {}):
        services.state.set_setting("window_size", wrong)
        assert open_window(services).w.width() >= 720


def _tiles(gui):
    return [t for t in gui.w.home.connected.tiles if t.isVisible()]


def test_a_tile_that_becomes_another_box_picks_nothing(gui):
    """A scan may find a box between the press and the release, and all tiles move on by one."""
    a, b, c = (SimulatedStagebox(serial=s) for s in ("SIMA", "SIMB", "SIMC"))
    gui.connect(b, c)
    tile = _tiles(gui)[0]
    QTest.mousePress(tile, Qt.LeftButton)
    gui.connect(a, b, c)
    assert "SIMA" in tile.accessibleName()
    QTest.mouseRelease(tile, Qt.LeftButton)
    gui.idle()
    assert gui.w.s.selected_key is None and gui.box_name() == "Select a stagebox"
    QTest.mouseClick(_tiles(gui)[1], Qt.LeftButton)
    gui.idle()
    assert gui.w.s.selected_key == "SIMB" and "Connected, serial SIMB" in gui.text(), "the page says which one it is"


def test_the_keyboard_does_not_stay_on_a_tile_of_another_box(gui):
    a, b, c = (SimulatedStagebox(serial=s) for s in ("SIMA", "SIMB", "SIMC"))
    for before, after, at in (((b, c), (a, b, c), 0), ((a, b, c), (a, b), 2)):
        gui.connect(*before)
        tile = _tiles(gui)[at]
        tile.setFocus(Qt.TabFocusReason)
        assert gui.w.focusWidget() is tile              # of the window, also while another program is in front
        gui.connect(*before)
        assert gui.w.focusWidget() is tile, "the same boxes: it stays"
        gui.connect(*after)
        assert gui.w.focusWidget() not in gui.w.home.connected.tiles


def test_the_second_click_of_a_double_click_chooses_no_firmware(gui, unit):
    gui.connect(unit)
    row = cards(gui)["Original Behringer"]

    def send(widget, *kinds):
        at = QPointF(8, 8)
        for kind in kinds:
            QApplication.sendEvent(widget, QMouseEvent(kind, at, widget.mapToGlobal(at), Qt.LeftButton, Qt.LeftButton, Qt.NoModifier))
        return row.radio.isChecked()
    for widget in (row, row.radio):
        assert not send(widget, QEvent.MouseButtonDblClick, QEvent.MouseButtonRelease)
    assert send(row.radio, QEvent.MouseButtonPress, QEvent.MouseButtonRelease)


def test_long_serial_numbers_can_be_told_apart(gui):
    a, b = (SimulatedStagebox(serial=f"0123456789ABCDEF0123456{n}") for n in "12")
    gui.w.resize(720, 490)
    gui.connect(a, b)
    assert len({t.more.text() for t in _tiles(gui)}) == 2
    seen = set()
    for device in gui.w.home._scan[0]:
        gui.w.home.pick(device.key)
        gui.wait(ms=40)
        seen.add(gui.w.home.header.state.text())
    assert len(seen) == 2, seen


def test_the_tiles_get_narrower_with_the_window(gui, unit):
    gui.connect(unit, SimulatedStagebox(serial="SIM2"))
    for width in (1400, 720, 1100, 880):
        gui.w.setMinimumSize(0, 0)
        gui.w.resize(width, 600)
        gui.wait(ms=60)
        assert max(t.mapTo(gui.w, t.rect().topRight()).x() for t in _tiles(gui)) <= width - 24


def test_a_size_that_cannot_be_kept_does_not_stop_the_end(services, open_window, monkeypatch):  # noqa: F811
    gui = open_window(services)
    monkeypatch.setattr(services.state, "set_setting", lambda *_: (_ for _ in ()).throw(OSError("full")))
    gui.w.resize(720, 490)
    assert gui.w.close() and gui.w.worker._stopped
