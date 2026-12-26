# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
"""Several versions of one firmware on its card: the click writes exactly the version shown. SIMULATED stageboxes."""
import json

import pytest

from one_click_page import KEY, WRITE, box, cards, gui, marked, open_window  # noqa: F401 - first: the Qt platform
from PySide6.QtCore import Qt  # noqa: E402

from conftest import placeholder_bit  # noqa: E402
from firmware_files import SD16  # noqa: E402
from atsb.operations.package_maker import make_package  # noqa: E402
from atsb.ui.one_click import State  # noqa: E402

PATTERNS = {"1.3.0": b"\x31\x30" * 128, "1.10.0": b"\x41\x10" * 128}


def add(services, folder, version, **changes):
    """Another version of ATSB for SoundGrid, with content of its own (1.2.0 is there from the start)."""
    bit = folder / f"other-{version}.bit"
    bit.write_bytes(placeholder_bit(PATTERNS.get(version, b"\x55\x11" * 128)))
    return make_package(services, bit, **({"name": "ATSB for SoundGrid", "version": version, "purpose": "For ATSB for SoundGrid",
                                           "note": f"Note of {version}"} | SD16 | changes))


@pytest.fixture
def several(gui, services, tmp_path):  # noqa: F811
    """1.2.0, 1.3.0 and 1.10.0 of ATSB for SoundGrid."""
    for version in PATTERNS:
        add(services, tmp_path, version)
    gui.connect()
    return gui


def sound_grid(gui):
    return cards(gui)["ATSB for SoundGrid"]


def pick(gui, version):
    """What the user does: open the list, take a line."""
    menu = sound_grid(gui).open_versions()
    next(a for a in menu.actions() if a.text().startswith(version)).trigger()
    menu.close()
    gui.idle()


def image(services, version):
    return services.payload(next(p for p in services.registry.local_firmware()[0]
                                 if (p.name, p.version) == ("ATSB for SoundGrid", version)))


def test_newest_first_and_chosen(several):
    c = sound_grid(several)
    assert c.choice.version == "1.10.0" and c.versions.has_list
    assert "1.10.0 (local)" in c.versions.text()
    menu = c.open_versions()
    assert [(a.text(), a.isChecked()) for a in menu.actions()] == [
        ("1.10.0 (local)\tProven", True), ("1.3.0 (local)\tProven", False), ("1.2.0 (local)\tProven", False)]
    menu.close()


def test_one_version_looks_as_before(gui):  # noqa: F811
    assert all(c.versions.text() and not c.versions.has_list and c.versions.focusPolicy() == Qt.NoFocus for c in cards(gui).values())


def test_cards_stay_equal(gui, services, tmp_path, box):  # noqa: F811
    before = {n: (c.geometry(), c.purpose.y(), gui.w.home.choices.bar.y()) for n, c in cards(gui).items()}
    add(services, tmp_path, "1.3.0")
    gui.connect()
    assert sound_grid(gui).versions.has_list
    assert {n: (c.geometry(), c.purpose.y(), gui.w.home.choices.bar.y()) for n, c in cards(gui).items()} == before


@pytest.mark.parametrize("version", ["1.2.0", "1.3.0", "1.10.0"])
def test_click_writes_the_version_shown(several, services, box, version):  # noqa: F811
    several.connect(box)
    pick(several, version)
    assert sound_grid(several).choice.version == version
    several.connect(box)
    assert sound_grid(several).choice.version == version, "a scan does not change what was chosen"
    several.write("ATSB for SoundGrid")
    expected = image(services, version)
    assert box.loaded_image(len(expected)) == expected and len(box.reports) == WRITE
    assert f"{version} written" in several.seen()
    assert services.state.device(KEY)["version"] == version


def test_way_back_needs_no_extra_step(several, box):  # noqa: F811
    several.connect(box)
    several.write("ATSB for SoundGrid")
    several.click("Done")
    several.connect(box)
    before = [c.geometry() for c in cards(several).values()]
    pick(several, "1.2.0")
    several.connect(box)
    assert [c.geometry() for c in cards(several).values()] == before, "the line about the older version fits"
    assert "Last written from this computer: 1.10.0" in sound_grid(several).info._info().text() and marked(several) == ["ATSB for SoundGrid"]
    assert sound_grid(several).choice.version == "1.2.0" and "Older than the last one written" in several.seen()
    several.write("ATSB for SoundGrid")
    assert len(box.reports) == 2 * WRITE and several.w.s.state.device(KEY)["version"] == "1.2.0"
    assert "Last written from this computer: 1.2.0" in sound_grid(several).info._info().text()


def test_way_back_with_a_box_that_is_not_there_yet(several, box):  # noqa: F811
    for key in (KEY, "SIM9"):           # which of two known stageboxes will come is not known
        several.w.s.state.set_device(key, model="behringer-sd16", firmware="ATSB for SoundGrid 1.10.0", version="1.10.0",
                                     status="written")
    several.connect()
    pick(several, "1.2.0")
    several.arm("ATSB for SoundGrid")
    several.connect(box)
    assert len(box.reports) == WRITE and several.w.s.state.device(KEY)["version"] == "1.2.0"


@pytest.mark.parametrize("card", ["ATSB for SoundGrid", "Second"])
def test_the_list_ends_a_waiting_click(several, box, card):  # noqa: F811
    several.arm(card)
    assert several.click_state.state is State.ARMED and sound_grid(several).versions.isEnabled()
    pick(several, "1.3.0")
    assert several.click_state.state is State.ENDED and "Nothing written: " in several.seen()
    several.connect(box)
    assert not box.reports and sound_grid(several).choice.version == "1.3.0"


def test_only_opening_the_list_already_ends_it(several, box):  # noqa: F811
    several.arm("ATSB for SoundGrid")
    menu = sound_grid(several).open_versions()
    several.connect(box)
    menu.close()
    assert not box.reports


def test_no_other_version_during_a_write(several, box):  # noqa: F811
    several.connect(box)
    seen = []
    several.click_state.moved.connect(lambda: seen.append(sound_grid(several).versions.isEnabled())
                                      if several.click_state.writing else None)
    several.write("ATSB for SoundGrid")
    assert seen and not any(seen)


def test_new_package_while_a_click_waits(gui, services, tmp_path, box):  # noqa: F811
    """It appears afterwards; the waiting click writes what was shown when it was made."""
    gui.arm("ATSB for SoundGrid")
    add(services, tmp_path, "1.3.0")
    gui.connect()
    assert gui.click_state.state is State.ARMED and sound_grid(gui).choice.version == "1.2.0"
    gui.connect(box)
    assert services.state.device(KEY)["version"] == "1.2.0"
    gui.click("Done")
    assert sound_grid(gui).choice.version == "1.3.0"


def test_new_package_between_the_look_and_the_click(gui, services, tmp_path, box):  # noqa: F811
    gui.connect(box)
    add(services, tmp_path, "1.3.0")
    gui.write("ATSB for SoundGrid")
    assert services.state.device(KEY)["version"] == "1.2.0", "the version that was on the page"


def test_packages_are_read_when_the_page_is_shown(gui, services, tmp_path, monkeypatch):  # noqa: F811
    gui.w.open_details()
    gui.idle()
    add(services, tmp_path, "1.3.0")
    monkeypatch.setattr(gui.w, "refresh", lambda: None)         # not by the next scan, at once
    gui.w.open_home()
    assert sound_grid(gui).choice.version == "1.3.0"


@pytest.mark.parametrize("change", ["content", "text", "removed"])
@pytest.mark.parametrize("armed", [True, False])
def test_changed_package_ends_the_click(gui, services, tmp_path, box, change, armed):  # noqa: F811
    package = sound_grid(gui).choice.package
    if not armed:
        gui.connect(box)
    else:
        gui.arm("ATSB for SoundGrid")
    if change == "content":
        add(services, tmp_path, "1.2.0", replace=True)
    elif change == "text":
        path = package.root / f"{package.id}.json"
        path.write_text(json.dumps(package.data | {"note": "Read this first"}))
    else:
        package.file.unlink()
        (package.root / f"{package.id}.json").unlink()
    if armed:
        gui.connect()
        assert gui.click_state.state is State.ENDED, "said at once, not when the stagebox comes"
        gui.connect(box)
    else:
        gui.write("ATSB for SoundGrid")
    assert not box.reports and "Nothing written: " in gui.seen() and "ATSB for SoundGrid 1.2.0" in gui.said() and gui.click_state.state is State.ENDED


def test_chosen_version_that_disappears(several, services):
    pick(several, "1.2.0")
    p = sound_grid(several).choice.package
    (p.root / f"{p.id}.json").unlink()
    several.connect()
    assert sound_grid(several).choice.version == "1.10.0"


def test_damaged_newest_leaves_the_older_ones(several, services, box):  # noqa: F811
    p = sound_grid(several).choice.package
    p.file.write_bytes(b"x")
    several.connect(box)
    assert several.button_for("ATSB for SoundGrid").accessibleName().startswith("Select file for ")
    pick(several, "1.3.0")
    several.write("ATSB for SoundGrid")
    assert services.state.device(KEY)["version"] == "1.3.0"


def test_version_changed_under_the_pressed_button(gui, services, tmp_path, box):  # noqa: F811
    """Pressed on 1.2.0, released on 1.3.0: nothing the user has seen and chosen."""
    gui.connect(box)
    b = gui.button_for("ATSB for SoundGrid")
    b.pressed.emit()
    add(services, tmp_path, "1.3.0")
    gui.connect(box)
    b.clicked.emit()
    gui.idle()
    assert not box.reports and "Nothing written: the selection changed" in gui.seen()


def test_same_version_embedded_and_local_is_one_line(several, services):
    p = next(p for p in services.registry.local_firmware()[0] if p.version == "1.3.0")
    services.registry.firmware.append(type(p)(p.data, p.root))
    several.connect()
    menu = sound_grid(several).open_versions()
    assert [a.text().split("\t")[0] for a in menu.actions()] == ["1.10.0 (local)", "1.3.0", "1.2.0 (local)"]
    menu.close()
