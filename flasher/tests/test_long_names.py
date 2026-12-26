# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""Names that come from a package or from a box: two of them never look the same, and none is drawn as rich text. SIMULATED
stageboxes."""
import pytest

from one_click_page import box, gui, open_window  # noqa: F401 - first: the Qt platform
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QLabel, QWidget  # noqa: E402

from firmware_files import make  # noqa: E402
from simulated import SimulatedStagebox  # noqa: E402

END = [f"ATSB for SoundGrid for the Behringer SD16 stagebox, test build {x}" for x in "AB"]
MIDDLE = [f"ATSB for SoundGrid for the first stage and for every other place where a stagebox can stand, on the {x} or in the middle, of the very same Behringer SD16 stagebox that everybody here knows since the last tour" for x in ("left", "right")]
HTML = '<b>Original</b> Behringer<br><font size="1">hidden'


@pytest.mark.parametrize("width", [820, 1200])
def test_names_that_differ_at_the_end_look_different(gui, box, services, tmp_path, width):  # noqa: F811
    for name in END:
        make(services, tmp_path, name)
    gui.w.resize(width, 600)
    gui.connect(box)
    rows = set()
    for name in END:
        b = gui.button_for(name)
        gui.wait(ms=30)
        rows.add(gui.rows()[name].name.text())
        assert gui.rows()[name].name.text().endswith(name[-3:]) and b.text() == "Write 1.2.0" and b.accessibleName() == f"Write {name} 1.2.0"
        assert not gui.rows()[name].full.isVisible() and gui.rows()[name].radio.isChecked(), "the row says which one"
    assert len(rows) == 2


@pytest.mark.parametrize("width", [820, 1200])
def test_names_that_still_read_the_same_are_shown_in_full(gui, box, services, tmp_path, width):  # noqa: F811
    for name in MIDDLE:
        make(services, tmp_path, name)
    gui.w.resize(width, 600)
    gui.connect(box)
    for name in MIDDLE:
        gui.button_for(name)
        gui.wait(ms=30)
        full = gui.rows()[name].full
        assert full.isVisible() and full.text() == name and full.height() >= full.heightForWidth(full.width())
    assert not gui.rows()["Second"].full.isVisible()


def test_what_a_click_accepts_is_never_cut(gui, box, services, tmp_path):  # noqa: F811
    """What is said before it gives way."""
    make(services, tmp_path, END[0], "1.2.3")
    services.state.set_device("SIM0000000000001", model="behringer-sd16", firmware=f"{END[0]} 2.0", version="2.0", status="interrupted")
    gui.w.resize(gui.w.minimumSize())
    for unit in ((), (box,)):
        gui.connect(*unit)
        gui.button_for(END[0])
        gui.wait(ms=30)
        words = gui.bar.words
        assert words.isVisible() and words.width() >= words.sizeHint().width(), words.text()
        assert gui.bar.write.mapTo(gui.w, gui.bar.write.rect().topRight()).x() < gui.w.width()
    assert words.text() == "Unplug all XLRs, keep USB"


def test_a_name_without_a_space_does_not_widen_the_window(gui, box, services, tmp_path):  # noqa: F811
    for x in "AB":
        make(services, tmp_path, "W" * 100 + x + "W" * 100)
    gui.w.resize(820, 600)
    gui.connect(box)
    gui.button_for("W" * 100 + "A" + "W" * 100)
    gui.wait(ms=30)
    assert gui.w.width() == 820 and gui.w.home.choices.width() <= gui.w.home.width()


def test_words_from_a_package_or_a_box_are_plain_text(gui, services, tmp_path):  # noqa: F811
    make(services, tmp_path, HTML)
    gui.connect(SimulatedStagebox("SD16 03.00", serial="<h1>BIG</h1><img src='x'>"))
    gui.button_for(HTML)
    assert all(w.textFormat() == Qt.PlainText for w in gui.w.findChildren(QLabel) if w.text())
    tips = [w.toolTip() for w in gui.w.findChildren(QWidget) if w.toolTip()]
    assert any("&lt;b&gt;Original" in t for t in tips) and any("<h1>BIG" in e for e in gui.entries()), "a menu draws plain text"
    assert all(t.startswith("<p>") and "<h1>" not in t and "<b>" not in t and "<img" not in t for t in tips)
