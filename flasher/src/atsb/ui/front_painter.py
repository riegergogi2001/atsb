# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""How each kind of part in the drawing of a box looks (devices/front.py). The colours are those of a dark stagebox in both
appearances of the program: it is a thing, not a part of the page."""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient

from ..devices.front import PLATE, Front, Part
from . import theme
from .socket_painter import draw_socket

EDGE, FRAME = "#3e424c", "#767c8b"
CASE = {"": "#17181c", "black": "#17181c", "grey": "#3a3a3d", "blue": "#2350c4"}
PANEL = {"": ("#26282e", "#1a1b20"), "black": ("#26282e", "#1a1b20"), "grey": ("#4b4a4c", "#39383b"), "light": ("#94a3a6", "#7f8e91"), "blue": ("#255ee0", "#1b3489")}   # top, bottom
HANDLE = {"": ((0, "#6d7078"), (.35, "#f4f5f7"), (.6, "#b9bcc3"), (1, "#5b5e66")),
          "black": ((0, "#0c0d0f"), (.35, "#4a4d55"), (.6, "#2a2c31"), (1, "#08090a"))}
BUTTON = {"": "#b9c0cc", "red": "#d8404f"}
WORDS, FAINT, BRIGHT, INK, CREAM = "#d5d8df", "#aeb3c0", "#eef0f4", "#1c2022", "#f3ecbc"
GLASS = {"blue": ("#5a62f0", "#8f96ff")}                    # a lit display: its colour, its edge. Every other tone is a dark one
HOLE, ACROSS, DOWN = 2, 5.8, 5.06                          # of a grille: radius of a hole, from one to the next, from row to row
LARGER = 1.2               # a socket with a level where no meter stands beside it, as large as on the box
LAMP_ON, LAMP_OFF = "#ffae1a", "#7b8190"
PLAIN = Front(566, 246, (Part("case", (2, 4, 562, 238), round=6), Part("panel", (28, 12, 510, 222), round=2),
                         Part("handle", (14, 19, 208)), Part("handle", (552, 19, 208), align="right")))


class FrontPainter:
    """Draws in the units of the drawing: the caller has scaled `p`."""

    def __init__(self, p: QPainter, font: QFont, lit: frozenset[str], levels: bool):
        """`levels`: the number of an input makes room for the meter at the right of its socket."""
        self.p, self._font, self._lit, self._levels = p, font, lit, levels

    def draw(self, front: Front) -> None:
        for part in front.parts:
            getattr(self, f"_draw_{part.kind}")(part)

    def text(self, at: QPointF, words: str, size: float, align: str, colour: str, bold=False, turned=False) -> None:
        """`at`: the base line, at the left end, the right end or the middle of the words."""
        p, font = self.p, theme.tabular(QFont(self._font))
        font.setPixelSize(100)                  # measured large: small sizes are rounded to whole pixels
        font.setWeight(QFont.Bold if bold else QFont.Medium)
        p.save()
        p.translate(at)
        p.rotate(90 if turned else 0)
        p.scale(size / 100, size / 100)
        p.setFont(font)
        width = p.fontMetrics().horizontalAdvance(words)
        p.setPen(QColor(colour))
        p.drawText(QPointF({"left": 0, "right": -width, "center": -width / 2}[align], 0), words)
        p.restore()

    def _shape(self, fill, line: str | None = None, width: float = 1) -> None:
        self.p.setPen(QPen(QColor(line), width) if line else Qt.NoPen)
        self.p.setBrush(QColor(fill) if isinstance(fill, str) else fill or Qt.NoBrush)

    def _disc(self, x: float, y: float, r: float) -> None:
        self.p.drawEllipse(QPointF(x, y), r, r)

    def _shaded(self, y: float, half: float, top: str, bottom: str) -> QLinearGradient:
        """Light from above on something that is `half` high above and below `y`."""
        shade = QLinearGradient(0, y - half, 0, y + half)
        shade.setColorAt(0, QColor(top))
        shade.setColorAt(1, QColor(bottom))
        return shade

    def _draw_case(self, part) -> None:
        _, y, _, height = part.at
        base = QColor(CASE[part.tone])
        self._shape(self._shaded(y + height / 2, height / 2, base.lighter(135).name(), base.darker(115).name()), base.darker(150).name())
        self.p.drawRoundedRect(QRectF(*part.at), part.round, part.round)

    def _draw_panel(self, part) -> None:
        plate = QRectF(*part.at)
        shade = QLinearGradient(plate.topLeft(), plate.bottomLeft())
        for place, colour in enumerate(PANEL[part.tone]):
            shade.setColorAt(place, QColor(colour))
        self._shape(shade, EDGE)
        self.p.drawRoundedRect(plate, part.round, part.round)
        self.p.setPen(QPen(QColor(255, 255, 255, 34), .7))         # the upper edge of the metal catches the light
        self.p.drawLine(plate.topLeft() + QPointF(part.round + 1, 1), plate.topRight() + QPointF(-part.round - 1, 1))

    def _draw_rect(self, part) -> None:
        self._shape(None, CREAM if part.tone == "cream" else FRAME, .7 if part.tone == "cream" else 1)
        self.p.drawRoundedRect(QRectF(*part.at), part.round, part.round)

    def _draw_handle(self, part) -> None:
        x, y, height = part.at
        inwards = -1 if part.align == "right" else 1
        shade = QLinearGradient(x - 2.5, 0, x + 2.5, 0)             # both bars are round, with the light from the same side
        for place, colour in HANDLE[part.tone]:
            shade.setColorAt(place, QColor(colour))
        path = QPainterPath(QPointF(x + 9 * inwards, y))
        path.quadTo(x, y + 2, x, y + 14)
        path.lineTo(x, y + height - 14)
        path.quadTo(x, y + height - 2, x + 9 * inwards, y + height)
        self.p.setPen(QPen(shade, 5, Qt.SolidLine, Qt.RoundCap))
        self.p.setBrush(Qt.NoBrush)
        self.p.drawPath(path)

    def _draw_network(self, part) -> None:
        self.p.save()
        self.p.translate(*part.at)
        self.p.rotate(90 if part.turned else 0)
        x = y = 0
        self._shape(self._shaded(y, 12, "#c6c9d0", "#8a8e98"), "#565a64", .5)
        self.p.drawRoundedRect(QRectF(x - 13, y - 12, 26, 24), 1.5, 1.5)
        hole = QPainterPath(QPointF(x - 9.5, y + 8))
        for dx, dy in ((-9.5, -6), (-4.5, -6), (-4.5, -9), (4.5, -9), (4.5, -6), (9.5, -6), (9.5, 8)):
            hole.lineTo(x + dx, y + dy)
        self._shape("#0a0b0d")
        self.p.drawPath(hole)
        for i in range(8):
            self.p.fillRect(QRectF(x - 5.6 + 1.5 * i, y + 4.2, .75, 3.8), QColor("#c39a4a"))
        self.p.restore()

    def _draw_usb(self, part) -> None:
        x, y = part.at
        self._shape(self._shaded(y, 9, "#c6c9d0", "#8a8e98"), "#565a64", .5)
        self.p.drawRoundedRect(QRectF(x - 9, y - 9, 18, 18), 1.5, 1.5)
        self._shape("#0a0b0d")
        self.p.drawRoundedRect(QRectF(x - 6, y - 6, 12, 12), 2, 2)
        self._shape("#3d414b")
        self.p.drawRect(QRectF(x - 3, y - 2.5, 6, 5.5))

    def _draw_display(self, part) -> None:
        glass = QRectF(*part.at)
        self._shape(*GLASS.get(part.tone, ("#050506", "#4a4f5b")), .8)
        self.p.drawRoundedRect(glass, part.round, part.round)
        shine = QLinearGradient(glass.topLeft(), glass.bottomRight())
        for place, strength in ((0, 40), (.42, 14), (.43, 0), (1, 0)):
            shine.setColorAt(place, QColor(255, 255, 255, strength))
        self._shape(shine)
        self.p.drawRoundedRect(glass.adjusted(1, 1, -1, -1), part.round, part.round)

    def _draw_grille(self, part) -> None:
        """Rows of holes, every second one shifted by half a step. Only whole holes, so the field stays inside of its place."""
        x, y, width, height = part.at
        self._shape("#07080c")
        for row in range(int((height - 2 * HOLE) / DOWN) + 1):
            low = HOLE + row * DOWN
            cut = max(0, part.round - min(low, height - low)) * ACROSS / DOWN / 2          # the edge of a cut corner follows the holes
            at = HOLE + row % 2 * ACROSS / 2
            while at <= width - HOLE:
                if cut <= at <= width - cut:
                    self._disc(x + at, y + low, HOLE)
                at += ACROSS

    def _draw_label(self, part) -> None:
        self._shape(CREAM)
        self.p.drawRoundedRect(QRectF(*part.at), part.round, part.round)

    def _draw_hole(self, part) -> None:
        """Of a rack ear: what is behind the box shows through, so it is the darkest place."""
        x, y = part.at
        self._shape("#050506", "#5b606c", .5)
        self.p.drawRoundedRect(QRectF(x - 5.5, y - 3.6, 11, 7.2), 3.6, 3.6)

    def _draw_button(self, part) -> None:
        x, y = part.at
        colour = QColor(BUTTON[part.tone])
        self._shape("#0a0b0d")
        self.p.drawRoundedRect(QRectF(x - 5, y - 4.1, 10, 8.4), 1.6, 1.6)
        self._shape(self._shaded(y, 3.4, colour.lighter(118).name(), colour.darker(130).name()))
        self.p.drawRoundedRect(QRectF(x - 4.2, y - 3.4, 8.4, 6.8), 1.1, 1.1)

    def _draw_knob(self, part) -> None:
        """Seen from the front: its shadow, the grooves of the grip, the cap with the line."""
        x, y, r = *part.at, part.size / 2
        self._shape(QColor(0, 0, 0, 90))
        self._disc(x, y + r * .14, r * 1.06)
        self._shape(self._shaded(y, r, "#5a5e68", "#17181c"), "#08090a", .5)
        self._disc(x, y, r)
        self.p.save()
        self.p.translate(x, y)
        self.p.setPen(QPen(QColor(0, 0, 0, 130), r * .07))
        for _ in range(24):
            self.p.drawLine(QPointF(0, -r * .97), QPointF(0, -r * .8))
            self.p.rotate(15)
        self.p.restore()
        self._shape(self._shaded(y, r * .74, "#3a3d45", "#1d1f24"), "#6d717c", .4)
        self._disc(x, y, r * .74)
        self._shape(None, BRIGHT, max(.8, r * .13))
        self.p.drawLine(QPointF(x, y - r * .68), QPointF(x, y - r * .25))

    def _draw_jack(self, part) -> None:
        x, y = part.at
        self._shape(self._shaded(y, 7, "#e6e8ec", "#7f838d"), "#3d4048", .6)
        self._disc(x, y, 7)
        self._shape("#050506", "#5b5e66", .8)
        self._disc(x, y, 3.6)

    def _draw_lamp(self, part) -> None:
        on, r = part.lit in self._lit, part.size / 2
        if on:
            glow = QRadialGradient(QPointF(*part.at), r * 2.6)
            for place, strength in ((.3, 120), (1, 0)):
                colour = QColor(LAMP_ON)
                colour.setAlpha(strength)
                glow.setColorAt(place, colour)
            self._shape(glow)
            self._disc(*part.at, r * 2.6)
        self._shape(LAMP_ON if on else LAMP_OFF)
        self._disc(*part.at, r)

    def _draw_power(self, part) -> None:
        x, y = part.at
        self._shape(None, WORDS, .8)
        self.p.drawArc(QRectF(x - 2.4, y - 2.4, 4.8, 4.8), 130 * 16, 280 * 16)
        self.p.drawLine(QPointF(x, y - 3.2), QPointF(x, y - .4))

    def _draw_text(self, part) -> None:
        colour = INK if part.tone == "black" else CREAM if part.tone == "cream" else BRIGHT if part.bold else FAINT if part.size < 7 else WORDS
        self.text(QPointF(*part.at), part.text, part.size, part.align, colour, part.bold, part.turned)

    def _draw_socket(self, part) -> None:
        larger = LARGER if part.channel and not self._levels else 1
        self.p.save()
        self.p.translate(*part.at)
        self.p.scale(part.size / PLATE, part.size / PLATE)
        self.p.save()
        self.p.scale(larger, larger)
        draw_socket(self.p, part)
        self.p.restore()
        if part.male or part.latch:
            self.text(QPointF(0, -19.5 * (1.12 if larger > 1 else 1)), part.text, 6.5, "center", WORDS)
        elif self._levels:
            self.text(QPointF(-12, -18.5), part.text, 7, "center", WORDS)
        else:
            self.text(QPointF(20, -16.5), part.text, 7, "center", WORDS)
        self.p.restore()
