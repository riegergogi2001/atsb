# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""Short movements that show where something went. None where the system asks for less movement."""
from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QEasingCurve, Qt, QVariantAnimation
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QWidget

SHORT_MS = 150
enabled = True                      # the tests switch it off: they look at the end of a movement


def _wanted() -> bool:
    style = QGuiApplication.styleHints()        # held: without it Python lets the next object go too early
    return style.accessibility().motionPreference() != Qt.MotionPreference.ReducedMotion


class Slide:
    """A number of a widget that glides to a new value. `moved` draws it. Another target on the way starts from where it is."""

    def __init__(self, owner: QWidget, moved: Callable[[float], None], ms: int = SHORT_MS):
        self._owner, self._moved, self.value = owner, moved, 0.0
        self._run = QVariantAnimation(owner, duration=ms, easingCurve=QEasingCurve.OutCubic)
        self._run.valueChanged.connect(self._step)

    def _step(self, value: float) -> None:
        self.value = value
        self._moved(value)

    def to(self, value: float) -> None:
        """Glide there, or be there at once if nobody could see or wants to see it move."""
        self._run.stop()
        if not enabled or not self._owner.isVisible() or not _wanted():
            return self._step(value)
        self._run.setStartValue(float(self.value))
        self._run.setEndValue(float(value))
        self._run.start()
