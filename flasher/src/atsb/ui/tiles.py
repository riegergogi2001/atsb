# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""Several boxes at once: equal tiles, two or more in a row, each with its front. A press opens or chooses one. For the running boxes of the
live side and for the connected ones of the firmware side. Only drawing: the pages say what stands on a tile."""
from __future__ import annotations

from dataclasses import dataclass, field
from itertools import zip_longest

from PySide6.QtCore import QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QAbstractButton, QAbstractScrollArea, QGridLayout, QHBoxLayout, QSizePolicy, QVBoxLayout, QWidget

from ..devices.front import Front
from . import theme
from .front_view import FrontView
from .widgets import Dot, ElidedLabel, label, tip

GAP = 14
AROUND, HEAD = 24, 43        # of a tile, beside its drawing and above and below it
WIDEST = 520                # if they do not all fit: a tile that would be wider makes room for one more in the row
READABLE = 330              # no tile gets narrower than this to make them all fit


@dataclass(frozen=True)
class Face:
    """What a tile shows. `key`: handed out when it is pressed. `more`: small words behind the name. `side`: at the right. `there`: False for
    a box that fell silent. `levels`: see FrontView."""
    key: str
    name: str
    more: str
    side: str
    status: str
    front: Front | None
    there: bool = True
    enabled: bool = True
    levels: dict[tuple[str, int], float] | None = field(default=None, hash=False)


class Tile(QAbstractButton):
    """Space, Return and Enter open it like a press of the mouse. Boxes come and go, and a tile can become that of another one: a press
    counts only for the box that was on it from the press to the release, and the keyboard does not stay on it."""
    chosen = Signal(str)                # key of its box

    def __init__(self, live: bool):
        super().__init__()
        self._live = live
        self._key = self._pressed_on = ""
        self.pressed.connect(self._remember)
        self.clicked.connect(self._released)
        self.setFocusPolicy(Qt.TabFocus)
        self.setCursor(Qt.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.dot, self.name, self.more = Dot(), ElidedLabel("name", Qt.ElideMiddle).fit(), ElidedLabel("tertiary", Qt.ElideMiddle)
        self.side = label("", "secondary", wrap=False)
        self.front = FrontView(live=live)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 9, 12, 10)
        lay.setSpacing(7)
        head = QHBoxLayout()
        head.setSpacing(theme.S2)
        for part, stretch in ((self.dot, 0), (self.name, 0), (self.more, 1), (self.side, 0)):
            head.addWidget(part, stretch)
        lay.addLayout(head)
        lay.addWidget(self.front)
        lay.addStretch(1)
        for w in (self.dot, self.name, self.more, self.side, self.front):
            w.setAttribute(Qt.WA_TransparentForMouseEvents)

    def _remember(self) -> None:
        self._pressed_on = self._key

    def _released(self) -> None:
        if self._pressed_on == self._key:
            self.chosen.emit(self._key)

    def show_face(self, face: Face | None) -> None:
        """None: there is no box for it now."""
        if not (face and face.enabled and face.key == self._key):
            # First: Qt would hand the focus of a dead tile to its neighbour. Also while another program is in front, else it comes back.
            self.clearFocus()
        self._key = face.key if face else ""
        self.setVisible(bool(face))
        if not face:
            return
        self.setEnabled(face.enabled)
        tip(self, face.more)                        # shortened in a narrow tile
        self.dot.set(face.status)
        self.name.set(face.name)
        self.more.set(face.more)
        self.side.setText(face.side)
        self.setAccessibleName(", ".join(x for x in (face.name, face.more, face.side) if x))
        self.front.show_box(face.front, face.name, frozenset(("power",)) if face.there else frozenset(), face.there)
        if self._live:
            self.front.show_levels(face.levels)

    def keyPressEvent(self, event) -> None:
        if event.key() in (Qt.Key_Return, Qt.Key_Enter):
            return self.click()
        super().keyPressEvent(event)

    def sizeHint(self) -> QSize:
        return QSize(380, self.height())

    def paintEvent(self, _) -> None:
        p, hot = QPainter(self), self.isEnabled() and self.underMouse()
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor(theme.TEXT_OFF if hot else theme.FRAME), 1))
        p.setBrush(QColor(theme.SELECTED if hot and self.isDown() else theme.HOVER if hot else theme.SURFACE))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), 8, 8)


class TileGrid(QWidget):
    """The tiles, arranged anew whenever the boxes or the room change."""
    opened = Signal(str)                # key of a box

    def __init__(self, live=False):
        """`live`: with a meter at every socket."""
        super().__init__()
        self._live = live
        self._grid = QGridLayout(self)
        self._grid.setContentsMargins(theme.MARGIN, 0, theme.MARGIN, theme.S4)
        self._grid.setSpacing(GAP)
        self.tiles: list[Tile] = []
        self._count = 0
        self._placed = None

    def show_faces(self, faces: list[Face]) -> None:
        """These boxes, in this order, and no others."""
        self._count = len(faces)
        while len(self.tiles) < len(faces):
            tile = Tile(self._live)
            tile.chosen.connect(self.opened)
            self.tiles.append(tile)
        for tile, face in zip_longest(self.tiles, faces):
            tile.show_face(face)
        self._arrange()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._arrange()

    def minimumSizeHint(self) -> QSize:
        """The tiles have fixed sizes: without this they would keep a window that gets narrower from narrowing the grid."""
        return QSize(0, super().minimumSizeHint().height())

    def _tallest(self, width: int) -> int:
        """Height that every tile of this width gets: another box can have another shape."""
        return max((t.front.height_for(width - AROUND) for t in self.tiles[:self._count]), default=0) + HEAD

    def _columns(self, room: int, high: int) -> int:
        """As few as possible, so as large as possible, while all boxes are seen at once. If that cannot be, the page scrolls."""
        for columns in range(2, max(2, self._count) + 1):
            width = (room - (columns - 1) * GAP) // columns
            rows = -(-self._count // columns)
            if width >= READABLE and rows * (self._tallest(width) + GAP) - GAP + theme.S4 <= high:
                return columns
        return max(2, -(-(room + GAP) // (WIDEST + GAP)))

    def _arrange(self) -> None:
        area = self.parentWidget()
        while area and not isinstance(area, QAbstractScrollArea):
            area = area.parentWidget()
        room, high = self.width() - 2 * theme.MARGIN, area.viewport().height() if area else self.height()
        columns = self._columns(room, high)
        heights = tuple(t.front.height_for(100) for t in self.tiles[:self._count])
        if (columns, heights, room) == self._placed:
            return
        self._placed = columns, heights, room
        for c in range(max(columns, self._grid.columnCount())):
            self._grid.setColumnStretch(c, 1 if c < columns else 0)
        width = (room - (columns - 1) * GAP) // columns
        tallest = self._tallest(width)
        for i, tile in enumerate(self.tiles):
            tile.setFixedSize(width, tallest)           # equal, whatever the boxes look like
            tile.front.setFixedHeight(tile.front.height_for(width - AROUND))
            self._grid.addWidget(tile, i // columns, i % columns, Qt.AlignTop | Qt.AlignLeft)
        self._grid.setRowStretch(len(self.tiles) // columns + 1, 1)
