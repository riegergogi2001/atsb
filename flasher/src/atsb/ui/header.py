# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""Top line of the first page: the box, which is a menu, the switch between its firmware and its live side, one short word on its
state, and its revision. Only drawing: home.py and live_page.py say what stands there."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QMenu, QSizePolicy, QWidget

from . import theme
from .menu_button import MenuButton
from .revision_switch import RevisionSwitch
from .switch import Switch
from .widgets import Dot, ElidedLabel

FIRMWARE, LIVE = range(2)


@dataclass(frozen=True)
class Entry:
    """One line of the menu. `more`: small words behind the name. `choose`: None for a line between two groups."""
    name: str = ""
    more: str = ""
    choose: Callable[[], None] | None = None
    on: bool = False
    enabled: bool = True


@dataclass(frozen=True)
class Heading:
    """What the line shows. `status` of the dot: ok, warning, blocked, or neutral for an empty one."""
    title: str
    status: str
    state: str
    entries: tuple[Entry, ...] = ()


class Header(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedHeight(theme.HEADER)
        self.box, self.switch = MenuButton(theme.FONT_TITLE, theme.WEIGHT), Switch("Firmware", "Live")
        self.dot, self.state = Dot(), ElidedLabel("secondary", Qt.ElideMiddle).fit()     # serial numbers differ at their end
        self.revisions = RevisionSwitch()
        self.heading: Heading | None = None
        self.state.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.box.clicked.connect(lambda: self.open_menu())
        lay = QGridLayout(self)
        lay.setContentsMargins(theme.MARGIN, 0, theme.MARGIN, 0)
        lay.setHorizontalSpacing(theme.S3)
        for column, stretch in enumerate((1, 0, 1)):        # equal sides: the switch is in the middle
            lay.setColumnStretch(column, stretch)
        for column, parts in ((0, (self.box, None)), (2, (None, self.dot, self.state, self.revisions))):
            side = QWidget()
            side.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
            inner = QHBoxLayout(side)
            inner.setContentsMargins(0, 0, 0, 0)
            inner.setSpacing(theme.S2)
            for part in parts:
                inner.addStretch(1) if part is None else inner.addWidget(part)
            lay.addWidget(side, 0, column)
        lay.addWidget(self.switch, 0, 1, Qt.AlignCenter)

    def show_heading(self, h: Heading) -> None:
        self.heading = h
        self.box.set_words(h.title, bool(h.entries))
        self.box.setAccessibleName(f"Box: {h.title}")
        self.dot.set(h.status)
        self.state.set(h.state)

    def open_menu(self) -> QMenu:
        """Made anew each time: boxes come and go."""
        menu = QMenu(self)
        for e in self.heading.entries:
            if not e.choose:
                menu.addSeparator()
                continue
            action = menu.addAction(e.name.replace("&", "&&") + (f"\t{e.more.replace('&', '&&')}" if e.more else ""))
            action.setCheckable(True)
            action.setChecked(e.on)
            action.setEnabled(e.enabled)
            action.triggered.connect(lambda _=False, choose=e.choose: choose())
        menu.aboutToHide.connect(menu.deleteLater)
        menu.popup(self.box.mapToGlobal(self.box.rect().bottomLeft()))
        return menu
