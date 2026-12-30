# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""Firmware files added inside the window, and the page with all boxes. SIMULATED stageboxes, placeholder images."""
import pytest

from window_driver import open_window  # noqa: F401 - first: chooses the Qt platform; also a fixture
from PySide6.QtWidgets import QFileDialog  # noqa: E402

from conftest import UPDATE, placeholder_bit  # noqa: E402
from firmware_files import make  # noqa: E402
from invented import LanternBackend, Unit, bare_services, files  # noqa: E402, F401
from atsb.packages.levels import KNOWN, PLANNED, PROVEN, SIMULATED  # noqa: E402
from simulated import SimulatedStagebox  # noqa: E402


@pytest.fixture
def choose(monkeypatch):
    """The file dialog answers with this file."""
    seen = []

    def set_(file):
        monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a: (seen.append(a[-1]), (str(file), ""))[1])
        return seen
    return set_


@pytest.fixture
def gui(services, open_window, usb):  # noqa: F811
    usb.devices.clear()
    d = open_window(services)
    d.w.open_add_firmware()
    d.page = d.w.add_firmware
    assert d.w.pages.currentWidget() is d.page and not d.page.add.isVisible() and not d.page.form.isVisible()
    return d


def fill(page, **words):
    page.box.setCurrentIndex(words.pop("box"))
    for key, text in words.items():
        page.fields[key].setText(text)


def names(gui):
    return [c.choice.name for c in gui.w.home.choices.rows if c.isVisible()]


def test_an_image_without_a_manifest(gui, choose, tmp_path, services):
    bit = tmp_path / "top.bit"
    bit.write_bytes(placeholder_bit(b"\x42\x43" * 128))
    choose(bit)
    gui.click("Select file…")
    page = gui.page
    assert page.form.isVisible() and page.box.currentIndex() == -1, "the program never suggests a stagebox"
    assert [page.box.itemText(i) for i in range(page.box.count())] == [
        "Behringer SD16, Revision A (Xilinx FPGA)", "Behringer SD8, Revision A (Xilinx FPGA)"]
    page.fields["name"].setText("ATSB for SoundGrid")
    assert not page.add.isEnabled()
    gui.shot("add-firmware")
    fill(page, box=0, version="x", purpose="For Waves LV1", note="Mine")
    gui.click("Add")
    assert "is not a version" in gui.text() and not list(services.paths.local_firmware.iterdir())
    page.fields["version"].setText("1.4.0")
    gui.click("Add")
    p, = services.registry.local_firmware()[0]
    assert (p.name, p.version, p.device, p.note) == ("ATSB for SoundGrid", "1.4.0", "behringer-sd16", "Mine")
    assert gui.w.pages.currentWidget() is gui.w.home and names(gui) == ["ATSB for SoundGrid", "Original Behringer"]
    assert "added: ATSB for SoundGrid 1.4.0 (local)" in gui.message()
    gui.w.open_add_firmware()
    assert page.fields["name"].text() == "" and page.file is None and not page.form.isVisible(), "nothing is left over"


def test_a_known_image_and_a_package_need_no_words(gui, choose, tmp_path, services, make_services):
    known = services.registry.firmware[0]
    bit = tmp_path / "from-the-release.bit"
    known.file.rename(bit)
    try:
        choose(bit)
        gui.click("Select file…")
        assert names(gui) == ["ATSB for SoundGrid", "ATSB for AoIP", "SoundGrid for SD8", "Original Behringer"]
        assert gui.button_for("SoundGrid for SD8").accessibleName().startswith("Write ")
    finally:
        bit.rename(known.file)
    p = make(services, tmp_path, "Second", "0.1.0")
    folder = tmp_path / "from somebody"
    p.root.rename(folder)
    p.root.mkdir()
    gui.w.open_add_firmware()
    choose(folder / f"{p.id}.json")
    gui.click("Select file…")
    assert names(gui) == ["ATSB for SoundGrid", "Second", "Original Behringer"]


def test_an_official_update(gui, choose, factory_file, services):
    asked = choose(factory_file[0])
    gui.click("Select file…")
    assert "*.zip" in asked[0] and "*.bit" in asked[0] and "*.json" in asked[0]
    assert services.original.path(UPDATE).exists() and "added: Original Behringer 3.1" in gui.message()


@pytest.mark.parametrize("name, content", [("x.exe", b"MZ"), ("x.json", b"{}"), ("x.json", b"[]"), ("x.zip", b"PK"), ("x.exe", b"")])
def test_a_wrong_file_is_refused_on_the_page(gui, choose, tmp_path, services, name, content):
    (tmp_path / name).write_bytes(content)
    choose(tmp_path / name)
    gui.click("Select file…")
    assert gui.w.pages.currentWidget() is gui.page and gui.page.problem.isVisible() and not gui.page.form.isVisible()
    assert "Nothing was added" in gui.page.bar.status.accessibleName()
    assert not list(services.paths.local_firmware.iterdir()) and not list(services.paths.original_firmware.iterdir())


def test_an_image_that_is_known_already_stays_with_its_box(gui, choose, tmp_path, services):
    """The user is not asked again which stagebox it is for, so he cannot answer it wrong."""
    make(services, tmp_path, "Second", "0.1.0", device="behringer-sd8")
    choose((tmp_path / "Second-0.1.0.bit").rename(tmp_path / "renamed.bit"))
    gui.click("Select file…")
    assert names(gui) == ["ATSB for SoundGrid", "ATSB for AoIP", "SoundGrid for SD8", "Second", "Original Behringer"]


def test_the_invented_box_can_be_added_to(bare_services, open_window, choose, tmp_path):  # noqa: F811
    gui = open_window(bare_services)
    gui.w.open_add_firmware()
    asked = choose(files(tmp_path)["Own"])
    gui.click("Select file…")
    page = gui.w.add_firmware
    assert "*.lan" in asked[0] and "*.lbu" in asked[0] and page.form.isVisible()
    index = next(i for i in range(page.box.count()) if "Lantern" in page.box.itemText(i))
    fill(page, box=0, name="Own", version="0.1", purpose="Mine")
    gui.click("Add")
    assert page.problem.isVisible(), "no image of the SD16"
    page.box.setCurrentIndex(index)
    gui.click("Add")
    assert names(gui) == ["Bridge", "Mixer", "Own", "Original Lantern"]
    LanternBackend.bus.append(unit := Unit())
    gui.w._poll()
    gui.idle()
    gui.check("Own")
    gui.read_all()
    gui.start()
    assert unit.blocks


def test_all_boxes(gui, services, tmp_path):
    make(services, tmp_path, "Second", "0.1.0")
    gui.click("Back")
    gui.w.action("Supported stageboxes").trigger()
    gui.idle()
    page, text = gui.w.boxes, gui.text()
    assert gui.w.pages.currentWidget() is page
    for d in services.registry.devices:
        assert d.marketing_name in text
    assert "Second 0.1.0 (local)" in text and "Revision B (Lattice FPGA)" in text and "ATSB for SoundGrid, file not added" in text
    assert "2 models are supported, 5 more are planned." in page.bar.status.accessibleName()
    assert {services.registry.level(d) for d in services.registry.devices} == {PROVEN, KNOWN, PLANNED} and SIMULATED
    gui.shot("all-boxes")
    gui.click("Back")
    gui.w.action("Supported stageboxes").trigger()
    gui.idle()
    assert gui.w.pages.currentWidget() is page


def test_adding_never_touches_a_stagebox(gui, choose, tmp_path):
    gui.connect(box := SimulatedStagebox("SD16 03.00"))
    bit = tmp_path / "top.bit"
    bit.write_bytes(placeholder_bit(b"\x42\x43" * 128))
    choose(bit)
    gui.click("Select file…")
    fill(gui.page, box=0, name="ATSB for SoundGrid", version="1", purpose="x")
    gui.click("Add")
    assert not box.reports
