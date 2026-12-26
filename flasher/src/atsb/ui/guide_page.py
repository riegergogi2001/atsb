# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""A document inside the program, such as the user guide: it must open without a network. Read when it is opened for the first time, not
at each start."""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFont, QTextBlockFormat, QTextCursor, QTextFormat, QTextFrameFormat, QTextLength, QTextTable
from PySide6.QtWidgets import QTextBrowser, QWidget

from ..platform.paths import page_file
from . import theme
from .widgets import ActionBar, button, content, page_head, page_layout

SIZES = {2: 16, 3: 14}                  # of the headings
ABOVE = {0: 0, 2: 22}                   # free room above a heading of this level
WIDEST = 720                            # longer lines are hard to read


class GuidePage(QWidget):
    """One document, set for reading. `buttons`: more of them beside Back, each a text and what it does."""
    closed = Signal()

    def __init__(self, title: str, file: str, buttons=()):
        super().__init__()
        self._file = file
        outer = page_layout(self)
        outer.addWidget(page_head(title))
        body, lay = content()
        lay.setContentsMargins(theme.MARGIN, 0, theme.MARGIN, 0)
        self.text = QTextBrowser()
        self.text.setObjectName("guide")
        self.text.setOpenLinks(False)
        self.text.setAccessibleName(title)
        self.text.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        lay.addWidget(self.text, 1)
        outer.addWidget(body, 1)
        bar = ActionBar()
        for text, act in buttons:
            bar.add(button(text, act))
        bar.add(button("Back", self.closed.emit))
        outer.addWidget(bar)

    def showEvent(self, event) -> None:
        if self.text.document().isEmpty():
            self._read()
        super().showEvent(event)

    def resizeEvent(self, event) -> None:
        """The scroll bar at the edge of the page, the lines no longer than they can be read."""
        super().resizeEvent(event)
        self.text.setViewportMargins(0, 0, max(0, self.width() - 2 * theme.MARGIN - WIDEST), 0)

    def _read(self) -> None:
        document = self.text.document()
        document.setDocumentMargin(0)
        title, _, words = page_file(self._file).read_text("utf-8").partition("\n")
        self.text.setMarkdown(words if title.startswith("# ") else f"{title}\n{words}")      # the page has a title already
        block = document.begin()
        while block.isValid():
            self._set_block(block)
            block = block.next()
        for frame in document.rootFrame().childFrames():
            if isinstance(frame, QTextTable):
                self._set_table(frame)
        self.text.moveCursor(QTextCursor.Start)

    @staticmethod
    def _set_block(block) -> None:
        """The room between lines and around headings, which Markdown in Qt leaves out."""
        level, cursor = block.blockFormat().headingLevel(), QTextCursor(block)
        shape = QTextBlockFormat()
        shape.setLineHeight(130, QTextBlockFormat.ProportionalHeight.value)
        listed, in_table = block.textList() is not None, cursor.currentTable() is not None
        shape.setTopMargin(ABOVE.get(level, 16))
        shape.setBottomMargin(0 if in_table else 4 if listed else 8)
        cursor.mergeBlockFormat(shape)
        if level:
            cursor.select(QTextCursor.BlockUnderCursor)
            words = cursor.charFormat()
            words.clearProperty(QTextFormat.FontSizeAdjustment)     # else it wins over the size below
            font = QFont(words.font())
            font.setPixelSize(SIZES.get(level, theme.FONT))
            font.setWeight(QFont.Weight(theme.WEIGHT))
            words.setFont(font)
            cursor.setCharFormat(words)

    @staticmethod
    def _set_table(table: QTextTable) -> None:
        shape = table.format()
        shape.setBorder(0)
        shape.setCellSpacing(0)
        shape.setCellPadding(6)
        shape.setTopMargin(4)
        shape.setBottomMargin(10)
        shape.setBorderStyle(QTextFrameFormat.BorderStyle_None)
        shape.setWidth(QTextLength(QTextLength.PercentageLength, 100))
        table.setFormat(shape)
