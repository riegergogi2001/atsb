# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""The (i): everything that is not needed at every look. It opens by click, by Space, Return and Enter, and while the mouse rests on
it; Escape or a click elsewhere closes it. The words come at the moment it opens, so they are never old."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from PySide6.QtCore import QEvent, QPoint, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QAbstractButton, QApplication, QFrame, QGridLayout, QVBoxLayout, QWidget

from . import theme
from .widgets import breakable, label
from .write_button import no_arrows

HOVER_MS = 350
WIDTH, WIDE = 270, 340              # of the card with facts, and with lines


@dataclass(frozen=True)
class Info:
    """`facts`: names and values in two columns. `lines`: a few short sentences below them."""
    title: str = ""
    facts: tuple[tuple[str, str], ...] = ()
    lines: tuple[str, ...] = ()

    def text(self) -> str:
        """For a screen reader."""
        return "\n".join((self.title, *(f"{k}: {v}" for k, v in self.facts), *self.lines)).strip()


class InfoCard(QFrame):
    """The opened card. It takes neither the focus nor the mouse from the page: its button closes it."""

    def __init__(self, window: QWidget, info: Info):
        super().__init__(window)
        self.setObjectName("card")
        self.setAttribute(Qt.WA_StyledBackground)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(15, 13, 15, 13)
        lay.setSpacing(theme.S2)
        if info.title:
            lay.addWidget(label(breakable(info.title), "strong"))
        if info.facts:
            grid = QGridLayout()
            grid.setHorizontalSpacing(theme.S4)
            grid.setVerticalSpacing(6)
            grid.setColumnStretch(1, 1)
            for i, (name, value) in enumerate(info.facts):
                grid.addWidget(label(name, "tertiary", wrap=False), i, 0, Qt.AlignTop)
                words = label(breakable(value))
                words.setAlignment(Qt.AlignRight | Qt.AlignTop)
                grid.addWidget(words, i, 1)
            lay.addLayout(grid)
        for line in info.lines:
            lay.addWidget(label(breakable(line), "secondary"))
        width = min(WIDE if info.lines else WIDTH, window.width() - 2 * theme.S2)
        self.setFixedSize(width, min(lay.totalHeightForWidth(width), window.height() - 2 * theme.S2))


class InfoButton(QAbstractButton):
    def __init__(self, about: str, info: Callable[[], Info]):
        """`about`: what it explains, for a screen reader. `info`: called at each opening."""
        super().__init__()
        self._info, self._about = info, about
        self.card: InfoCard | None = None
        self._by_hover = False
        self.setFixedSize(25, 25)
        self.setFocusPolicy(Qt.TabFocus)
        self.setCursor(Qt.PointingHandCursor)
        self.setAccessibleName(f"About {about}")
        no_arrows(self)
        self.clicked.connect(self._pressed)
        self._wait = QTimer(self, interval=HOVER_MS, singleShot=True)
        self._wait.timeout.connect(self._hovered)

    def set_about(self, about: str) -> None:
        self._about = about
        self.setAccessibleName(f"About {about}")

    def _pressed(self) -> None:
        if self.card and not self._by_hover:
            return self.close_card()
        self.open_card()

    def _hovered(self) -> None:
        if self.underMouse() and not self.card:
            self.open_card(by_hover=True)

    def open_card(self, by_hover=False) -> None:
        self.close_card()
        self._by_hover = by_hover
        window, info = self.window(), self._info()
        self.card = card = InfoCard(window, info)
        self.setAccessibleDescription(info.text())
        at = self.mapTo(window, self.rect().center())
        x = max(theme.S2, min(at.x() - card.width() // 2, window.width() - card.width() - theme.S2))
        above = at.y() - self.height() // 2 - 6 - card.height()
        y = above if above >= theme.S2 else min(at.y() + self.height() // 2 + 6, window.height() - card.height() - theme.S2)
        card.move(QPoint(x, max(theme.S2, y)))
        card.show()
        card.raise_()
        QApplication.instance().installEventFilter(self)

    def close_card(self) -> None:
        if self.card:
            QApplication.instance().removeEventFilter(self)
            self.card.hide()
            self.card.deleteLater()
            self.card = None

    def eventFilter(self, w, event) -> bool:
        """While the card is open: Escape closes only the card. A click elsewhere closes it and still does what it is for."""
        if not self.card:
            return False
        kind = event.type()
        if kind in (QEvent.KeyPress, QEvent.ShortcutOverride) and event.key() == Qt.Key_Escape:
            if kind == QEvent.KeyPress:
                self.close_card()
            event.accept()
            return True
        if kind == QEvent.MouseButtonPress and w is not self and isinstance(w, QWidget) and w is not self.card and \
                not self.card.isAncestorOf(w):
            self.close_card()
        elif kind in (QEvent.Resize, QEvent.WindowDeactivate) and w is self.window():
            self.close_card()
        return False

    # -- keys, mouse and drawing -------------------------------------------------------------------

    def keyPressEvent(self, event) -> None:
        if event.key() in (Qt.Key_Return, Qt.Key_Enter):
            return self.click()
        super().keyPressEvent(event)

    def enterEvent(self, event) -> None:
        self._wait.start()
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._wait.stop()
        if self._by_hover:
            self.close_card()
        self.update()
        super().leaveEvent(event)

    def focusOutEvent(self, event) -> None:
        self.close_card()
        super().focusOutEvent(event)

    def hideEvent(self, event) -> None:
        self._wait.stop()
        self.close_card()
        super().hideEvent(event)

    def sizeHint(self) -> QSize:
        return self.size()

    def paintEvent(self, _) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        colour = QColor(theme.TEXT if self.card or self.underMouse() else theme.TEXT_SECONDARY)
        ring = QRectF(4.15, 4.15, 16.7, 16.7)
        p.setPen(QPen(colour if self.card else QColor(theme.TEXT_TERTIARY), 1.3))
        p.drawEllipse(ring)
        font = QFont("Georgia")
        font.setPixelSize(11)
        font.setItalic(True)
        font.setBold(True)
        p.setFont(font)
        p.setPen(colour)
        p.drawText(ring, Qt.AlignCenter, "i")
