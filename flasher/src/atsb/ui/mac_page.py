# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""Page for the software that makes this Mac a part of the audio network, ATSB VSC: what it is, what is installed, one button.

The button opens its package in the Installer of macOS: this program never asks for the password of the Mac."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QTimer, Signal
from PySide6.QtWidgets import QFrame, QVBoxLayout, QWidget

from ..core.errors import ManagerError
from ..packages.manifest import version_key
from ..platform import mac_software
from . import theme
from .info_button import Info, InfoButton
from .widgets import ActionBar, Facts, Mark, button, content, label, line, page_head, page_layout, row

NAME = "ATSB VSC"
FACTS = [("Channels", "1 to 64 outputs and inputs"), ("Sample rate", "48 and 96 kHz"), ("Networks", "two at the same time, either cable may go"),
         ("Patching", "Dante Controller")]
ABOUT = ("Makes this Mac a sound card on the audio network, for any program.", "Compatible with Dante. No stagebox is changed by it.",
         "In development, not for live events.")
SOUND_STOPS = "Installing stops all sound of this Mac for a moment"
LOOK_MS = 2000                          # the Installer does not say when it is done, so the page looks while it is seen
OPENING_MS = 5000                       # the Installer needs a moment to appear: a second click would open it twice


class MacPage(QWidget):
    """What can be installed on this Mac, in the look of the firmware table."""
    closed = Signal()

    def __init__(self, resources: Path):
        super().__init__()
        self.package = mac_software.packed(resources)
        self._problem = ""
        outer = page_layout(self)
        outer.addWidget(page_head("This Mac", InfoButton(NAME, lambda: Info(NAME, lines=ABOUT))))
        body, lay = content()
        lay.setContentsMargins(theme.MARGIN, 0, theme.MARGIN, theme.S4)
        outer.addWidget(body, 1)
        table = QFrame()
        table.setObjectName("table")
        lines = QVBoxLayout(table)
        lines.setContentsMargins(1, 1, 1, 1)
        lines.setSpacing(0)
        head = QWidget()
        head.setMinimumHeight(theme.ROW)
        cells = row(label(NAME, "strong", wrap=False), label("Virtual sound card", "tertiary", wrap=False), None,
                    Mark("warning"), label("In development", "secondary", wrap=False))
        cells.setContentsMargins(13, 0, 13, 0)
        head.setLayout(cells)
        lines.addWidget(head)
        lines.addWidget(line())
        self.facts = Facts(key_width=110)
        self.facts.setContentsMargins(13, theme.S3, 13, theme.S3)
        lines.addWidget(self.facts)
        lay.addWidget(table)
        lay.addStretch(1)
        self.bar = ActionBar()
        self.install = button("Install…", self._install, role="next")
        for b in (back := button("Back", self.closed.emit), self.install):
            b.setProperty("wide", True)
        self.bar.add(back, self.install)
        outer.addWidget(self.bar)
        self._opening = QTimer(self, singleShot=True, interval=OPENING_MS)
        self._opening.timeout.connect(self.look)
        self._timer = QTimer(self, interval=LOOK_MS)
        self._timer.timeout.connect(self.look)
        self.look()

    def look(self) -> None:
        """Show what is installed now, and what the button would do."""
        installed = mac_software.plist_version(mac_software.INSTALLED)
        self.facts.set([("Installed", installed or "no"), *([("Available", self.package.version)] if self.package else []), *FACTS])
        self.install.setText(self._action(installed))
        self.install.setEnabled(bool(self.package) and not self._opening.isActive())
        if not self.package:
            self.bar.say("This build does not include the installer")
        elif self._opening.isActive():
            self.bar.say("Continue in the Installer of macOS")
        else:
            self.bar.say(self._problem or SOUND_STOPS, "danger" if self._problem else "secondary")

    def _action(self, installed: str | None) -> str:
        if not installed or not self.package:
            return "Install…"
        try:
            newer = version_key(self.package.version) > version_key(installed)
        except ValueError:                  # a version that is written in another way: it can only be replaced
            newer = False
        return "Update…" if newer else "Install again…"

    def _install(self) -> None:
        self._problem = ""
        try:
            mac_software.open_installer(self.package)
            self._opening.start()
        except (ManagerError, OSError):
            self._problem = "The installer is damaged. Download ATSB Flasher again"
        self.look()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._problem = ""
        self.look()
        self._timer.start()

    def hideEvent(self, event) -> None:
        super().hideEvent(event)
        self._timer.stop()
