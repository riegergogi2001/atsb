# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""The disclaimer: before the first use with a box to tick, later under Help together with the keys. The words come
from core/terms.py."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QCheckBox, QDialog, QGridLayout, QVBoxLayout

from .. import APP_NAME, __version__
from . import theme
from .widgets import button, label, row

WIDTH = 520
KEYS = (("Arrows", "Select a firmware (does not write)"), ("Tab", "Move to the next control"),
        ("Space", "Activate the focused control; the amber button writes"), ("Esc", "Cancel a pending write, or go back"))


class TermsWindow(QDialog):
    def __init__(self, parent, services):
        super().__init__(parent)
        self.s = services
        accepted = services.terms_accepted
        self.setWindowTitle(APP_NAME)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(theme.MARGIN, theme.S4, theme.MARGIN, theme.S4)
        lay.setSpacing(theme.S2)
        lay.addWidget(label(f"{APP_NAME} {__version__}" if accepted else "Before you use ATSB", "title"))
        if accepted:
            keys = QGridLayout()
            keys.setHorizontalSpacing(theme.S4)
            keys.setVerticalSpacing(theme.S1)
            keys.setColumnStretch(1, 1)
            for i, (key, what) in enumerate(KEYS):
                keys.addWidget(label(key, "strong", wrap=False), i, 0)
                keys.addWidget(label(what, "secondary"), i, 1)
            lay.addLayout(keys)
            lay.addSpacing(theme.S2)
            lay.addWidget(label("Disclaimer", "strong"))
        lay.addSpacing(theme.S1)
        for text in services.terms.paragraphs:
            lay.addWidget(label(text))
        lay.addSpacing(theme.S2)
        self.tick = QCheckBox("I have read and accept this disclaimer")
        self.go = button("Close" if accepted else "Continue", self._done)
        self.go.setAutoDefault(False)
        self.go.setEnabled(accepted)
        self.tick.setVisible(not accepted)
        self.tick.toggled.connect(self.go.setEnabled)
        lay.addLayout(row(self.tick, None, self.go))
        lay.addWidget(label(f"Text of {services.terms.date}. " + ("Accepted on this computer." if accepted else
                            "Acceptance is required before writing. The text remains available under Help."), "small"))
        self.setFixedSize(WIDTH, lay.heightForWidth(WIDTH))
        self.setAttribute(Qt.WA_DeleteOnClose)

    def _done(self) -> None:
        if not self.s.terms_accepted:
            if not self.tick.isChecked():
                return
            self.s.accept_terms(self.s.terms.version)
        self.accept()
