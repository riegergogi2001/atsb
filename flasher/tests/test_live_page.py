# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""The live side of the window with none, one, two and eight SIMULATED boxes."""
import pytest

from window_driver import open_window  # noqa: F401 - first: chooses the Qt platform; also a fixture
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QInputDialog  # noqa: E402

from atsb.live import web_source  # noqa: E402
from atsb.ui import live_page  # noqa: E402
from atsb.live.web_source import WebSource  # noqa: E402
from atsb.ui.front_view import SEGMENTS, level_text, lit_segments  # noqa: E402
from atsb.ui.live_page import ALL, NOTHING, ONE  # noqa: E402
from simulated_web import WebBox, WebNetwork  # noqa: E402


@pytest.fixture
def live(services, open_window, usb, monkeypatch):  # noqa: F811
    """Opens the window on a network with these boxes. The live side is not open yet."""
    monkeypatch.setattr(web_source, "GONE", 0.6)
    monkeypatch.setattr(web_source, "RETRY", 0.2)
    monkeypatch.setattr(web_source, "SEARCH_EVERY", 0.4)
    monkeypatch.setattr(web_source, "SEARCH_FOUND", 0.6)
    usb.devices.clear()

    def start(*boxes, open_=True):
        d = open_window(services)
        d.page, d.net = d.w.home.live, WebNetwork(*boxes)
        d.page.web = WebSource(services.state, "behringer-sd16", "SD16", d.net.fetch, d.net.ports)
        d.page.sources = [d.page.web]
        if open_:
            d.click("Live")
            assert d.wait(lambda: len(d.page._boxes) == len(boxes) and d.page.web.searched, 5000)
            d.wait(ms=150)
        return d
    return start


def title(d):
    return d.w.home.header.box.text()


def test_the_network_is_only_used_while_the_live_side_is_visible(live):
    d = live(box := WebBox(), open_=False)
    d.wait(ms=300)
    assert not d.net.tried
    d.click("Live")
    assert d.wait(lambda: d.page._boxes, 4000)
    for leave in (lambda: d.click("Firmware"), d.w.open_details, d.w.open_manual, d.w.hide):
        leave()
        d.wait(ms=200)
        count = len(box.asked)
        d.wait(ms=400)
        assert len(box.asked) == count
        d.w.show()
        d.w.open_live()
        assert d.wait(lambda: len(box.asked) > count, 4000)


def test_nothing_found(live, monkeypatch):
    d = live()
    assert d.page.stack.currentIndex() == NOTHING and "No stagebox found" in d.text() and "Not found" in d.text()
    assert "by cable" in d.behind() and "1.2.0" in d.behind()
    monkeypatch.setattr(QInputDialog, "getText", lambda *a, **k: ("nonsense", True))
    d.click("Add address…")
    assert "Enter a valid IP address" in d.text()
    d.wait(ms=500)
    assert "Enter a valid IP address" in d.text(), "it stays long enough to be read"
    monkeypatch.setattr(live_page, "TOLD_SECONDS", 0)
    assert d.wait(lambda: "No stagebox found" in d.text(), 2000)


def test_a_wrong_address_is_answered_beside_the_tiles_too(live, monkeypatch):
    d = live(WebBox(1), WebBox(2))
    assert not d.page.bar.isVisible()
    monkeypatch.setattr(QInputDialog, "getText", lambda *a, **k: ("nonsense", True))
    d.page.ask_address()
    assert d.page.stack.currentIndex() == ALL and "Enter a valid IP address" in d.text() and d.page.button.text() == "Add address…"


def test_one_box_is_large_at_once(live):
    box = WebBox(5)
    box.play(1)
    d = live(box)
    assert d.page.stack.currentIndex() == ONE and title(d) == "SD16 010205" and "On the network" in d.text()
    for word in ("Rate", "96 kHz", "Clock", "Master", "Port", "A, B ready", "Lost packets", "LV1", "Connected", "No faults"):
        assert word in d.text(), word
    assert not d.page.button.isVisible(), "no way to all boxes when there is only one"
    widths = {c.width() for c in (x[0].parentWidget() for x in d.page.facts._cells)}
    assert max(widths) - min(widths) <= 1, "equal cells"
    box.state |= {"damaged": 2, "gaps": 59}
    assert d.wait(lambda: "2 damaged packets, 59 gaps" in d.text(), 2000)
    assert "Dec 22" not in d.said()


def test_levels_gain_and_48_v(live):
    box = WebBox()
    box.state["in"] = [-94] * 15 + [0]
    d = live(box)
    front = d.page.front
    assert d.wait(lambda: lit_segments(front._shown["in", 16]) == len(SEGMENTS), 2000) and lit_segments(front._shown["in", 1]) == 0
    assert front._preamps[1] == (24, True) and front._preamps[2] == (30, False)
    box.state["in"][15] = -94
    assert d.wait(lambda: lit_segments(front._shown["in", 16]) < len(SEGMENTS), 2000)
    assert front._shown["in", 16] > -94, "it falls, it does not jump"
    assert "Inputs, dBFS" in front.accessibleDescription()


def test_only_the_meters_are_drawn_again(live):
    box = WebBox()
    d = live(box)
    drawing = d.page.front._drawing()
    box.play(3)
    d.wait(ms=500)
    assert d.page.front._drawing() is drawing


@pytest.mark.parametrize("count, columns", [(2, {720: 2, 1500: 3}), (8, {720: 2, 1500: 4})])
def test_all_boxes_as_equal_tiles(live, count, columns):
    d = live(*[WebBox(i + 1) for i in range(count)])
    assert d.page.stack.currentIndex() == ALL and title(d) == "All stageboxes" and f"{count} on the network" in d.text()
    for width, wanted in columns.items():
        d.w.resize(width, 600)
        d.wait(ms=60)
        tiles = [t for t in d.page.grid.tiles if t.isVisible()]
        assert len(tiles) == count and len({(t.width(), t.height()) for t in tiles}) == 1
        assert len({t.x() for t in tiles}) == min(wanted, count)
        assert all(t.x() + t.width() <= d.page.grid.width() - 24 for t in tiles)


def test_the_tiles_use_the_room_there_is(live, monkeypatch):
    """Three boxes in a large window: two columns, larger than three would be, and nothing to scroll."""
    d = live(*[WebBox(i + 1) for i in range(3)])
    d.w.resize(1600, 1000)
    d.wait(ms=100)
    tiles = [t for t in d.page.grid.tiles if t.isVisible()]
    assert len({t.x() for t in tiles}) == 2 and tiles[0].width() > 700
    assert max(t.y() + t.height() for t in tiles) <= d.page.grid.height()
    d.w.resize(1600, 560)
    d.wait(ms=100)
    assert len({t.x() for t in tiles}) == 3


def test_a_tile_opens_large_and_back(live):
    a, b = WebBox(1), WebBox(2)
    d = live(a, b)
    d.w.activateWindow()
    QTest.mouseClick(d.page.grid.tiles[1], Qt.LeftButton)
    d.idle()
    assert d.page.stack.currentIndex() == ONE and title(d) == "SD16 010202"
    d.click("All stageboxes")
    assert d.page.stack.currentIndex() == ALL
    QTest.keyClick(d.page.grid.tiles[0], Qt.Key_Return)
    d.idle()
    assert title(d) == "SD16 010201"
    d.w._escape()
    assert d.page.stack.currentIndex() == ALL
    d.w._escape()
    assert d.w.home.header.switch.current == 0


def test_a_lost_box_stays_at_its_place(live):
    a, b = WebBox(1), WebBox(2)
    d = live(a, b)
    a.on = False
    assert d.wait(lambda: d.page._boxes[0].lost, 4000)
    d.wait(ms=150)
    tile = d.page.grid.tiles[0]
    assert tile.name.accessibleName() == "SD16 010201" and tile.side.text() == "lost" and "1 on the network" in d.text()
    assert all(lit_segments(v) == 0 for v in tile.front._shown.values())
    d.page.open_box(a.mac)
    assert "Lost" in d.text() and "It reappears automatically" in d.text()
    a.on = True
    assert d.wait(lambda: "On the network" in d.text(), 4000)


def test_a_name_is_kept_on_this_computer(live, monkeypatch, services):
    a, b = WebBox(1), WebBox(2, aoip=True)
    d = live(a, b)
    assert [d.page.name(x) for x in d.page._boxes] == ["SD16 010201", "SD16-010203"], "a box may bring a name of its own"
    d.page.open_box(a.mac)
    monkeypatch.setattr(QInputDialog, "getText", lambda *x, **k: ("  Stage\nleft <b>  ", True))
    next(e for e in d.w.home.live.heading().entries if e.name == "Rename…").choose()
    d.idle()
    assert title(d) == "Stageleft <b>" and services.state.setting("live_names") == {a.mac: "Stageleft <b>"}
    d.click("Firmware")
    d.click("Live")
    assert d.wait(lambda: len(d.page._boxes) == 2, 4000)
    assert "Stageleft <b>" in [d.page.name(x) for x in d.page._boxes]
    d.page.open_box(a.mac)
    monkeypatch.setattr(QInputDialog, "getText", lambda *x, **k: ("", True))
    d.page.ask_name(d.page._boxes[0] if d.page._boxes[0].key == a.mac else d.page._boxes[1])
    assert title(d) == "SD16 010201"


def test_an_address_is_removed_in_the_menu(live):
    a, b = WebBox(1), WebBox(2)
    d = live(a, b)
    assert "Remove address" not in [e.name for e in d.page.heading().entries], "only for one box"
    d.page.open_box(a.mac)
    next(e for e in d.page.heading().entries if e.name == "Remove address").choose()
    d.wait(ms=1200)
    assert [x.key for x in d.page._boxes] == [b.mac] and title(d) == "SD16 010202"


def test_no_live_side_during_a_write(live):
    d = live(open_=False)
    d.w.one_click.choice = d.w.home.choices.rows[0].choice
    from atsb.ui.one_click import State
    d.w.one_click._set(State.WRITING)
    assert not d.w.home.header.switch.buttons[1].isEnabled() and not d.w.home.header.box.has_list
    d.w.one_click._set(State.IDLE)
    assert d.w.home.header.switch.buttons[1].isEnabled()


def test_level_text():
    assert [level_text(x) for x in (0.0, -0.3, -6.2, -60, -94)] == ["0", "0", "-6", "–", "–"]
    assert [lit_segments(x) for x in (-94, -60, -9, -1, 0)] == [0, 1, 10, 12, 12]


def test_the_highest_segment_stays_for_a_moment(live):
    box = WebBox()
    box.state["in"] = [-94] * 15 + [0]
    d = live(box)
    front, peak = d.page.front, lambda: d.page.front._peaks["in", 16][0]
    assert d.wait(lambda: peak() == len(SEGMENTS), 2000)
    box.state["in"][15] = -94
    assert d.wait(lambda: lit_segments(front._shown["in", 16]) < peak(), 2000) and peak() == len(SEGMENTS)
    assert d.wait(lambda: peak() == 0, 8000), "and goes"
    assert d.wait(lambda: not front._fall.isActive(), 2000), "nothing moves: nothing is drawn"
