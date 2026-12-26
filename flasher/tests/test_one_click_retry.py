# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
"""A button writes only what the page shows at that moment: “Try again”, new packages and choices that disappear.
SIMULATED stageboxes."""
import pytest

from one_click_page import KEY, box, cards, gui, open_window  # noqa: F401 - first: the Qt platform
from PySide6.QtCore import QEvent  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from atsb.ui.one_click import State  # noqa: E402
from test_one_click_versions import add, image, pick, several, sound_grid  # noqa: E402, F401


def remove(package):
    package.file.unlink()
    (package.root / f"{package.id}.json").unlink()


@pytest.fixture
def broken(several, box, request):  # noqa: F811
    """1.3.0 taken from the list and clicked, and the write failed: before the first block, or in the middle."""
    several.connect(box)
    pick(several, "1.3.0")
    box.unplug_after = getattr(request, "param", 200)
    several.write("ATSB for SoundGrid")
    box.unplug_after, box.connected = None, True
    several.connect(box)
    assert several.again_offered()
    return several


@pytest.mark.parametrize("broken", [0, 200], indirect=True)
def test_card_stays_on_the_version_of_try_again(broken, services, tmp_path, box):  # noqa: F811
    c = sound_grid(broken)
    assert c.choice.version == "1.3.0" and not c.versions.isEnabled()
    add(services, tmp_path, "1.11.0")
    broken.connect(box)
    assert c.choice.version == "1.3.0" and not c.versions.isEnabled() and "ATSB for SoundGrid 1.3.0" in broken.said()
    broken.again()
    expected = image(services, "1.3.0")
    assert box.loaded_image(len(expected)) == expected and services.state.device(KEY)["version"] == "1.3.0"


def test_newest_unpicked_version_is_kept_too(several, services, tmp_path, box):  # noqa: F811
    several.connect(box)
    box.unplug_after = 200
    several.write("ATSB for SoundGrid")
    box.unplug_after, box.connected = None, True
    add(services, tmp_path, "1.11.0")
    several.connect(box)
    assert sound_grid(several).choice.version == "1.10.0" and "Incomplete: 1.10.0" in several.seen()
    several.w._escape()
    assert sound_grid(several).choice.version == "1.11.0"


@pytest.mark.parametrize("scanned", [True, False])
@pytest.mark.parametrize("change", ["removed", "content"])
def test_try_again_ends_with_its_package(broken, services, tmp_path, box, change, scanned):  # noqa: F811
    before = len(box.reports)
    remove(sound_grid(broken).choice.package)
    if change == "content":
        add(services, tmp_path, "1.3.0", note="another file")
        p = next(p for p in services.registry.local_firmware()[0] if p.version == "1.3.0")
        p.file.write_bytes(b"x")
    if scanned:
        broken.connect(box)
    else:
        broken.again()
    assert not broken.again_offered() and len(box.reports) == before
    assert "It cannot be written again" in broken.said() and "ATSB for SoundGrid 1.3.0" in broken.said()
    assert "Incomplete: 1.3.0" in broken.seen(), "what happened is still said"


def test_failures_name_the_version(several, box):  # noqa: F811
    several.arm("ATSB for SoundGrid")
    several.click_state.disarm("The wait timed out.")
    assert "ATSB for SoundGrid 1.10.0" in "\n".join(several.click_state.outcome[2])
    several.connect(box)
    box.unplug_after = 0
    several.write("ATSB for SoundGrid")
    assert "ATSB for SoundGrid 1.10.0" in "\n".join(several.click_state.outcome[2])


def test_new_package_is_in_the_list_and_said_behind_the_i(gui, services, tmp_path, box):  # noqa: F811
    c = sound_grid(gui)
    before = {n: (x.geometry(), gui.w.home.choices.bar.geometry()) for n, x in cards(gui).items()}
    assert not c.versions.has_list
    add(services, tmp_path, "1.3.0")
    gui.connect()
    assert c.choice.version == "1.3.0" and c.versions.has_list
    assert {n: (x.geometry(), gui.w.home.choices.bar.geometry()) for n, x in cards(gui).items()} == before, "nothing jumps"
    pick(gui, "1.2.0")
    add(services, tmp_path, "1.10.0")
    gui.connect()
    assert c.choice.version == "1.2.0" and "Newer version: 1.10.0" in c.info._info().text()
    assert "Newer version" not in cards(gui)["Second"].info._info().text()


def test_version_does_not_move_under_the_mouse(gui, services, tmp_path, box):  # noqa: F811
    gui.connect(box)
    c = sound_grid(gui)
    from PySide6.QtCore import Qt
    c.setAttribute(Qt.WA_UnderMouse, True)
    add(services, tmp_path, "1.3.0")
    gui.connect(box)
    assert c.choice.version == "1.2.0" and "Newer version: 1.3.0" in c.info._info().text()
    c.setAttribute(Qt.WA_UnderMouse, False)
    QApplication.sendEvent(c, QEvent(QEvent.Leave))
    gui.connect(box)
    assert c.choice.version == "1.3.0"


def test_choice_that_disappeared_does_not_come_back(several, services, tmp_path):  # noqa: F811
    pick(several, "1.3.0")
    remove(sound_grid(several).choice.package)
    several.connect()
    assert sound_grid(several).choice.version == "1.10.0"
    add(services, tmp_path, "1.3.0")
    several.connect()
    assert sound_grid(several).choice.version == "1.10.0"


def test_line_of_an_old_list(several, services, tmp_path):  # noqa: F811
    menu = sound_grid(several).open_versions()
    remove(next(p for p in services.registry.local_firmware()[0] if p.version == "1.3.0"))
    next(a for a in menu.actions() if a.text().startswith("1.3.0")).trigger()
    menu.close()
    add(services, tmp_path, "1.3.0")
    several.connect()
    assert sound_grid(several).choice.version == "1.10.0" and several.click_state.state is State.IDLE
