"""Controls and layout primitives shared by the pages. Sizes and colours come from theme."""
from __future__ import annotations

import re
from html import escape

from PySide6.QtCore import QEvent, QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QPainter, QPen
from PySide6.QtWidgets import (QComboBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QProgressBar, QPushButton,
                               QScrollArea, QSizePolicy, QVBoxLayout, QWidget)

from . import theme


def label(text="", role: str | None = None, wrap=True, selectable=False) -> QLabel:
    w = QLabel(text)
    w.setTextFormat(Qt.PlainText)
    w.setWordWrap(wrap)
    if role:
        w.setProperty("role", role)
    if selectable:
        w.setTextInteractionFlags(Qt.TextSelectableByMouse | Qt.TextSelectableByKeyboard)
        w.setContextMenuPolicy(Qt.DefaultContextMenu)
    return w


def mono_font(size: int | None = None) -> QFont:
    f = QFontDatabase.systemFont(QFontDatabase.FixedFont)
    f.setPixelSize(size or theme.FONT_SMALL)
    return f


def mono(text="", selectable=True, wrap=False) -> QLabel:
    """Versions, identifiers, hashes: fixed width, selectable, on one line unless asked."""
    w = label(text, wrap=wrap, selectable=selectable)
    w.setFont(mono_font(theme.FONT))
    return w


def tip(w: QWidget, text: str) -> None:
    """Words on hover, the only way to set them. Rich text, because Qt does not wrap plain ones: a name or a serial number from
    outside is therefore escaped here."""
    w.setToolTip("<p>" + escape(text).replace("\n", "<br>") + "</p>" if text else "")


def breakable(text: str) -> str:
    """A label wraps only between words: a very long word gets invisible places to break, so that it cannot widen the window."""
    return re.sub(r"(\S{24})", "\\1\u200b", text) if re.search(r"\S{40}", text) else text


def hint(w: QWidget, text: str) -> QWidget:
    """Explanation on hover, also for a screen reader."""
    tip(w, text)
    w.setAccessibleDescription(text)
    return w


def button(text: str, slot=None, role: str | None = None, explain: str = "") -> QPushButton:
    b = QPushButton(text)
    b.setAutoDefault(True)
    if role:
        b.setProperty("role", role)
    if slot:
        b.clicked.connect(lambda: slot())
    if explain:
        hint(b, explain)
    return b


def row(*items, spacing=theme.S2) -> QHBoxLayout:
    lay = QHBoxLayout()
    lay.setSpacing(spacing)
    for i in items:
        if i is None:
            lay.addStretch(1)
        elif isinstance(i, QWidget):
            lay.addWidget(i)
        else:
            lay.addLayout(i)
    return lay


def clear(layout) -> None:
    while layout.count():
        item = layout.takeAt(0)
        if w := item.widget():
            w.hide()
            w.setParent(None)
            w.deleteLater()
        elif item.layout():
            clear(item.layout())


def section(title: str | None = None, spacing=theme.S2) -> tuple[QWidget, QVBoxLayout]:
    """A functional group without a frame: a title, then its content."""
    w = QWidget()
    lay = QVBoxLayout(w)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(spacing)
    if title:
        lay.addWidget(label(title, "strong"))
    return w, lay


def page_layout(page: QWidget) -> QVBoxLayout:
    page.setObjectName("page")
    lay = QVBoxLayout(page)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(0)
    return lay


def page_head(title: str, *behind: QWidget, right: QWidget | None = None) -> QWidget:
    """Top line of every page beside the first, as high as the one there: the title, what belongs to it, and something at the right."""
    w = QWidget()
    w.setFixedHeight(theme.HEADER)
    lay = row(label(title, "title", wrap=False), *behind, None, *([right] if right else []))
    lay.setContentsMargins(theme.MARGIN, 0, theme.MARGIN, 0)
    w.setLayout(lay)
    return w


def content(spacing=theme.S4) -> tuple[QWidget, QVBoxLayout]:
    """Page body inside the page margins."""
    w = QWidget()
    lay = QVBoxLayout(w)
    lay.setContentsMargins(theme.MARGIN, theme.S3, theme.MARGIN, theme.S3)
    lay.setSpacing(spacing)
    return w, lay


def scroll(spacing=theme.S4) -> tuple[QScrollArea, QVBoxLayout]:
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setFocusPolicy(Qt.NoFocus)
    area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    inner = QWidget()
    lay = QVBoxLayout(inner)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(spacing)
    area.setWidget(inner)
    return area, lay


class FitArea(QScrollArea):
    """As high as its content, and with a scroll bar as soon as there is less room, but not for less than `KEEP`."""

    KEEP = 140

    def __init__(self, content: QWidget):
        super().__init__()
        self.setWidgetResizable(True)
        self.setFocusPolicy(Qt.NoFocus)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)
        self.setMinimumHeight(80)
        self.setWidget(content)
        content.installEventFilter(self)

    def sizeHint(self) -> QSize:
        w = self.widget()
        return QSize(w.sizeHint().width(), max(80, w.heightForWidth(self.width()) if w.hasHeightForWidth() else w.sizeHint().height()))

    def eventFilter(self, w, event) -> bool:
        if event.type() == QEvent.LayoutRequest:
            self._fit()
        return super().eventFilter(w, event)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if event.oldSize().width() != event.size().width():
            self._fit()

    def _fit(self) -> None:
        self.setMinimumHeight(min(self.sizeHint().height(), self.KEEP))
        self.updateGeometry()


def line() -> QFrame:
    f = QFrame()
    f.setObjectName("line")
    f.setFixedHeight(1)
    return f


def set_role(w: QWidget, role: str) -> None:
    if w.property("role") != role:
        w.setProperty("role", role)
        w.style().unpolish(w)
        w.style().polish(w)


class Mark(QWidget):
    """A tick, a triangle or a cross: good, careful, wrong. Any other status is empty. Drawn, so that it is the same in every font."""

    def __init__(self, status="", size=theme.MARK):
        super().__init__()
        self._size = size
        self.setFixedSize(size, size)
        self.set(status)

    def set(self, status: str) -> None:
        self._status = status
        self.setAccessibleName({"ok": "Good", "warning": "Careful", "blocked": "Failed"}.get(status, ""))
        self.update()

    def paintEvent(self, _) -> None:
        lines = {"ok": (((2.5, 7), (5.3, 9.8), (10.5, 3.6)),), "warning": (((6.5, 1.8), (12, 11.3), (1, 11.3), (6.5, 1.8)),),
                 "blocked": (((3, 3), (10, 10)), ((10, 3), (3, 10)))}.get(self._status, ())
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.scale(self._size / 13, self._size / 13)
        p.setPen(QPen(QColor(theme.status_colour(self._status)), 1.7, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        for points in lines:
            p.drawPolyline([QPointF(*x) for x in points])


class Dot(QWidget):
    """Whether something is there: filled in the colour of its status, or a ring for “neutral”."""

    def __init__(self, status="neutral"):
        super().__init__()
        self._status = status
        self.setFixedSize(10, 10)

    def set(self, status: str) -> None:
        self._status = status
        self.update()

    def paintEvent(self, _) -> None:
        p, colour = QPainter(self), QColor(theme.status_colour(self._status))
        p.setRenderHint(QPainter.Antialiasing)
        empty = self._status == "neutral"
        p.setPen(QPen(colour, 1.5) if empty else Qt.NoPen)
        p.setBrush(Qt.NoBrush if empty else colour)
        p.drawEllipse(QRectF(1.75, 1.75, 6.5, 6.5) if empty else QRectF(1, 1, 8, 8))


def draw_arrow(p: QPainter, x: float, y: float, colour: str) -> None:
    """The small arrow of everything that opens a list, 6 px wide, its middle at `x`, `y`."""
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(QPen(QColor(colour), 1.5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.drawPolyline([QPointF(x - 3, y - 1.5), QPointF(x, y + 1.5), QPointF(x + 3, y - 1.5)])


class ListBox(QComboBox):
    """A list to choose from, with the arrow of the other lists of the window."""

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        draw_arrow(QPainter(self), self.width() - 15, self.height() / 2 + .5, theme.TEXT_SECONDARY if self.isEnabled() else theme.TEXT_OFF)


class ElidedLabel(QLabel):
    """One line that never changes the layout: long text is shortened, the whole text is on hover."""

    def __init__(self, role: str | None = None, where=Qt.ElideRight):
        super().__init__()
        self.setTextFormat(Qt.PlainText)
        self._full, self._where, self._fits = "", where, False
        if role:
            self.setProperty("role", role)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)

    def set(self, text: str, role: str | None = None) -> None:
        self._full = text
        if role:
            set_role(self, role)
        tip(self, text)
        self.setAccessibleName(text)
        if self._fits:
            self.updateGeometry()
        self._elide()

    def fit(self) -> "ElidedLabel":
        """As wide as its words while there is room for them, so that something can stand right behind them."""
        self._fits = True
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        return self

    def sizeHint(self) -> QSize:
        hint = super().sizeHint()
        return QSize(self.fontMetrics().horizontalAdvance(self._full) + 4, hint.height()) if self._fits else hint

    def minimumSizeHint(self) -> QSize:
        return QSize(min(40, self.sizeHint().width()), super().minimumSizeHint().height()) if self._fits else super().minimumSizeHint()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._elide()

    def shown_in(self, width: int) -> str:
        """What can be read of the text in this width."""
        return self.fontMetrics().elidedText(self._full, self._where, max(width, 40))

    def _elide(self) -> None:
        super().setText(self.shown_in(self.width()))


class ActionBar(QWidget):
    """Bottom of every page, at the same place: one short line, then what can be done, the main action at the right edge."""

    def __init__(self):
        super().__init__()
        self.setObjectName("actionbar")
        self.setAttribute(Qt.WA_StyledBackground)
        self.setFixedHeight(theme.ACTION_BAR)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(theme.MARGIN, 0, theme.MARGIN, 0)
        lay.setSpacing(10)
        self.status = ElidedLabel("secondary")
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.setAccessibleName("Progress")
        self.progress.hide()
        self.buttons = QHBoxLayout()
        self.buttons.setSpacing(theme.S2)
        lay.addWidget(self.status, 1)
        lay.addWidget(self.progress, 2)
        lay.addLayout(self.buttons)

    def say(self, text: str, role: str = "secondary") -> None:
        self.status.set(text, role)

    def add(self, *buttons: QPushButton) -> None:
        for b in buttons:
            self.buttons.addWidget(b)


class Facts(QWidget):
    """Aligned name / value pairs; values are selectable. A value given as ("mono", text) is technical."""

    def __init__(self, selectable=True, key_width: int | None = None):
        super().__init__()
        self._grid = QGridLayout(self)
        self._grid.setContentsMargins(0, 0, 0, 0)
        self._grid.setHorizontalSpacing(theme.S4)
        self._grid.setVerticalSpacing(theme.S1)
        self._grid.setColumnStretch(1, 1)
        if key_width:
            self._grid.setColumnMinimumWidth(0, key_width)
        self._selectable = selectable
        self._shown = None

    def set(self, pairs: list[tuple[str, object]]) -> None:
        if pairs == self._shown:
            return
        self._shown = list(pairs)
        clear(self._grid)
        for r, (k, v) in enumerate(pairs):
            name = label(k, "key", wrap=False)
            if isinstance(v, tuple):
                kind, text = v
                value = mono(text, self._selectable, wrap=True) if kind == "mono" else label(text, kind, selectable=self._selectable)
            else:
                value = label(v, selectable=self._selectable)
            value.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
            self._grid.addWidget(name, r, 0, Qt.AlignTop)
            self._grid.addWidget(value, r, 1)
