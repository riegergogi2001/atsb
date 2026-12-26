# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""The front of a box, from its data (devices/front.py): as wide and high as it fits, in the middle. On the live page with the level
of every socket and the gain and 48 V of every input.

The drawing is kept as a picture and only the meters that changed are drawn again: eight boxes at once must cost next to nothing."""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRect, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPixmap
from PySide6.QtWidgets import QSizePolicy, QWidget

from ..devices.front import Front
from .front_painter import BRIGHT, PLAIN, WORDS, FrontPainter

# Of a meter, from the bottom: the level in dBFS from which a segment is lit.
SEGMENTS = (-60, -50, -42, -36, -30, -25, -21, -17, -13, -9, -5, -1)
HOT, CLIP = 9, 11                   # first amber and first red segment
GREEN, AMBER, RED, DARK = "#34c759", "#f0ad22", "#ff453a", "#171a21"       # as the front, the same in both appearances
FRAME_MS, FALL = 50, 2.0            # a level goes up at once and falls by so many dB in each picture
FLOOR = -94.0                       # nothing
HOLD = 40                           # steps for which the highest segment stays lit, a bit more than a second
ABSENT = .38                        # how much is seen of a box that is not there


def level_text(db: float) -> str:
    """Whole decibels; an en dash for anything below the scale."""
    return f"{db:.0f}".replace("-0", "0") if db > SEGMENTS[0] else "–"


def lit_segments(db: float) -> int:
    return sum(db >= s for s in SEGMENTS)


class FrontView(QWidget):
    def __init__(self, live=False):
        """`live`: with a meter at the right of every socket."""
        super().__init__()
        self._live = live
        self._front, self._name, self._lit, self._there = PLAIN, "", frozenset(), True
        self._target: dict[tuple[str, int], float] | None = None
        self._shown: dict[tuple[str, int], float] = {}
        self._peaks: dict[tuple[str, int], tuple[int, int]] = {}        # highest lit segments, and the steps they stay
        self._preamps: dict[int, tuple[int, bool]] = {}
        self._picture: tuple[object, QPixmap] | None = None
        self._fall = QTimer(self, interval=FRAME_MS)
        self._fall.timeout.connect(self._step)
        self.setMinimumSize(200, 87)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    # -- what is shown -----------------------------------------------------------------------------

    def show_box(self, front: Front | None, name: str, lit: frozenset[str] = frozenset(), there=True) -> None:
        """Without a drawing: a plain body with the name. `there`: False for a box that is not connected, drawn faintly."""
        front = front or PLAIN
        if there != self._there:
            self._there = there
            self.update()
        if (front, name, lit) != (self._front, self._name, self._lit):
            self._front, self._name, self._lit = front, name, lit
            self.setAccessibleName(f"Front of the {name}" + (", " + " and ".join(sorted(lit)) + " lit" if lit else ""))
            self.updateGeometry()
            self.update()

    def show_levels(self, values: dict[tuple[str, int], float] | None) -> None:
        """dBFS by channel, ("in" | "out", number). None: no reading, the meters are empty."""
        self._target = values
        words = {"in": "Inputs", "out": "Outputs"}
        self.setAccessibleDescription("No levels" if values is None else "; ".join(
            f"{words[side]}, dBFS: " + ", ".join(level_text(v) for (s, _), v in sorted(values.items()) if s == side)
            for side in words))
        self._step()
        if self.isVisible() and not self._fall.isActive():
            self._fall.start()

    def show_preamps(self, values: dict[int, tuple[int, bool]]) -> None:
        """Gain in dB and whether 48 V is on, by input. Empty: nothing below the sockets."""
        if values != self._preamps:
            self._preamps = values
            self.update()

    def _step(self) -> None:
        """One picture of the meters: only sockets whose number of lit segments changes are drawn again."""
        moving, target = False, self._target or {}
        for part in self._front.parts:
            if not part.channel:
                continue
            old, new = self._shown.get(part.channel, FLOOR), target.get(part.channel, FLOOR)
            now = new if new >= old or self._target is None else max(new, old - FALL)
            moving = moving or now != new
            self._shown[part.channel] = now
            lit, (peak, left) = lit_segments(now), self._peaks.get(part.channel, (0, 0))
            held = (lit, HOLD) if lit >= peak or self._target is None else (peak, left - 1) if left else (lit, HOLD)
            self._peaks[part.channel] = held
            moving = moving or held[0] > lit
            if lit != lit_segments(old) or held[0] != peak:
                self.update(self._place(self._meter(part)))
        if not moving:
            self._fall.stop()

    # -- geometry ----------------------------------------------------------------------------------

    def sizeHint(self) -> QSize:
        return QSize(round(self._front.width * 1.065), round(self._front.height * 1.065))

    def height_for(self, width: int) -> int:
        return round(width * self._front.height / self._front.width)

    def _scale(self) -> tuple[float, float, float]:
        """(scale, left edge, top edge) of the drawing in the widget."""
        w, h = self._front.width, self._front.height
        scale = min(self.width() / w, self.height() / h)
        return scale, (self.width() - w * scale) / 2, (self.height() - h * scale) / 2

    def _place(self, r: QRectF) -> QRect:
        scale, x, y = self._scale()
        return QRectF(x + r.x() * scale, y + r.y() * scale, r.width() * scale, r.height() * scale).toAlignedRect().adjusted(-1, -1, 1, 1)

    @staticmethod
    def _meter(part) -> QRectF:
        return QRectF(part.at[0] + 17.6, part.at[1] - 14.5, 4.6, 29.3)

    # -- drawing -----------------------------------------------------------------------------------

    def _drawing(self) -> QPixmap:
        """The front without what changes."""
        ratio = self.devicePixelRatioF()
        key = (self._front, self._name, self._lit, self.size(), ratio)
        if self._picture is None or self._picture[0] != key:
            picture = QPixmap(self.size() * ratio)
            picture.setDevicePixelRatio(ratio)
            picture.fill(Qt.transparent)
            p = QPainter(picture)
            front = self._scaled(p)
            front.draw(self._front)
            if self._front is PLAIN:
                front.text(QPointF(PLAIN.width / 2, PLAIN.height / 2 + 9), self._name, 26, "center", BRIGHT, bold=True)
            p.end()
            self._picture = key, picture
        return self._picture[1]

    def _scaled(self, p: QPainter) -> FrontPainter:
        p.setRenderHint(QPainter.Antialiasing)
        scale, x, y = self._scale()
        p.translate(x, y)
        p.scale(scale, scale)
        return FrontPainter(p, self.font(), self._lit, self._live)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setOpacity(1 if self._there else ABSENT)
        p.drawPixmap(0, 0, self._drawing())
        if not self._live:
            return
        front = self._scaled(p)
        for part in self._front.parts:
            if part.channel and event.region().intersects(self._place(QRectF(part.at[0] - 24, part.at[1] - 16, 48, 42))):
                self._draw_meter(p, part)
                if part.channel[0] == "in" and part.channel[1] in self._preamps:
                    self._draw_preamp(front, part, *self._preamps[part.channel[1]])

    def _draw_meter(self, p: QPainter, part) -> None:
        lit, peak = lit_segments(self._shown.get(part.channel, FLOOR)), self._peaks.get(part.channel, (0, 0))[0] - 1
        for i in range(len(SEGMENTS)):
            colour = DARK if i >= lit and i != peak else RED if i >= CLIP else AMBER if i >= HOT else GREEN
            p.fillRect(QRectF(part.at[0] + 17.6, part.at[1] + 13 - 2.5 * i, 4.6, 1.8), QColor(colour))

    @staticmethod
    def _draw_preamp(front: FrontPainter, part, gain: int, phantom: bool) -> None:
        x, y = part.at[0], part.at[1] + 23.5
        front.text(QPointF(x - 2 if phantom else x, y), f"{gain} dB", 6, "right" if phantom else "center", WORDS)
        if phantom:
            front.text(QPointF(x + 2, y), "48V", 6, "left", RED, bold=True)

    def hideEvent(self, event) -> None:
        self._fall.stop()
        super().hideEvent(event)
