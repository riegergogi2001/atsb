# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""Words with a small arrow behind them: a press opens a list. The name of the box at the top, and the version of a firmware."""
from __future__ import annotations

from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter
from PySide6.QtWidgets import QAbstractButton, QSizePolicy

from . import theme
from .widgets import draw_arrow, tip
from .write_button import no_arrows

ARROW, GAP = 10, 7


class MenuButton(QAbstractButton):
    def __init__(self, size: int = theme.FONT, weight: int = 400):
        super().__init__()
        self._size, self._weight, self._list = size, weight, True
        self.setFocusPolicy(Qt.TabFocus)
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        no_arrows(self)

    def set_words(self, words: str, has_list: bool) -> None:
        """Without a list it is only words: no arrow, no focus, no press."""
        self.setText(words)
        if has_list != self._list:
            self._list = has_list
            self.setFocusPolicy(Qt.TabFocus if has_list else Qt.NoFocus)
            self.setAttribute(Qt.WA_TransparentForMouseEvents, not has_list)
        self.updateGeometry()
        self.update()

    @property
    def has_list(self) -> bool:
        return self._list

    def _font(self) -> QFont:
        font = theme.tabular(QFont(self.font()))
        font.setPixelSize(self._size)
        font.setWeight(QFont.Weight(self._weight))
        return font

    def _metrics(self) -> QFontMetrics:
        return QFontMetrics(self._font())

    def sizeHint(self) -> QSize:
        return QSize(self._metrics().horizontalAdvance(self.text()) + (GAP + ARROW if self._list else 0) + 2, self._size + 13)

    def minimumSizeHint(self) -> QSize:
        return QSize(60, self.sizeHint().height())

    def text_shown(self) -> str:
        return self._metrics().elidedText(self.text(), Qt.ElideMiddle, self.width() - (GAP + ARROW if self._list else 0))

    def paintEvent(self, _) -> None:
        p, words = QPainter(self), self.text_shown()
        p.setRenderHint(QPainter.Antialiasing)
        p.setFont(self._font())
        p.setPen(QColor(theme.TEXT if self.isEnabled() else theme.TEXT_OFF))
        p.drawText(QRectF(self.rect()), Qt.AlignVCenter | Qt.AlignLeft, words)
        if self._list:
            x, y = self._metrics().horizontalAdvance(words) + GAP, self.height() / 2 + .5
            colour = theme.TEXT if self.isEnabled() and (self.underMouse() or self._size == theme.FONT) else theme.TEXT_TERTIARY
            draw_arrow(p, x + 5, y, colour if self.isEnabled() else theme.TEXT_OFF)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        tip(self, self.text() if self.text_shown() != self.text() else "")

    def keyPressEvent(self, event) -> None:
        if event.key() in (Qt.Key_Return, Qt.Key_Enter):
            return self.click()
        super().keyPressEvent(event)
