# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""One quiet line below the header when there is something new. It can be put away until the next start,
unless this program has to be updated before it writes again.

It takes its room from the drawing, so the rows and the button below stay where they are."""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QSizePolicy, QVBoxLayout, QWidget

from .. import APP_NAME
from ..updates.updater import Found
from . import theme
from .widgets import ElidedLabel, button
from .write_button import no_arrows

HEIGHT = 36
NAMED = 2                   # more are only counted


def summary(found: Found) -> str:
    """The new versions in a few words, the program first. Empty if nothing can be downloaded."""
    names = [f"{APP_NAME} {found.program.version}"] if found.program else []
    names += [f"{p.data.get('short') or p.name} {p.version}" for p in found.firmware]
    if not names:
        return ""
    more = f" and {len(names) - NAMED} more" if len(names) > NAMED else ""
    return f"{'Updates' if len(names) > 1 else 'Update'} available: {', '.join(names[:NAMED])}{more}"


class UpdateNotice(QWidget):
    """Hidden as long as there is nothing to say."""
    opened = Signal()

    def __init__(self):
        super().__init__()
        self._put_away = False
        outer = QVBoxLayout(self)
        outer.setContentsMargins(theme.MARGIN, 0, theme.MARGIN, theme.S3)
        frame = QFrame()
        frame.setObjectName("table")
        frame.setFixedHeight(HEIGHT)
        outer.addWidget(frame)
        lay = QHBoxLayout(frame)
        lay.setContentsMargins(theme.S3 + 2, 0, theme.S3 + 2, 0)
        lay.setSpacing(theme.S4)
        self.words = ElidedLabel()
        self.show_, self.later = no_arrows(button("Show", self.opened.emit, "link")), no_arrows(button("Later", self._away, "link"))
        for b, name in ((self.show_, "Show the updates"), (self.later, "Hide this notice until the next start")):
            b.setAccessibleName(name)
            b.setAutoDefault(False)
            b.setFocusPolicy(Qt.TabFocus)
        lay.addWidget(self.words, 1)
        lay.addWidget(self.show_)
        lay.addWidget(self.later)
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        self.hide()

    def show_found(self, found: Found, required: bool) -> None:
        """Name what is new, unless the user put the line away. `required`: it stays."""
        self.words.set(summary(found))
        self.later.setVisible(not required)
        self.setVisible(bool(summary(found)) and (required or not self._put_away))

    def _away(self) -> None:
        self._put_away = True
        self.hide()
