# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""The blocks of the last write as a map, in the order in which they are sent. A block is bright when the stagebox has confirmed it.
What was in the memory before is not known: it cannot be read."""
from __future__ import annotations

from PySide6.QtCore import QRectF, QSize
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QSizePolicy, QVBoxLayout, QWidget

from . import theme
from .widgets import label, row

CELL, GAP, LINE = 6.0, 1.5, 13


class _Cells(QWidget):
    def __init__(self):
        super().__init__()
        self.done, self.total, self.failed = 0, 0, False
        policy = QSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        policy.setHeightForWidth(True)
        self.setSizePolicy(policy)

    def _columns(self, width: int) -> int:
        return max(1, int((width + GAP) // (CELL + GAP)))

    def heightForWidth(self, width: int) -> int:
        rows = -(-max(self.total, 1) // self._columns(width))
        return round(rows * (LINE + GAP))

    def sizeHint(self) -> QSize:
        return QSize(560, self.heightForWidth(560))

    def paintEvent(self, _) -> None:
        p, columns = QPainter(self), self._columns(self.width())
        width = (self.width() + GAP) / columns - GAP
        for i in range(self.total):
            colour = theme.TEXT_SECONDARY if i < self.done else theme.RED if self.failed and i == self.done else theme.TRACK
            p.fillRect(QRectF(i % columns * (width + GAP), i // columns * (LINE + GAP), width, LINE), QColor(colour))


class MemoryMap(QWidget):
    def __init__(self, worker):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(theme.S2)
        self.title, self.state = label("", "small", wrap=False), label("", "small", wrap=False)
        lay.addLayout(row(self.title, None, self.state))
        self.cells = _Cells()
        lay.addWidget(self.cells)
        worker.event.connect(self._progress)
        self._show()

    def _progress(self, event) -> None:
        if event.total:
            self.cells.done, self.cells.total, self.cells.failed = event.done, event.total, False
            self._show()

    def ended(self, complete: bool) -> None:
        """The write is over. An incomplete one stays on the map with the block that was not confirmed."""
        self.cells.failed = not complete and self.cells.done < self.cells.total
        self._show()

    def _show(self) -> None:
        c = self.cells
        self.title.setText("Blocks of the last write, in the order they are sent" if c.total else
                           "Blocks of the last write: none since the program was started")
        self.state.setText(f"{c.done} of {c.total} confirmed by the stagebox" + (", interrupted" if c.failed else "") if c.total else "")
        self.cells.setVisible(bool(c.total))
        self.cells.updateGeometry()
        self.cells.update()
        self.setAccessibleName(f"{self.title.text()}. {self.state.text()}")
