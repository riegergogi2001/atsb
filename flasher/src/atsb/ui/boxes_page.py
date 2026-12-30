# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""Every box the program knows: its firmwares with their level of support, and what is only known by name."""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QGridLayout, QVBoxLayout, QWidget

from ..operations.choices import versions_for
from ..packages.levels import KNOWN, MEANING, PLANNED, PROVEN, SHORT, SIMULATED
from . import theme
from .front_view import FrontView
from .info_button import Info, InfoButton
from .widgets import ActionBar, Mark, button, clear, label, line, page_head, page_layout, row, scroll

HEADINGS = ("Stagebox", "Firmware", "Level")
STRETCH = (4, 6, 3)
FRONT = 208                         # width of a drawing


class BoxesTable(QWidget):
    """One line per firmware and per revision that is refused; the name of the box and its front stand before them."""

    def __init__(self, services):
        super().__init__()
        self.s = services
        self._grid = QGridLayout(self)
        self._grid.setContentsMargins(theme.MARGIN, 0, theme.MARGIN, 0)
        self._grid.setHorizontalSpacing(theme.S4)
        self._grid.setVerticalSpacing(theme.S1)
        for c, stretch in enumerate(STRETCH):
            self._grid.setColumnStretch(c, stretch)

    def leave_right(self, margin: int) -> None:
        """Free room at the right end of the lines."""
        self._grid.setContentsMargins(theme.MARGIN, 0, margin, 0)

    def refresh(self) -> None:
        """Packages may have been added since the last time."""
        clear(self._grid)
        self._line([label(x, "small", wrap=False) if x != "Level" else self._marked("", label(x, "small", wrap=False)) for x in HEADINGS])
        registry = self.s.registry
        for d in sorted(registry.devices, key=lambda d: (not d.enabled, d.marketing_name)):
            self._grid.addWidget(line(), self._grid.rowCount(), 0, 1, len(HEADINGS))
            lines = [self._firmware(d, c) for versions in versions_for(self.s, d) for c in versions]
            lines += [(r.name, KNOWN) for r in d.revisions if r not in d.supported_revisions]
            lines = lines or [("No firmware yet", registry.level(d))]
            first = self._grid.rowCount()
            self._grid.addWidget(self._box(d), first, 0, len(lines) + 1, 1, Qt.AlignTop)
            self._grid.setRowStretch(first + len(lines), 1)      # an empty row takes what the drawing is higher than the lines
            for r, (what, support) in enumerate(lines, first):
                for c, cell in enumerate((label(what, "secondary"), self._level(support)), 1):
                    self._grid.addWidget(cell, r, c, Qt.AlignTop)

    @classmethod
    def _level(cls, level: str) -> QWidget:
        """The mark and the word of the table on the first page."""
        return cls._marked({PROVEN: "ok", SIMULATED: "warning"}.get(level, ""), label(SHORT.get(level, ""), wrap=False))

    @staticmethod
    def _marked(status: str, words: QWidget) -> QWidget:
        w = QWidget()
        lay = row(Mark(status), words, None, spacing=6)
        lay.setContentsMargins(0, 0, 0, 0)
        w.setLayout(lay)
        return w

    def _box(self, d) -> QWidget:
        box = QWidget()
        lay = QVBoxLayout(box)
        lay.setContentsMargins(0, 0, 0, theme.S2)
        lay.setSpacing(theme.S1)
        lay.addWidget(label(d.marketing_name, "strong"))
        if front := self.s.registry.fronts.get(d.id):
            view = FrontView()
            view.show_box(front, d.marketing_name)
            view.setFixedSize(FRONT, view.height_for(FRONT))
            lay.addWidget(view)
        return box

    def _firmware(self, d, c) -> tuple[str, str]:
        """With its type, if the program writes more than one of this box: one of them can be proven and the other not."""
        if not c.version:
            return f"{c.name}, file not added", ""
        types = sorted(r for box, r in c.update.targets if box == d.id) if c.is_original else c.package.revisions
        return f"{c.name} {c.shown_version}" + (f", revision {', '.join(types)}" if len(d.supported_revisions) > 1 else ""), c.level(self.s.registry, d, None)

    def _line(self, cells) -> None:
        r = self._grid.rowCount()
        for c, cell in enumerate(cells):
            self._grid.addWidget(cell, r, c, Qt.AlignTop)


class BoxesPage(QWidget):
    closed = Signal()

    def __init__(self, services):
        super().__init__()
        self.s = services
        outer = page_layout(self)
        levels = InfoButton("the levels", lambda: Info(lines=tuple(f"{SHORT[x]}: {MEANING[x]}" for x in (PROVEN, SIMULATED, KNOWN, PLANNED))))
        outer.addWidget(page_head("Supported stageboxes", levels))
        area, inner = scroll(spacing=0)
        self.table = BoxesTable(services)
        inner.addWidget(self.table)
        # The lines end above the button also when a scroll bar takes room.
        area.verticalScrollBar().rangeChanged.connect(lambda _, most: self.table.leave_right(
            theme.MARGIN - (area.verticalScrollBar().sizeHint().width() if most else 0)))
        inner.addStretch(1)
        outer.addWidget(area, 1)
        self.bar = ActionBar()
        self.bar.add(button("Back", self.closed.emit))
        outer.addWidget(self.bar)

    def showEvent(self, event) -> None:
        self.table.refresh()
        boxes = self.s.registry.devices
        ready = sum(d.enabled for d in boxes)
        planned = len(boxes) - ready
        self.bar.say(f"{ready} models are supported" + (f", {planned} more are planned." if planned else "."))
        super().showEvent(event)
