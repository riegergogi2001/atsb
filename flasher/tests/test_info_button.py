# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""The (i): how it opens and closes, and that it never gets in the way of what is below it. SIMULATED stageboxes."""
import pytest

from one_click_page import box, gui, open_window  # noqa: F401 - first: the Qt platform
from PySide6.QtCore import QEvent, QPointF, Qt  # noqa: E402
from PySide6.QtGui import QEnterEvent  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QLabel  # noqa: E402

from atsb.ui.info_button import HOVER_MS, InfoButton  # noqa: E402


@pytest.fixture
def info(gui, box):  # noqa: F811
    gui.w.activateWindow()
    gui.connect(box)
    return gui.rows()["Second"].info


def words(info):
    return [x.text() for x in info.card.findChildren(QLabel)]


def test_by_mouse(gui, info):  # noqa: F811
    QTest.mouseClick(info, Qt.LeftButton)
    assert info.card.isVisible() and "Second 0.1.0" in words(info) and "Tested on" in words(info)
    assert gui.w.rect().contains(info.card.geometry())
    QTest.mouseClick(info, Qt.LeftButton)
    assert info.card is None
    QTest.mouseClick(info, Qt.LeftButton)
    QTest.mouseClick(gui.rows()["Original Behringer"], Qt.LeftButton)
    assert info.card is None and gui.rows()["Original Behringer"].radio.isChecked(), "the click elsewhere still does its work"


@pytest.mark.parametrize("key", [Qt.Key_Space, Qt.Key_Return, Qt.Key_Enter])
def test_by_keyboard(gui, info, key, box):  # noqa: F811
    info.setFocus(Qt.TabFocusReason)
    QTest.keyClick(info, key)
    assert info.card and info.hasFocus() and info.accessibleName() == "About Second 0.1.0" and "Tested on" in info.accessibleDescription()
    QTest.keyClick(info, Qt.Key_Escape)
    assert info.card is None and info.hasFocus(), "Escape closes the card and nothing else"
    QTest.keyClick(info, key)
    QTest.keyClick(info, Qt.Key_Tab)
    assert info.card is None and not box.reports


def test_by_hover(gui, info, monkeypatch):  # noqa: F811
    monkeypatch.setattr(InfoButton, "underMouse", lambda self: self is info)
    at = QPointF(5, 5)
    QApplication.sendEvent(info, QEnterEvent(at, at, at))
    assert not info.card and gui.wait(lambda: info.card is not None, HOVER_MS + 400)
    QApplication.sendEvent(info, QEvent(QEvent.Leave))
    assert info.card is None
    info.open_card()
    QApplication.sendEvent(info, QEvent(QEvent.Leave))
    assert info.card, "one that was pressed stays"


def test_every_one_has_a_name_and_can_be_reached_with_tab(gui, info):  # noqa: F811
    shown = [b for b in gui.w.home.findChildren(InfoButton) if b.isVisible()]
    assert len(shown) == 4 and len({b.accessibleName() for b in shown}) == 4 and all(b.focusPolicy() == Qt.TabFocus for b in shown)
    reached = set()
    gui.w.home.setFocus()
    for _ in range(30):
        QTest.keyClick(QApplication.focusWidget() or gui.w, Qt.Key_Tab)
        reached.add(QApplication.focusWidget())
    assert set(shown) <= reached


def test_escape_with_an_open_card_does_not_end_a_result(gui, info, box):  # noqa: F811
    gui.write("Second")
    gui.bar.info.open_card()
    QTest.keyClick(gui.w, Qt.Key_Escape)
    assert gui.bar.info.card is None and "0.1.0 written" in gui.text()


def test_the_facts_have_the_same_order_everywhere(gui, services):  # noqa: F811
    order = ["Tested on", "Power on", "Power on + MUTE ALL", "Port A green / red", "While it changes", "Sample rate", "Redundancy", "Known issue", "Live use", "By", "Newer version", "Last written from this computer"]
    from atsb.packages.registry import Registry
    from atsb.platform.paths import SOURCE
    from atsb.operations.choices import Choice
    from atsb.ui.firmware_info import firmware_info
    for p in Registry(SOURCE).firmware:
        c = Choice(p.name, p.purpose, p.device, p.version, package=p, facts=tuple(p.data["facts"].items()))
        names = [k for k, _ in firmware_info(c, (c,), "proven", "SD16", {"firmware": c.label, "version": c.version, "date": "2026-12-25"}).facts]
        assert names == sorted(names, key=order.index), p.id
