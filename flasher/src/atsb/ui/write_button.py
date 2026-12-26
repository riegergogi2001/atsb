# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""The button that can write a firmware, and what keeps a key from pressing it by accident."""
from __future__ import annotations

from PySide6.QtCore import QEvent, QObject, Qt, QTimer, Signal
from PySide6.QtWidgets import QAbstractButton, QPushButton

from .widgets import set_role, tip


class _ArrowGuard(QObject):
    def eventFilter(self, _, event) -> bool:
        return event.type() == QEvent.KeyPress and event.key() in (Qt.Key_Up, Qt.Key_Down, Qt.Key_Left, Qt.Key_Right)


def no_arrows(button: QAbstractButton) -> QAbstractButton:
    """Qt moves the focus from a button to its neighbour with the arrow keys: here the neighbour could be one that writes."""
    button.installEventFilter(_ArrowGuard(button))
    return button


class WriteButton(QPushButton):
    """A button whose press can write a firmware. It does what it names, and nothing else.

    Qt gives the focus to the next control when the focused one is hidden or disabled. This button therefore takes the focus
    only while its page says that nothing is moving (`reachable`), and no button of the page passes the focus on with the arrow
    keys (`no_arrows`): the Tab key of the user is left. Space presses it; Return and Enter never do."""

    fired = Signal(object)              # the target it named when it was pressed and when it was released
    dropped = Signal(object)            # pressed on one target, released on another one: nothing may happen

    def __init__(self):
        super().__init__()
        self.setAutoDefault(False)
        self.reachable(False)
        no_arrows(self)
        self.target = self._pressed_on = None
        self.pressed.connect(self._remember)
        self.clicked.connect(self._released)
        self.released.connect(self._let_go)

    def reachable(self, on: bool) -> None:
        self.setFocusPolicy(Qt.TabFocus if on else Qt.NoFocus)

    def aim(self, target, text: str, whole: str, role: str = "") -> None:
        """`target`: what the press will do. `text`: the word on it, `whole`: with the name of the firmware, on hover and for a
        screen reader. `role`: "primary" only for one that writes at once."""
        if target != self.target:
            self.target = target
            self.clearFocus()           # it now does something else than when the user went to it
        self.setText(text.replace("&", "&&"))
        self.setAccessibleName(whole)
        tip(self, whole)
        set_role(self, role)

    def keyPressEvent(self, event) -> None:
        if event.key() in (Qt.Key_Return, Qt.Key_Enter):
            return event.ignore()
        super().keyPressEvent(event)

    def _remember(self) -> None:
        self._pressed_on = self.target

    def _let_go(self) -> None:
        """Qt also ends a press when the button is switched off under the finger, and then there is no click: that is said too."""
        if not self.isEnabled():
            QTimer.singleShot(0, lambda: self.dropped.emit(self.target))

    def _released(self) -> None:
        (self.fired if self._pressed_on == self.target else self.dropped).emit(self.target)
