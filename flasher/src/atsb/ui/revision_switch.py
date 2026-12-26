# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""Which revision of a box the page is about. Two revisions are two different boxes inside, so a firmware of one is never for the other.

With a stagebox connected its own revision is on and the others are grey: that is not a choice. Without one, each can be looked at."""
from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QHBoxLayout, QWidget

from .switch import Switch
from .widgets import tip


class RevisionSwitch(QWidget):
    """Hidden for a box that has only one revision."""
    picked = Signal(str)                # id of the revision

    def __init__(self):
        super().__init__()
        self._lay = QHBoxLayout(self)
        self._lay.setContentsMargins(0, 0, 0, 0)
        self._ids: tuple[str, ...] = ()
        self.switch: Switch | None = None
        self.hide()

    def show_revisions(self, revisions, current, connected: bool) -> None:
        """`current`: the revision of the page. `connected`: it is that of a stagebox, which nobody can change."""
        ids = tuple(r.id for r in revisions)
        if ids != self._ids:
            self._make(ids)
        self.setVisible(len(ids) > 1 and current is not None)
        if self.isHidden():
            return
        self.switch.blockSignals(True)              # the page says what is on: that is no press
        self.switch.open(ids.index(current.id))
        self.switch.blockSignals(False)
        for r, b in zip(revisions, self.switch.buttons, strict=True):
            b.setEnabled(not connected or r is current)
            b.setAccessibleName(f"{r.name}{', connected' if connected and r is current else ''}")
            tip(b, r.name)

    def _make(self, ids: tuple[str, ...]) -> None:
        if self.switch:
            self._lay.removeWidget(self.switch)
            self.switch.deleteLater()
        self._ids, self.switch = ids, Switch(*(f"Rev {i}" for i in ids)) if len(ids) > 1 else None
        if self.switch:
            for b in self.switch.buttons:
                b.setProperty("narrow", True)       # beside the state there must be room in the smallest window
            self._lay.addWidget(self.switch)
            self.switch.changed.connect(lambda i: self.picked.emit(self._ids[i]))
