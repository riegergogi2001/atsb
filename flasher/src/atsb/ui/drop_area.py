# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""The place for a firmware file: a large field with a button while there is none, one line with its name afterwards. A file can also be
dropped anywhere on the window: main.py takes it."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QMimeData, Qt
from PySide6.QtWidgets import QBoxLayout, QFrame, QSizePolicy

from . import theme
from .widgets import button, label

NOTHING = "Drop a firmware file here"


def dropped_file(data: QMimeData) -> Path | None:
    """The one file that is dragged. None for several, for a folder and for anything that is not on this computer."""
    urls = data.urls()
    file = Path(urls[0].toLocalFile()) if len(urls) == 1 and urls[0].isLocalFile() else None
    return file if file and file.is_file() else None


class DropArea(QFrame):
    """`select`: called by its button."""

    def __init__(self, select):
        super().__init__()
        self.setObjectName("drop")
        self._lay = QBoxLayout(QBoxLayout.TopToBottom, self)
        self.words, self.select = label("", "secondary", wrap=False, selectable=True), button("Select file…", select)
        self.select.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self._lay.addStretch(1)
        self._lay.addWidget(self.words, 0, Qt.AlignCenter)
        self._lay.addWidget(self.select, 0, Qt.AlignCenter)
        self._lay.addStretch(1)
        self._lay.setSpacing(theme.S3)
        self.show_file("")

    def show_file(self, name: str) -> None:
        """`name`: empty while no file is selected."""
        self._lay.setDirection(QBoxLayout.RightToLeft if name else QBoxLayout.TopToBottom)
        self._lay.setStretch(0, 1)
        self._lay.setStretch(3, 0 if name else 1)
        self._lay.setContentsMargins(*([theme.S2] * 4 if name else [theme.S4] * 4))
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed if name else QSizePolicy.Expanding)
        self.words.setText(name or NOTHING)

    def set_hot(self, on: bool) -> None:
        """A file is held over the window."""
        self.setProperty("hot", on)
        self.style().unpolish(self)
        self.style().polish(self)
