# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""Two or more sides of one page, one of them on: small equal buttons in one frame. The light field glides to the one that is on."""
from __future__ import annotations

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QButtonGroup, QFrame, QHBoxLayout, QPushButton, QSizePolicy

from . import theme
from .motion import Slide
from .write_button import no_arrows


class Switch(QFrame):
    changed = Signal(int)

    def __init__(self, *names: str):
        super().__init__()
        self.setObjectName("switch")
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(2, 2, 2, 2)
        lay.setSpacing(0)
        self._group = QButtonGroup(self)            # exactly one is on
        self.buttons: list[QPushButton] = []
        for i, name in enumerate(names):
            b = no_arrows(QPushButton(name))
            b.setCheckable(True)
            b.setAutoDefault(False)
            b.setFocusPolicy(Qt.TabFocus)
            b.setProperty("role", "segment")
            self._group.addButton(b, i)
            self.buttons.append(b)
            lay.addWidget(b)
        self._field = Slide(self, lambda _: self.update())
        self.buttons[0].setChecked(True)
        self._group.idToggled.connect(lambda i, on: self._field.to(i) if on else None)
        self._group.idToggled.connect(lambda i, on: self.changed.emit(i) if on else None)

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        first, last = self.buttons[0].geometry(), self.buttons[-1].geometry()
        step = (last.x() - first.x()) / max(1, len(self.buttons) - 1)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(theme.SWITCH_ON))
        p.drawRoundedRect(QRectF(first).translated(self._field.value * step, 0), 5, 5)

    @property
    def current(self) -> int:
        return self._group.checkedId()

    def open(self, index: int) -> None:
        self.buttons[index].setChecked(True)
