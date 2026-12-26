# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""Bottom of the firmware side: one short line at the left, one button at the right. What is not needed at every look is behind the (i).

Only drawing: firmware_panel.py says what is shown."""
from __future__ import annotations

import time
from dataclasses import dataclass

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QProgressBar, QPushButton, QSizePolicy, QWidget

from . import theme
from .info_button import Info, InfoButton
from .widgets import ElidedLabel, Mark, label
from .write_button import WriteButton, no_arrows


@dataclass(frozen=True)
class Line:
    """The one line. `head`: what happened or what to know, shortened if it does not fit. `words`: what to do, never shortened: it
    is where “Unplug all XLRs” stands. `mark`: ok, warning, blocked or nothing."""
    words: str
    info: Info
    head: str = ""
    mark: str = ""


class Pace:
    """How long a write still takes, from how fast its blocks went. A second part, as of the controller, starts anew."""
    SURE = 2.0                          # seconds before it says anything

    def __init__(self, clock=time.monotonic):
        self._clock, self._start = clock, None

    def left(self, done: int, total: int) -> str:
        """As 0:12, empty while it is not known."""
        now, start = self._clock(), self._start
        if not total:
            self._start = None
            return ""
        if not start or start[2] != total or done < start[1]:
            self._start = start = (now, done, total)
        since, first, _ = start
        if now - since < self.SURE or done == first:
            return ""
        seconds = round((total - done) * (now - since) / (done - first))
        return f"{seconds // 60}:{seconds % 60:02d}"


class WriteBar(QWidget):
    def __init__(self):
        super().__init__()
        self.setObjectName("actionbar")
        self.setAttribute(Qt.WA_StyledBackground)
        self.setFixedHeight(theme.ACTION_BAR)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(theme.MARGIN, 0, theme.MARGIN, 0)
        lay.setSpacing(10)
        self.mark = Mark(size=16)
        self.head, self.words = ElidedLabel("strong").fit(), label("", wrap=False)
        self.words.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Preferred)
        self._info = Info()
        self.info = InfoButton("this step", lambda: self._info)
        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        self.bar.setAccessibleName("Progress of the write")
        self.percent = label("", wrap=False)
        self.percent.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.percent.setFixedWidth(40)
        self.left, self._pace = label("", "tertiary", wrap=False), Pace()
        self.left.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.left.setFixedWidth(56)
        self.quiet, self.write = no_arrows(QPushButton()), WriteButton()
        self.quiet.setAutoDefault(False)
        for b in (self.quiet, self.write):
            b.setProperty("wide", True)
        for part in (self.mark, self.head, self.words):
            lay.addWidget(part)
        lay.addSpacing(-4)                          # the (i) has its own room around it
        lay.addWidget(self.info)
        lay.addWidget(self.bar, 1000)               # takes the whole line while it is there
        lay.addWidget(self.percent)
        lay.addWidget(self.left)
        lay.addStretch(1)
        lay.addWidget(self.quiet)
        lay.addWidget(self.write)

    def show_line(self, line: Line) -> None:
        self._info = line.info
        self.mark.set(line.mark)
        self.mark.setVisible(bool(line.mark))
        self.head.set(line.head)
        self.head.setVisible(bool(line.head))
        self.words.setText(line.words)
        self.words.setProperty("role", "secondary" if line.head else "")
        self.words.style().polish(self.words)
        self.info.setVisible(bool(line.info.text()))

    def show_buttons(self, write: bool, quiet: str = "") -> None:
        """`quiet`: the word on the one that writes nothing, empty for none."""
        self.write.setVisible(write)
        self.quiet.setText(quiet or self.quiet.text())
        self.quiet.setVisible(bool(quiet))

    def show_progress(self, done: int, total: int, on=True) -> None:
        """`total` 0: nothing measurable yet, the bar only shows that something runs."""
        self.bar.setVisible(on)
        self.percent.setVisible(on and bool(total))
        left = self._pace.left(done, total if on else 0)
        self.left.setText(f"{left} left" if left else "")
        self.left.setVisible(on and bool(left))
        if on:
            self.bar.setRange(0, total)
            self.bar.setValue(done)
            self.percent.setText(f"{100 * done // total} %" if total else "")
