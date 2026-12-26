# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""How an XLR socket looks on the front of a box: outputs with pins, inputs with holes, inputs that take a jack too. Drawn around
0, 0 in a square of PLATE units; the caller has moved and scaled the painter."""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPainterPathStroker, QPen

from ..devices.front import PLATE, Part

HALF = PLATE / 2
SCREWS = ((-12.4, -12.4), (12.4, 12.4))             # two of them, across, as on every socket of this kind
RIM, METAL, DARK, GOLD = ("#5a5e68", "#1d1f24"), ("#eceef2", "#8b8f99"), ("#33363d", "#141518"), ("#f4dfa0", "#a88740")     # top, bottom


def draw_socket(p: QPainter, part: Part) -> None:
    (_round_body if part.bare else _plate)(p)
    for x, y in SCREWS:
        _screw(p, x, y)
    _disc(p, 0, 0, 13.2, _light(13.2, RIM), "#08090a", .6)
    if part.male:
        _pins(p, part.pin_up)
    else:
        (_latched if part.latch else _both)(p)


def _light(half: float, colours: tuple[str, str]) -> QLinearGradient:
    shade = QLinearGradient(0, -half, 0, half)
    shade.setColorAt(0, QColor(colours[0]))
    shade.setColorAt(1, QColor(colours[1]))
    return shade


def _disc(p: QPainter, x: float, y: float, r: float, fill, line: str | None = None, width: float = .5) -> None:
    p.setPen(QPen(QColor(line), width) if line else Qt.NoPen)
    p.setBrush(QColor(fill) if isinstance(fill, str) else fill)
    p.drawEllipse(QPointF(x, y), r, r)


def _plate(p: QPainter) -> None:
    p.setPen(QPen(QColor("#3d424e"), .7))
    p.setBrush(_light(HALF, ("#1b1d22", "#0a0b0d")))
    p.drawRoundedRect(QRectF(-HALF, -HALF, PLATE, PLATE), 4, 4)


def _round_body(p: QPainter) -> None:
    """A round housing with an ear for each screw."""
    body = QPainterPath()
    body.addEllipse(QPointF(0, 0), 14.8, 14.8)
    for x, y in SCREWS:
        ear = QPainterPath()
        ear.addEllipse(QPointF(x, y), 3.5, 3.5)
        body = body.united(ear)
    p.setPen(QPen(QColor("#454a56"), .7))
    p.setBrush(_light(HALF, ("#23262c", "#0a0b0d")))
    p.drawPath(body)


def _screw(p: QPainter, x: float, y: float) -> None:
    _disc(p, x, y, 1.9, "#9a9ea8", "#08090a", .5)
    p.setPen(QPen(QColor("#33363d"), .55))
    p.drawLine(QPointF(x - 1, y - 1), QPointF(x + 1, y + 1))
    p.drawLine(QPointF(x - 1, y + 1), QPointF(x + 1, y - 1))


def _pins(p: QPainter, up: bool) -> None:
    """An output: a deep ring with three pins, and the key."""
    _disc(p, 0, 0, 11, _light(11, ("#000000", "#1b1d22")), "#000000")
    turn = -1 if up else 1
    p.fillRect(QRectF(-1.5, -9.5 * turn - 1.3, 3, 2.6), QColor("#4a4e59"))
    for x, y in ((-4.6, -2.2 * turn), (4.6, -2.2 * turn), (0, 4.6 * turn)):
        _disc(p, x, y + .5, 1.9, "#000000")
        _disc(p, x, y, 1.7, _light(6, GOLD))


def _latched(p: QPainter) -> None:
    """An input for XLR only: three holes, and at the top the tab that lets the plug go."""
    _disc(p, 0, 0, 11, "#050506")
    _disc(p, 0, .4, 9, _light(9, ("#363a42", "#1a1c21")), "#000000")
    for x, y in ((-4.2, -1.4), (4.2, -1.4), (0, 5)):
        _disc(p, x, y, 1.75, "#000000", "#6b707c")
    tab = QPainterPath(QPointF(-4.6, -9.4))
    tab.lineTo(-6.2, -14.6)
    tab.quadTo(0, -17.6, 6.2, -14.6)
    tab.lineTo(4.6, -9.4)
    tab.quadTo(0, -10.8, -4.6, -9.4)
    p.setPen(QPen(QColor("#08090a"), .6))
    shade = QLinearGradient(0, -16.5, 0, -9.4)
    for place, colour in enumerate(METAL):
        shade.setColorAt(place, QColor(colour))
    p.setBrush(shade)
    p.drawPath(tab)


def _both(p: QPainter) -> None:
    """An input for both plugs: a raised disc whose opening for the jack runs into the three holes of the XLR."""
    _disc(p, 0, 0, 11.4, "#08090b")
    _disc(p, 0, .3, 9.6, _light(9.6, DARK), "#4a4e59", .5)
    opening = QPainterPath()
    opening.addEllipse(QPointF(0, 0), 3.5, 3.5)
    for x, y in ((-5.4, -1.6), (5.4, -1.6), (0, 5.8)):
        hole = QPainterPath()
        hole.addEllipse(QPointF(x, y), 1.6, 1.6)
        slot = QPainterPathStroker(QPen(Qt.black, 1.9))
        line = QPainterPath(QPointF(0, 0))
        line.lineTo(x, y)
        opening = opening.united(hole).united(slot.createStroke(line))
    p.setPen(QPen(QColor("#565b66"), .5))
    p.setBrush(QColor("#000000"))
    p.drawPath(opening)
