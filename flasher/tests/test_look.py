# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""What the page promises beside the firmwares: a button names what it writes, the statements stand beside it, words and colours are
used for one thing only, and the drawing of a box is data. SIMULATED stageboxes."""
import json

import pytest

from one_click_page import box, cards, gui, open_window  # noqa: F401 - first: the Qt platform
from PySide6.QtWidgets import QApplication, QLabel  # noqa: E402

from conftest import ROOT  # noqa: E402
from atsb.devices.front import FrontError, load_front, parse_front  # noqa: E402
from atsb.ui import theme  # noqa: E402
from atsb.ui.front_painter import PLAIN  # noqa: E402
from atsb.ui.front_view import FrontView  # noqa: E402
from atsb.ui.one_click import State  # noqa: E402
from atsb.ui.widgets import ElidedLabel  # noqa: E402
from simulated import SimulatedStagebox  # noqa: E402

BOXES = ROOT.parent / "boxes"


def test_the_button_names_what_it_writes_and_what_it_accepts_stands_beside_it(gui, box):  # noqa: F811
    gui.connect(box)
    for name, version in (("Second", "0.1.0"), ("ATSB for SoundGrid", "1.2.0"), ("Original Behringer", "3.1")):
        b = gui.button_for(name)
        assert b.text() == f"Write {version}" and b.accessibleName() == f"Write {name} {version}" and b.property("role") == "primary"
        assert "Unplug all XLRs, keep USB" in gui.text() and gui.rows()[name].radio.isChecked()
    b, seen = gui.button_for("ATSB for SoundGrid"), []
    gui.click_state.moved.connect(lambda: seen.append((gui.bar.words.text(), b.isVisible(), gui.bar.bar.isVisible()))
                                  if gui.click_state.writing else None)
    gui.write("ATSB for SoundGrid")
    assert set(seen) == {("Do not switch off", False, True)}
    assert not b.isVisible() and gui.bar.quiet.text() == "Done"


def test_every_button_that_writes_has_the_words_beside_it(gui, box, usb):  # noqa: F811
    """In each state: an amber button that can be pressed never stands without “Unplug all XLRs”."""
    def look():
        b = gui.bar.write
        amber = b.isVisible() and b.isEnabled() and b.property("role") == "primary"
        assert not amber or gui.bar.words.text() == "Unplug all XLRs, keep USB", gui.text()
        return amber
    assert not look()
    gui.connect(box)
    assert look()
    usb.busy = True
    gui.write("Second")
    assert look() and "Nothing written: " in gui.seen()
    usb.busy = False
    box.unplug_after = 300
    gui.again()
    box.unplug_after, box.connected = None, True
    assert look() and "Incomplete: 0.1.0" in gui.seen()
    gui.connect(box)
    assert look()
    gui.w._escape()
    gui.connect(box)
    assert look() and "The last write did not complete" in gui.text()
    gui.write("Second")
    assert not look() and "0.1.0 written" in gui.text()


def test_the_button_stays_where_it_is(gui, box):  # noqa: F811
    gui.connect(box)
    places = set()
    for name in cards(gui):
        b = gui.button_for(name)
        gui.wait(ms=30)
        places.add((b.y(), b.width(), b.mapTo(gui.w, b.rect().topRight()).x()))
    assert len(places) == 1


def test_only_a_button_that_writes_is_amber(gui, box, monkeypatch, services):  # noqa: F811
    gui.connect(box)
    monkeypatch.setattr(services.registry, "proven", lambda *_: False)
    gui.connect(box)
    b = gui.button_for("Second")
    assert b.accessibleName() == "Check Second 0.1.0…" and b.text() == "Check 0.1.0…" and b.property("role") == ""


def test_another_choice_answers_a_message_and_not_a_result(gui, box, usb):  # noqa: F811
    gui.connect(box)
    usb.busy = True
    gui.write("Second")
    assert "Nothing written: " in gui.seen() and gui.again_offered()
    gui.button_for("ATSB for SoundGrid")
    assert gui.click_state.state is State.IDLE and not gui.again_offered()
    usb.busy = False
    gui.write("ATSB for SoundGrid")
    gui.w.home.choices.choose("Second")
    assert gui.click_state.state is State.ENDED and "1.2.0 written" in gui.text()


def test_the_live_side_ends_a_waiting_click_and_keeps_a_result(gui, box):  # noqa: F811
    gui.arm("Second")
    gui.click("Live")
    gui.connect(box)
    assert gui.click_state.state is State.IDLE and not box.reports
    gui.click("Firmware")
    gui.write("Second")
    gui.click("Live")
    gui.click("Firmware")
    gui.w.open_details()
    gui.w.open_home()
    gui.idle()
    assert "0.1.0 written" in gui.text()


def test_the_map_shows_where_a_write_broke_off(gui, box):  # noqa: F811
    gui.connect(box)
    box.unplug_after = 36 * 100 + 5
    gui.write("Second")
    gui.w.open_details()
    gui.idle()
    cells = gui.w.details.map.cells
    assert (cells.done, cells.total, cells.failed) == (100, 291, True) and "100 of 291 confirmed by the stagebox, interrupted" in gui.text()


def test_the_journal_says_what_happened_once(gui, box):  # noqa: F811
    for _ in range(3):
        gui.connect(box)
    gui.write("Second")
    gui.connect()
    lines = [x.split("  ", 1)[1] for x in gui.w.journal.lines]
    assert lines.count("USB: Behringer SD16, Revision A, controller 03.00 connected") == 1 and "write requested: Second 0.1.0" in lines
    assert "writing firmware: block 1 of 291 confirmed by the stagebox" in lines and any("291 of 291" in x for x in lines)
    assert lines[-1] == "USB: Behringer SD16, Revision A, controller 03.00 disconnected"


def test_the_details_show_the_whole_log(gui, box):  # noqa: F811
    """The file of the session has every line of the journal, and the page with the details shows it while it grows."""
    import logging
    handler = logging.FileHandler(gui.w.details.log_file, encoding="utf-8")
    logging.getLogger("atsb").addHandler(handler)
    level = logging.getLogger("atsb").level
    logging.getLogger("atsb").setLevel(logging.INFO)
    try:
        gui.connect(box)
        gui.write("Second")
        gui.w.open_details()
        gui.connect()
        text = gui.w.details.log.toPlainText()
    finally:
        logging.getLogger("atsb").setLevel(level)
        logging.getLogger("atsb").removeHandler(handler)
        handler.close()
    lines = [x.split("  ", 1)[1] for x in gui.w.journal.lines]
    since = lines[next(i for i, x in enumerate(lines) if x.endswith("connected")):]
    assert "verified" not in text and "acknowledged" not in text
    assert len(since) > 6 and all(x in text for x in since), [x for x in since if x not in text]


def test_words_are_true(gui, box):  # noqa: F811
    """The memory cannot be read: a block is confirmed, never checked or read back."""
    gui.connect(box)
    gui.write("Second")
    said = "\n".join([gui.said(), *gui.w.journal.lines]).lower()
    gui.w.open_details()
    said += gui.text().lower()
    assert "confirmed" in said and not [x for x in ("read back", "verified", "blocks checked", "in the box:") if x in said]


@pytest.mark.parametrize("light", [True, False])
def test_light_and_dark(gui, box, light):  # noqa: F811
    app = QApplication.instance()
    try:
        theme.apply(app, light)
        gui.connect(box)
        assert theme.WINDOW == (theme.LIGHT if light else theme.DARK)["WINDOW"] and "{" + "TEXT}" not in app.styleSheet()
        assert gui.w.grab().toImage().pixelColor(gui.w.width() - 4, gui.w.height() // 2).lightness() > 200 if light else True
    finally:
        theme.apply(app, False)


def test_both_appearances_have_the_same_names():
    assert theme.LIGHT.keys() == theme.DARK.keys()


@pytest.mark.parametrize("size", [(720, 460), (880, 528), (1300, 850)])
def test_nothing_is_cut(gui, box, size):  # noqa: F811
    gui.w.setMinimumSize(*size)
    gui.w.resize(*size)
    for step in (gui.connect, lambda: gui.connect(box), lambda: gui.write("Second")):
        step()
        gui.wait(ms=60)
        for x in gui.w.pages.findChildren(QLabel):
            if x.isVisible() and not isinstance(x, ElidedLabel):
                assert x.width() >= x.sizeHint().width() or x.wordWrap() and x.height() >= x.heightForWidth(x.width()), x.text()
        for row in gui.rows().values():
            assert row.name.text() == row.name.accessibleName() and row.versions.text_shown() == row.versions.text()
        header = gui.w.home.header
        switch = header.switch.mapTo(gui.w, header.switch.rect().center()).x()
        assert abs(switch - gui.w.width() / 2) <= 1, "in the middle"
        table = gui.w.home.choices.table
        right = table.mapTo(gui.w, table.rect().topRight()).x()
        last = header.revisions if header.revisions.isVisible() else header.state
        assert last.mapTo(gui.w, last.rect().topRight()).x() == right == gui.w.width() - 25
        assert "…" not in header.state.text(), "the state has room beside the revisions"
        assert gui.bar.mapTo(gui.w, gui.bar.rect().bottomRight()).y() == gui.w.height() - 1


# -- drawing of a box ------------------------------------------------------------------------------

def test_every_drawing_of_the_repository():
    fronts = {p.parent.name: load_front(p) for p in BOXES.glob("*/front.json")}
    assert "behringer-sd16" in fronts
    channels = [p.channel for p in fronts["behringer-sd16"].parts if p.channel]
    assert sorted(channels) == sorted([("in", i) for i in range(1, 17)] + [("out", i) for i in range(1, 9)])


@pytest.mark.parametrize("box, inputs, outputs", [
    ("behringer-sd8", 8, 8), ("behringer-sd16", 16, 8), ("behringer-s16", 16, 8), ("behringer-s32", 32, 16),
    ("midas-dl8", 8, 8), ("midas-dl16", 16, 8), ("midas-dl32", 32, 16)])
def test_every_box_is_drawn_with_all_its_sockets(box, inputs, outputs):
    sockets = [p for p in load_front(BOXES / box / "front.json").parts if p.kind == "socket"]
    for male, count in ((False, inputs), (True, outputs)):
        assert [int(p.text.split()[-1]) for p in sockets if p.male is male] == list(range(1, count + 1))


def test_a_box_without_a_drawing_is_a_plain_body(gui):  # noqa: F811
    front = gui.w.home.front
    gui.w.s.registry.fronts["behringer-sd8"] = None
    gui.connect(SimulatedStagebox("SD16 03.00"))
    assert front._front is not PLAIN and front.accessibleName() == "Front of the Behringer SD16, power lit"
    gui.connect(SimulatedStagebox())
    assert front._front is PLAIN and front.isVisible() and "Behringer SD8" in front.accessibleName()
    gui.w.grab()


GOOD = {"width": 100, "height": 50, "parts": [{"kind": "socket", "at": [10, 10], "channel": "in", "repeat": {"count": 3, "step": [5, 0]}}]}


@pytest.mark.parametrize("damage", [
    {"width": 0}, {"width": "x"}, {"colour": "red"}, {"parts": {}}, {"parts": [{"kind": "photo", "at": [1, 1]}]},
    {"parts": [{"kind": "rect", "at": [1, 1]}]}, {"parts": [{"kind": "text", "at": [1, True], "text": "x"}]},
    {"parts": [{"kind": "lamp", "at": [1, 1], "lit": "link"}]}, {"parts": [{"kind": "lamp", "at": [1, 1], "color": "x"}]},
    {"parts": [{"kind": "lamp", "at": [1, 1], "repeat": {"count": 9999, "step": [1, 1]}}]}, {"parts": ["x"]},
    {"width": float("nan")}, {"width": 10 ** 400}, {"height": 101}, {"height": 1}, {"parts": [{"kind": "lamp", "at": [1, float("nan")]}]},
    {"parts": [{"kind": "lamp", "at": [float("inf"), 1]}]}, {"parts": [{"kind": "lamp", "at": [101, 1]}]},
    {"parts": [{"kind": "rect", "at": [1, 1, 100, 10]}]}, {"parts": [{"kind": "rect", "at": [1, 1, -1, 10]}]},
    {"parts": [{"kind": "handle", "at": [10, 10, 1e300]}]}, {"parts": [{"kind": "lamp", "at": [1, 1], "repeat": {"count": 2, "step": [1e9, 0]}}]},
    {"parts": [{"kind": "lamp", "at": [1, 1], "repeat": {"count": 2, "step": ["x", 0]}}]},
    {"parts": [{"kind": "lamp", "at": [1, 1], "repeat": {"count": 2, "step": 5}}]},
    {"parts": [{"kind": "text", "at": [1, 1], "text": "W" * 61}]}, {"parts": [{"kind": "text", "at": [1, 1], "text": "x", "size": 0}]},
    {"parts": [{"kind": "text", "at": [1, 1], "text": "x", "size": 1e7}]}, {"parts": [{"kind": "rect", "at": [1, 1, 5, 5], "round": float("nan")}]},
    {"parts": [{"kind": "panel", "at": [1, 1, 9, 9], "tone": "pink"}]}, {"parts": [{"kind": "socket", "at": [9, 9], "channel": "in", "size": 20}]},
    {"parts": [{"kind": "lamp", "at": [1, 1]}] * 501}])
def test_a_wrong_drawing_is_refused(damage, tmp_path):
    assert [p.text for p in parse_front(GOOD).parts] == ["1", "2", "3"]
    file = tmp_path / "front.json"
    file.write_text(json.dumps(GOOD | damage))
    with pytest.raises(FrontError):
        load_front(file)
    assert load_front(tmp_path / "nothing.json") is None


def test_the_holes_of_a_grille_stay_in_their_place(gui):
    """Also with cut corners: a hole beside its field would lie on the edge of the box."""
    parts = [{"kind": "panel", "at": [0, 0, 200, 100], "tone": "blue"}, {"kind": "grille", "at": [50, 20, 100, 60], "round": 23}]
    view = FrontView()
    view.show_box(parse_front({"width": 200, "height": 100, "parts": parts}), "Grille")
    view.resize(800, 400)
    picture = view.grab().toImage()
    scale = picture.width() / 200
    dark = [(x, y) for x in range(2, 198) for y in range(2, 98) if picture.pixelColor(int(x * scale), int(y * scale)).lightness() < 20]
    assert dark and all(50 <= x <= 150 and 20 <= y <= 80 for x, y in dark)
    assert not [p for p in dark if p[0] < 58 and p[1] < 28], "the corner is cut off"
