# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""The mark of the control that has the keyboard: a ring of 2 px in the colour of the text, 2 px away from the control. Drawn over
the page, because a style sheet can only change the border itself, which on the amber button would be hard to see."""
from __future__ import annotations

from PySide6.QtCore import QEvent, QPoint, QRect, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QAbstractButton, QApplication, QComboBox, QLineEdit, QTreeWidget, QWidget

from . import theme

DISTANCE, WIDTH = 2, 2
CONTROLS = (QAbstractButton, QComboBox, QLineEdit, QTreeWidget)


class FocusRing(QWidget):
    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setFocusPolicy(Qt.NoFocus)
        self._target: QWidget | None = None
        self.hide()
        QApplication.instance().focusChanged.connect(self._moved)

    def _moved(self, _, new) -> None:
        if self._target:
            self._target.removeEventFilter(self)
        self._target = new if isinstance(new, CONTROLS) and self.parentWidget().isAncestorOf(new) else None
        if self._target:
            self._target.installEventFilter(self)
        self._place()

    def eventFilter(self, _, event) -> bool:
        if event.type() in (QEvent.Move, QEvent.Resize, QEvent.Show, QEvent.Hide, QEvent.Paint):
            self._place()
        return False

    def _place(self) -> None:
        t = self._target
        if not t or not t.isVisible():
            return self.hide()
        around = DISTANCE + WIDTH
        place = QRect(t.mapTo(self.parentWidget(), QPoint()), t.size()).adjusted(-around, -around, around, around)
        if place != self.geometry():
            self.setGeometry(place)
        if not self.isVisible():
            self.show()
            self.raise_()

    def paintEvent(self, _) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor(theme.TEXT), WIDTH))
        p.drawRoundedRect(self.rect().adjusted(1, 1, -1, -1), theme.RADIUS + 2, theme.RADIUS + 2)
