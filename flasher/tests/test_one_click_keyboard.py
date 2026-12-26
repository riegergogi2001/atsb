# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
"""The keyboard never writes by accident: a button that writes gets the focus only from the Tab key, and Return is not
enough. SIMULATED stageboxes."""
import pytest

from one_click_page import WRITE, box, cards, gui, open_window  # noqa: F401 - first: the Qt platform
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QAbstractButton, QApplication, QFileDialog, QMenu, QPushButton  # noqa: E402

from conftest import UPDATE  # noqa: E402
from atsb.ui.one_click import ARMED_SECONDS, State  # noqa: E402
from simulated import SimulatedStagebox  # noqa: E402

KEYS = (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space)


def press(gui, name):
    """With the mouse. “Install X”: choose X, then the button that names it."""
    b = gui.button_for(name.removeprefix("Install ")) if name.startswith("Install ") else next(b for b in gui.w.findChildren(QPushButton) if b.isVisible() and name in (b.text(), b.accessibleName()))
    QTest.mouseClick(b, Qt.LeftButton)
    gui.idle()


def writers(gui):
    """Every button whose press can write."""
    return [gui.w.home.choices.bar.write, gui.op.go]


def no_key_writes(gui, unit):
    """No writing button has the focus, and no key starts anything."""
    assert QApplication.focusWidget() not in writers(gui)
    before = len(unit.reports)
    for key in KEYS:
        QTest.keyClick(QApplication.focusWidget() or gui.w, key)
        gui.idle()
        assert len(unit.reports) == before and gui.click_state.state in (State.IDLE, State.ENDED)
        assert QApplication.focusWidget() not in writers(gui)


@pytest.fixture
def active(gui):  # noqa: F811
    gui.w.activateWindow()
    gui.wait(ms=40)
    return gui


def test_at_the_start_and_when_a_box_appears(active, box):  # noqa: F811
    no_key_writes(active, box)
    active.w.open_home()
    active.connect(box)
    no_key_writes(active, box)


@pytest.mark.parametrize("end", ["time", "other box", "file", "cancel", "done", "interrupted"])
@pytest.mark.parametrize("close", ["mouse", "escape"])
def test_after_every_end(active, box, usb, end, close):  # noqa: F811
    g, unit = active, box
    if end == "time":
        now = [1000.0]
        g.click_state._clock = lambda: now[0]
        g.arm("Second")
        now[0] += ARMED_SECONDS
        g.connect(box)
    elif end == "other box":
        g.connect(box)
        usb.devices[:] = [unit := SimulatedStagebox("SD16 03.00", serial="SIM2")]
        press(g, "Install Original Behringer")
        g.connect(unit)
    elif end == "file":
        g.connect(box)
        g.button_for("Second")
        cards(g)["Second"].choice.package.file.write_bytes(b"x")
        press(g, "Install Second")
    elif end == "cancel":
        g.arm("Second")
    else:
        g.connect(box)
        box.unplug_after = 100 if end == "interrupted" else None
        press(g, "Install Second")
        box.unplug_after, box.connected = None, True
        g.connect(box)
    assert QApplication.focusWidget() not in writers(g)
    if close == "escape" or end not in ("cancel", "done"):          # a message without a button of its own is answered by Escape
        g.w._escape()
    else:
        press(g, {"cancel": "Cancel", "done": "Done"}[end])
    g.connect(unit)
    no_key_writes(g, unit)


def test_after_another_page(active, box):  # noqa: F811
    active.connect(box)
    for page in (active.w.open_details, active.w.open_manual):
        active.button_for("ATSB for SoundGrid").setFocus(Qt.TabFocusReason)
        page()
        active.idle()
        active.w.open_home()
        active.idle()
        no_key_writes(active, box)


def test_after_choosing_a_file(active, services, factory_file, box, monkeypatch):  # noqa: F811
    """The same button turns from “Select file for” into “Write” under the finger."""
    services.original.path(UPDATE).unlink()
    active.connect(box)
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a: (str(factory_file[0]), ""))
    b = active.button_for("Original Behringer")
    b.setFocus(Qt.TabFocusReason)
    QTest.keyClick(b, Qt.Key_Space)
    active.idle()
    assert b.accessibleName() == "Write Original Behringer 3.1"
    no_key_writes(active, box)


def test_tab_and_space_write_on_purpose_and_return_does_not(active, box):  # noqa: F811
    active.connect(box)
    first = active.button_for("ATSB for SoundGrid")
    for _ in range(30):
        QTest.keyClick(QApplication.focusWidget() or active.w, Qt.Key_Tab)
        if QApplication.focusWidget() is first:
            break
    assert first.hasFocus()
    active.connect(box)
    assert first.hasFocus(), "a scan that changes nothing leaves the focus where the user put it"
    for key in (Qt.Key_Return, Qt.Key_Enter):
        QTest.keyClick(first, key)
        active.idle()
    assert not box.reports
    QTest.keyClick(first, Qt.Key_Space)
    active.idle()
    assert len(box.reports) == WRITE


ARROWS = (Qt.Key_Down, Qt.Key_Right, Qt.Key_Up, Qt.Key_Left)


def test_list_of_versions_takes_no_focus_by_mouse(active, box, services, tmp_path):  # noqa: F811
    from test_one_click_versions import add
    add(services, tmp_path, "1.3.0")
    active.connect(box)
    versions = cards(active)["ATSB for SoundGrid"].versions
    assert versions.focusPolicy() == Qt.TabFocus
    QTest.mouseClick(versions, Qt.LeftButton)
    next(m for m in active.w.findChildren(QMenu) if m.isVisible()).close()
    active.idle()
    assert not versions.hasFocus()
    no_key_writes(active, box)


def test_arrow_keys_never_lead_to_a_writing_button(active, box, services, tmp_path):  # noqa: F811
    from test_one_click_versions import add
    add(services, tmp_path, "1.3.0")
    active.connect(box)
    buttons = [b for b in active.w.home.findChildren(QAbstractButton) if b.isVisible() and b.isEnabled() and b.focusPolicy() != Qt.NoFocus
               and b not in [r.radio for r in active.rows().values()]]
    assert len(buttons) >= 8
    for b in buttons:
        for key in ARROWS:
            b.setFocus(Qt.TabFocusReason)
            QTest.keyClick(b, key)
            assert QApplication.focusWidget() is b, (b.text(), key)
    active.write("Second")
    active.connect(box)
    for key in ARROWS:
        active.w.home.choices.bar.quiet.setFocus(Qt.TabFocusReason)
        QTest.keyClick(active.w.home.choices.bar.quiet, key)
        assert QApplication.focusWidget() not in writers(active)


def chosen(gui):
    return next(n for n, r in gui.rows().items() if r.radio.isChecked())


def test_arrow_keys_on_the_dots_only_choose(active, box):  # noqa: F811
    """Tab goes to the dot of the chosen row, up and down choose. Whatever key comes next, nothing is written."""
    active.connect(box)
    for key, name in ((Qt.Key_Down, "Second"), (Qt.Key_Down, "Original Behringer"), (Qt.Key_Down, "Original Behringer"),
                      (Qt.Key_Up, "Second"), (Qt.Key_Up, "ATSB for SoundGrid"), (Qt.Key_Up, "ATSB for SoundGrid")):
        dot = active.rows()[chosen(active)].radio
        dot.setFocus(Qt.TabFocusReason)
        QTest.keyClick(dot, key)
        active.idle()
        assert chosen(active) == name and name in active.bar.write.accessibleName()
        assert QApplication.focusWidget() is active.rows()[name].radio
        no_key_writes(active, box)
        assert [n for n, r in active.rows().items() if r.radio.focusPolicy() != Qt.NoFocus] == [name]
    assert not box.reports


def test_arrow_keys_do_nothing_while_a_click_waits_or_its_result_is_shown(active, box):  # noqa: F811
    active.arm("Second")
    QTest.keyClick(active.rows()["Second"].radio, Qt.Key_Up)
    assert active.click_state.state is State.ARMED and chosen(active) == "Second"
    active.connect(box)
    QTest.keyClick(active.rows()["Second"].radio, Qt.Key_Up)
    assert "Done." in active.said() and chosen(active) == "Second" and len(box.reports) == WRITE


def test_checks_page(active, box, services, monkeypatch):  # noqa: F811
    """Its button writes too: the same rules."""
    monkeypatch.setattr(services.registry, "proven", lambda *_: False)
    active.connect(box)
    active.check("Second")
    active.read_all()
    go = active.op.go
    assert go.isEnabled()
    no_key_writes(active, box)
    go.setFocus(Qt.TabFocusReason)
    for key in (Qt.Key_Return, Qt.Key_Enter):
        QTest.keyClick(go, key)
    active.idle()
    assert not box.reports
    QTest.keyClick(go, Qt.Key_Space)
    active.idle()
    assert len(box.reports) == WRITE


def test_arrow_keys_on_the_checks_page(active, box, services, monkeypatch):  # noqa: F811
    monkeypatch.setattr(services.registry, "proven", lambda *_: False)
    active.connect(box)
    active.check("Second")
    active.read_all()
    op = active.op
    for start in (op.back, op.go, op.info):
        for key in (Qt.Key_Up, Qt.Key_Down, Qt.Key_Left, Qt.Key_Right):
            start.setFocus(Qt.TabFocusReason)
            QTest.keyClick(start, key)
            assert QApplication.focusWidget() is start, (start.accessibleName() or start.text(), key)
    assert not box.reports
