# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""The firmwares of one box: one row each, one of them chosen. A row never writes: the only button that does is below the table
(write_bar.py). Only drawing: what is chosen and what may be written is decided in firmware_panel.py."""
from __future__ import annotations

from collections import Counter

from PySide6.QtCore import QPoint, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath
from PySide6.QtWidgets import QAbstractButton, QFrame, QHBoxLayout, QMenu, QSizePolicy, QVBoxLayout, QWidget

from ..operations.choices import Choice
from ..packages.levels import PROVEN, SHORT
from . import theme
from .firmware_info import firmware_info, shown_purpose
from .info_button import Info, InfoButton
from .menu_button import MenuButton
from .widgets import ElidedLabel, Mark, breakable, label

VERSION, LEVEL = 120, 100           # widths of these columns


class _Radio(QAbstractButton):
    """The dot of a row. The Tab key goes to that of the chosen row, the arrow keys choose the row above or below."""
    stepped = Signal(int)

    def __init__(self):
        super().__init__()
        self.setCheckable(True)
        self.setFixedSize(22, 22)
        self.setFocusPolicy(Qt.NoFocus)

    def show_chosen(self, on: bool) -> None:
        self.setChecked(on)
        self.setFocusPolicy(Qt.TabFocus if on else Qt.NoFocus)

    def nextCheckState(self) -> None:
        """What is chosen is said by the page, not by the press."""

    def mouseDoubleClickEvent(self, event) -> None:
        """Nothing, as for the row around it."""

    def keyPressEvent(self, event) -> None:
        step = {Qt.Key_Up: -1, Qt.Key_Left: -1, Qt.Key_Down: 1, Qt.Key_Right: 1}.get(event.key())
        if step:
            return self.stepped.emit(step)
        super().keyPressEvent(event)

    def paintEvent(self, _) -> None:
        p, on = QPainter(self), self.isChecked()
        p.setRenderHint(QPainter.Antialiasing)
        ring = QPainterPath()
        ring.addEllipse(QRectF(4, 4, 14, 14))
        hole = 4.5 if on else 1.5
        ring.addEllipse(QRectF(4 + hole, 4 + hole, 14 - 2 * hole, 14 - 2 * hole))
        p.fillPath(ring, QColor(theme.TEXT if on else theme.TEXT_OFF))


class FirmwareRow(QWidget):
    pressed = Signal()
    stepped = Signal(int)
    versions_opened = Signal()
    version_picked = Signal(str)

    def __init__(self):
        super().__init__()
        self.setMinimumHeight(theme.ROW)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(9, 0, 10, 0)
        lay.setSpacing(0)
        self.radio = _Radio()
        self.radio.clicked.connect(self.pressed)
        self.radio.stepped.connect(self.stepped)
        self.name = ElidedLabel("name", Qt.ElideMiddle).fit()       # of any length; two builds often differ only at the end
        self.purpose = ElidedLabel("tertiary")
        self.full = label("", "name")                   # the whole name, when the shortened one could be another row
        self.full.hide()
        self.versions = MenuButton()
        self.versions.clicked.connect(lambda: self.open_versions())
        self.mark, self.level = Mark(), label("", "secondary", wrap=False)
        self.info = InfoButton("the firmware", self._explain)
        version, level = QWidget(), QWidget()
        for cell, width, parts in ((version, VERSION, (self.versions,)), (level, LEVEL, (self.mark, self.level))):
            cell.setFixedWidth(width)
            inner = QHBoxLayout(cell)
            inner.setContentsMargins(0, 0, 0, 0)
            inner.setSpacing(6)
            for part in parts:
                inner.addWidget(part)
            inner.addStretch(1)
        lay.addWidget(self.radio)
        lay.addSpacing(8)
        lay.addWidget(self.name)
        lay.addWidget(self.full, 1)
        lay.addSpacing(8)
        lay.addWidget(self.purpose, 1)
        for part in (version, level, self.info):
            lay.addWidget(part)
        self.choice: Choice | None = None
        self._all: tuple[Choice, ...] = ()
        self._levels: dict[str, str] = {}
        self._model, self._record, self._shown, self._chosen = "", None, None, False
        self.hot = False                    # the mouse is on the row

    def _explain(self) -> Info:
        return firmware_info(self.choice, self._all, self._levels.get(self.choice.version, ""), self._model, self._record)

    def show_choice(self, choice: Choice, versions: tuple[Choice, ...], levels: dict[str, str], model: str, record: dict | None) -> None:
        """`choice` is the one of `versions` to show. `levels`: by version. `record`: what this computer wrote last to the box, for
        the (i): another computer may have written since."""
        self.choice, self._all, self._levels, self._model, self._record = choice, versions, levels, model, record
        written = choice.recorded_version(record)
        shown = (choice, versions, tuple(levels.items()), written)
        if shown == self._shown:            # every scan comes through here
            return
        self._shown = shown
        last = f"last written{f': {written}' if written != choice.version else ''}" if written else ""
        self.purpose.set("  ·  ".join(x for x in (shown_purpose(choice), last) if x))
        self.versions.set_words(choice.shown_version if choice.ready else choice.version and f"{choice.version}, no file" or "no file",
                                len(versions) > 1)
        self.versions.setAccessibleName(f"Version of {choice.name}: {choice.shown_version}")
        level = levels.get(choice.version, "") if choice.version else ""
        self.mark.set({PROVEN: "ok", "": ""}.get(level, "warning"))
        self.level.setText(SHORT.get(level, ""))
        self.info.set_about(choice.label)
        self._say()

    def show_name(self, short: str) -> None:
        """`short`: the name for this table, see FirmwareTable."""
        self.name.set(short)
        self.name.setAccessibleName(self.choice.name)

    def show_full_name(self, on: bool) -> None:
        self.full.setText(breakable(self.choice.name))
        for w, visible in ((self.full, on), (self.name, not on), (self.purpose, not on)):
            w.setVisible(visible)

    def set_chosen(self, on: bool) -> None:
        self._chosen = on
        self.radio.show_chosen(on)
        self._say()
        self.update()

    def _say(self) -> None:
        self.radio.setAccessibleName(f"{self.choice.label}, {self.level.text() or 'no file'}{', chosen' if self._chosen else ''}")

    def open_versions(self) -> QMenu:
        """The list of versions, newest first. Made anew each time: packages come and go."""
        self.versions_opened.emit()
        menu = QMenu(self)
        for c in self._all:
            action = menu.addAction(f"{c.shown_version}\t{SHORT.get(self._levels.get(c.version, ''), '') if c.ready else 'no file'}")
            action.setCheckable(True)
            action.setChecked(c.version == self.choice.version)
            action.triggered.connect(lambda _=False, version=c.version: self.version_picked.emit(version))
        menu.setMinimumWidth(176)
        menu.aboutToHide.connect(menu.deleteLater)
        menu.popup(self.versions.mapToGlobal(QPoint(-28, self.versions.height() + 2)))
        return menu

    def enterEvent(self, event) -> None:
        self._heat(True)
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._heat(False)
        super().leaveEvent(event)

    def _heat(self, on: bool) -> None:
        """The table draws it: see its paintEvent."""
        self.hot = on
        self.parentWidget().update()

    def mouseDoubleClickEvent(self, event) -> None:
        """Nothing: the first of the two clicks may have been for what stood here before, as the tile of a box."""

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.LeftButton:
            self.pressed.emit()


class FirmwareTable(QFrame):
    """The rows in one frame. The owner of the table connects each new row."""

    def __init__(self, connect):
        super().__init__()
        self.setObjectName("table")
        self._connect = connect
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        self._lay = QVBoxLayout(self)
        self._lay.setContentsMargins(1, 1, 1, 1)
        self._lay.setSpacing(1)                 # the line between two rows
        self.rows: list[FirmwareRow] = []

    def need(self, count: int) -> None:
        """At least this many rows exist, and exactly this many are visible."""
        while len(self.rows) < count:
            row = FirmwareRow()
            self._connect(row)
            self.rows.append(row)
            self._lay.addWidget(row)
        for i, row in enumerate(self.rows):
            row.setVisible(i < count)
        self.setVisible(bool(count))

    def name_rows(self) -> None:
        """The short names, or for all the whole ones as soon as two short ones are the same. Names that still read the same in
        their column are written out."""
        shown = [r for r in self.rows if r.choice and not r.isHidden()]
        short = {r: r.choice.short or r.choice.name for r in shown}
        if len(set(short.values())) < len(shown):
            short = {r: r.choice.name for r in shown}
        for r in shown:
            r.show_name(short[r])
        room = max(60, self.width() - 41 - VERSION - LEVEL - 45)
        read = {r: r.name.shown_in(room) for r in shown}
        count = Counter(read.values())
        for r in shown:
            r.show_full_name(count[read[r]] > 1)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.name_rows()

    def paintEvent(self, event) -> None:
        """The frame, the grey of the chosen row and of the one below the mouse, and the lines: one shape, round at its corners."""
        super().paintEvent(event)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        inside = QPainterPath()
        inside.addRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), theme.RADIUS - 1, theme.RADIUS - 1)
        p.setClipPath(inside)
        for i, row in enumerate(r for r in self.rows if not r.isHidden()):
            if i:
                p.fillRect(QRectF(1, row.y() - 1, self.width() - 2, 1), QColor(theme.LINE))
            if row.radio.isChecked() or row.hot:
                top = 1 if not i else row.y()
                p.fillRect(QRectF(1, top, self.width() - 2, row.y() + row.height() + (1 if row.y() + row.height() > self.height() - 4 else 0) - top),
                           QColor(theme.SELECTED if row.radio.isChecked() else theme.HOVER))

    def minimumSizeHint(self) -> QSize:
        return QSize(420, self.sizeHint().height())
