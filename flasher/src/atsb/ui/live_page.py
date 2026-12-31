# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""Live side: one running box large, or all of them as tiles. Read only.

It shows what its sources (live/source.py) hand out and knows no protocol. The network is in use only while this side is visible."""
from __future__ import annotations

import time

from PySide6.QtCore import QTimer, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QInputDialog, QStackedWidget, QVBoxLayout, QWidget

from ..live.source import LiveBox, Source
from ..live.web_source import WebSource
from . import theme
from .front_view import FrontView
from .header import Entry, Heading
from .info_button import Info
from .tiles import Face, TileGrid
from .widgets import label, page_layout, scroll
from .write_bar import Line, WriteBar

REFRESH_MS = 100
NAMES = "live_names"        # setting: the names the user gave, by the network address of the box
MAX_NAME = 40
HELP = ("Connect this computer to the stagebox network by cable.", "Power on the stagebox with USB disconnected.",
        "Requires SoundGrid 1.2.0 or newer, or AoIP.",
        "Networks of up to 254 addresses are searched automatically. In larger networks, add the address manually.")
NOTES = ("Read only. No settings are changed on the stagebox.", "48 V shows the requested state, not a measured voltage.",
         "Faults are counted since the counters were last reset.")
NOTHING, ONE, ALL = range(3)
TOLD_SECONDS = 8            # how long the answer to a wrong address stays


class FactsRow(QFrame):
    """Equal cells side by side, each with a small name and a value."""

    def __init__(self, count: int):
        super().__init__()
        self.setObjectName("table")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(1, 1, 1, 1)
        lay.setSpacing(0)
        self._cells = []
        for i in range(count):
            if i:
                edge = QFrame()
                edge.setObjectName("line")
                edge.setFixedWidth(1)
                lay.addWidget(edge)
            cell = QWidget()
            inner = QVBoxLayout(cell)
            inner.setContentsMargins(14, 10, 10, 10)
            inner.setSpacing(3)
            name, value = label("", "small", wrap=False), label("", "name", wrap=False)
            inner.addWidget(name)
            inner.addWidget(value)
            self._cells.append((name, value))
            lay.addWidget(cell, 1)
            cell.setMinimumWidth(110)

    def show_facts(self, facts) -> None:
        for (name, value), (n, v) in zip(self._cells, facts, strict=True):
            name.setText(n)
            value.setText(v)


class LivePage(QWidget):
    changed = Signal()                  # another heading

    def __init__(self, services, sources: list[Source] | None = None):
        """`sources`: instead of the web interfaces of the boxes, for the tests."""
        super().__init__()
        self.s = services
        devices = services.registry.devices
        box = next((d for d in devices if d.live_status), None)      # drawn while there is none
        # The interface is the same on every box with a firmware of ours, and the box says which one it is.
        self.web = WebSource(services.state, {d.model: d.id for d in devices if d.enabled}) if box else None
        self.sources: list[Source] = sources if sources is not None else [self.web] if self.web else []
        self._boxes: tuple[LiveBox, ...] = ()
        self._open: str | None = None               # key of the box that is large
        self._all = False                           # the user asked for all
        self._said: tuple[str, str, str] | None = None      # the heading without its menu
        self._names: dict[str, str] = {}
        self._wrong, self._told = "", 0.0           # answer to a wrong address, and when it was given
        outer = page_layout(self)
        self.stack = QStackedWidget()
        outer.addWidget(self.stack, 1)
        self.empty, self.front, self.facts, self.grid = FrontView(), FrontView(live=True), FactsRow(5), TileGrid(live=True)
        if box:
            self.empty.show_box(services.registry.fronts.get(box.id), box.marketing_name, there=False)
        self.stack.addWidget(self._framed(self.empty))
        self.stack.addWidget(self._framed(self.front, self.facts))
        area, lay = scroll(spacing=0)
        lay.addWidget(self.grid, 1)
        self.stack.addWidget(area)
        self.bar = WriteBar()
        self.bar.write.hide()
        self.button = self.bar.quiet
        self.button.clicked.connect(self._pressed)
        outer.addWidget(self.bar)
        self.grid.opened.connect(self.open_box)
        self._timer = QTimer(self, interval=REFRESH_MS)
        self._timer.timeout.connect(self.refresh)

    @staticmethod
    def _framed(front: FrontView, *below: QWidget) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(theme.MARGIN, 0, theme.MARGIN, theme.S4 + 2)
        lay.setSpacing(theme.S4 + 2)
        lay.addWidget(front, 1)
        for x in below:
            lay.addWidget(x)
        return w

    # -- network in use only while visible ---------------------------------------------------------

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._read_names()
        for source in self.sources:
            source.start()
        self.refresh()
        self._timer.start()

    def hideEvent(self, event) -> None:
        self.stop()
        super().hideEvent(event)

    def stop(self) -> None:
        self._timer.stop()
        for source in self.sources:
            source.stop()

    # -- what is shown -----------------------------------------------------------------------------

    def name(self, box: LiveBox) -> str:
        return self._names.get(box.key) or box.name

    def _read_names(self) -> None:
        stored = self.s.state.setting(NAMES, {})
        self._names = {k: v[:MAX_NAME] for k, v in stored.items() if isinstance(v, str)} if isinstance(stored, dict) else {}

    def open_box(self, key: str) -> None:
        self._open, self._all = key, False
        self.setFocus()
        self.refresh()

    def show_all(self) -> None:
        self._all = True
        self.refresh()

    def back(self) -> bool:
        """Escape: from one box to all of them. False if there is no way back."""
        if self.stack.currentIndex() != ONE or len(self._boxes) < 2:
            return False
        self.show_all()
        return True

    def refresh(self) -> None:
        self._boxes = boxes = tuple(sorted((b for source in self.sources for b in source.boxes()), key=lambda b: (self.name(b), b.key)))
        one = next((b for b in boxes if b.key == self._open), None) if not self._all else None
        if len(boxes) == 1:                         # one box: large at once
            one = boxes[0]
        self.stack.setCurrentIndex(NOTHING if not boxes else ONE if one else ALL)
        wrong = self._wrong and time.monotonic() - self._told < TOLD_SECONDS
        self.bar.setVisible(not boxes or bool(one) or bool(wrong))
        if not boxes:
            self._show_nothing()
        elif one:
            self._show_one(one)
        else:
            self.grid.show_faces([Face(b.key, self.name(b), b.mode, b.rate, b.status, self.s.registry.fronts.get(b.model), not b.lost,
                                       levels=b.levels) for b in boxes])
        if wrong:                                   # on every side, over what the line says otherwise
            self.bar.show_line(Line("", Info(lines=(self._wrong,)), self._wrong, "warning"))
            self.bar.show_progress(0, 0, on=False)
            self.bar.show_buttons(False, "Add address…" if not one else "All stageboxes" if len(boxes) > 1 else "")
        if (said := self._words(one)) != self._said:
            self._said = said
            self.changed.emit()

    def _show_nothing(self) -> None:
        searched = not self.web or self.web.searched
        self.bar.show_line(Line("No stagebox found" if searched else "Searching for stageboxes…", Info("Live requirements", lines=HELP)))
        self.bar.show_progress(0, 0, on=False)
        self.bar.show_buttons(False, "Add address…")

    def _show_one(self, box: LiveBox) -> None:
        name = self.name(box)
        self.front.show_box(self.s.registry.fronts.get(box.model), name, frozenset() if box.lost else frozenset(("power",)),
                            there=not box.lost)
        self.front.show_levels(box.levels)
        self.front.show_preamps({i: (gain, on) for i, gain, on in box.preamps})
        self.facts.show_facts(box.facts)
        info = Info(f"{name}, {box.mode}", box.more, NOTES)
        if box.lost:
            line = Line("It reappears automatically", info)
        elif box.faults:
            line = Line("", info, box.faults, "warning")
        else:
            line = Line("No faults", info)
        self.bar.show_line(line)
        self.bar.show_progress(0, 0, on=False)
        self.bar.show_buttons(False, "All stageboxes" if len(self._boxes) > 1 else "")

    def _pressed(self) -> None:
        self.show_all() if self.button.text() == "All stageboxes" else self.ask_address()

    # -- header ------------------------------------------------------------------------------------

    def heading(self) -> Heading:
        """With the menu of now."""
        one = next((b for b in self._boxes if self.stack.currentIndex() == ONE and (b.key == self._open or len(self._boxes) == 1)), None)
        return Heading(*self._words(one), self._entries(one))

    def _words(self, one: LiveBox | None) -> tuple[str, str, str]:
        """Title, status of the dot, state."""
        here = sum(not b.lost for b in self._boxes)
        if one:
            status, state = one.status, "Lost" if one.lost else "On the network"
        else:
            status, state = ("ok", f"{here} on the network") if here else ("neutral", "Not found")
        return self.name(one) if one else "All stageboxes" if self._boxes else "Live", status, state

    def _entries(self, one: LiveBox | None) -> tuple[Entry, ...]:
        out = [Entry("All stageboxes", "", self.show_all, one is None)] if len(self._boxes) > 1 else []
        out += [Entry(self.name(b), b.mode, lambda k=b.key: self.open_box(k), b is one) for b in self._boxes]
        out += [Entry()] if out else []
        out += [Entry("Rename…", "", lambda: self.ask_name(one))] if one else []
        if self.web:
            out += [Entry("Remove address", dict(one.more).get("Address", ""), lambda k=one.key: self._remove(k))] if one else []
            out += [Entry("Add address…", "", self.ask_address)]
            out += [Entry(f"Also search {p.name}", "not a cable network", lambda i=p.id, on=on: self.web.allow(i, not on), on)
                    for p, on in self.web.other_ports()]
        return tuple(out)

    def ask_name(self, box: LiveBox) -> None:
        """Kept on this computer. Nothing is written to the box."""
        text, ok = QInputDialog.getText(self, "Stagebox name", f"Display name on this computer for {box.key}:", text=self.name(box))
        if ok:
            text = "".join(x for x in text if x.isprintable()).strip()[:MAX_NAME]
            self._names = {k: v for k, v in self._names.items() if k != box.key} | ({box.key: text} if text else {})
            self.s.state.set_setting(NAMES, self._names)
            self.refresh()

    def _remove(self, key: str) -> None:
        self.web.remove(key)
        self._open = None
        self.refresh()

    def ask_address(self) -> None:
        text, ok = QInputDialog.getText(self, "Add address", "IP address of the stagebox:")
        if ok:
            self._wrong, self._told = self.web.add(text) or "", time.monotonic()
            self.refresh()
