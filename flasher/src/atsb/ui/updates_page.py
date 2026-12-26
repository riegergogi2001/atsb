# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""Page with the new versions: of ATSB Flasher, and of the firmwares. It downloads, and nothing here writes to a stagebox.

Only drawing: update_control.py says what goes on, and does it."""
from __future__ import annotations

import sys

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QVBoxLayout, QWidget

from .. import APP_NAME, __version__
from ..packages.levels import PROVEN, SHORT, SIMULATED
from ..platform import system
from ..updates.updater import Found
from . import theme
from .info_button import Info, InfoButton
from .update_control import Doing, UpdateControl
from .widgets import ActionBar, ElidedLabel, Mark, breakable, button, clear, label, line, page_head, page_layout, scroll

ABOUT = ("The update list and every file are checked against the signature of ATSB before they are used.",
         "New firmware is added to the version list. Nothing is written to a stagebox.",
         "The new program is tried on this computer first. If it does not work, this one stays.")
SHOW = "Show in Explorer" if sys.platform == "win32" else "Show in Finder"
INSTALL = "Update and restart"
SIZE, LEVEL = 70, 110               # widths of these columns


def megabytes(size: int) -> str:
    """A size in words."""
    return f"{size / 1e6:.1f} MB" if size < 1e8 else f"{size / 1e6:.0f} MB"


class UpdatesPage(QWidget):
    """The list of what is new, and the download with its progress."""
    closed = Signal()

    def __init__(self, services, control: UpdateControl):
        super().__init__()
        self.s, self.c = services, control
        self._shown: object = None          # what the lists were made of
        self._added = 0
        outer = page_layout(self)
        outer.addWidget(page_head("Updates", InfoButton("updates", lambda: Info(lines=ABOUT))))
        area, inner = scroll(spacing=0)
        outer.addWidget(area, 1)
        body = QWidget()
        self._lay = QVBoxLayout(body)
        self._lay.setContentsMargins(theme.MARGIN, 0, theme.MARGIN, theme.S4)
        self._lay.setSpacing(theme.S2)
        inner.addWidget(body)
        inner.addStretch(1)
        self.title, self.text = label("", "strong"), label("", "secondary", selectable=True)
        self._message = QWidget()
        lay = QVBoxLayout(self._message)
        lay.setContentsMargins(0, 0, 0, theme.S2)
        lay.setSpacing(theme.S1)
        lay.addWidget(self.title)
        lay.addWidget(self.text)
        self._lay.addWidget(self._message)
        self._lists = QVBoxLayout()
        self._lists.setSpacing(theme.S2)
        self._lay.addLayout(self._lists)
        self.program_button = None
        self.bar = ActionBar()
        self.main = button("", self._main, "next")
        for b in (back := button("Back", self.closed.emit), self.main):
            b.setProperty("wide", True)
        self.bar.add(back, self.main)
        outer.addWidget(self.bar)
        control.changed.connect(self._show)
        control.adopted.connect(self._count)
        self._show()

    def open(self) -> None:
        """The page is about to be shown: what an earlier visit added is no news."""
        self._added = 0
        self._show()

    def _count(self, new: int) -> None:
        self._added += new

    # -- state -------------------------------------------------------------------------------------

    def _main(self) -> None:
        if self.c.doing is not Doing.NOTHING:
            self.c.cancel()
        elif self.c.found.firmware:
            self.c.download_firmware()
        else:
            self.c.check()

    def _show(self) -> None:
        c, found = self.c, self.c.found
        doing = c.doing is not Doing.NOTHING
        self._show_lists(found)
        title, text = self._words(found)
        self.title.setText(title)
        self.text.setText(breakable(text))
        self.text.setVisible(bool(text))
        self._message.setVisible(bool(title))
        done, total = c.progress
        self.bar.progress.setVisible(doing)
        self.bar.progress.setRange(0, 1000 if total else 0)         # in thousandths: bytes can be more than Qt counts
        self.bar.progress.setValue(1000 * done // total if total else 0)
        self.bar.say(self._status(found, done, total))
        self.main.setText("Cancel" if doing else "Download firmware" if found.firmware else "Check again")
        self.main.setProperty("role", "next" if found.firmware and not doing else "")
        self.main.style().polish(self.main)
        if self.program_button:
            self.program_button.setEnabled(not doing)

    def _words(self, found: Found) -> tuple[str, str]:
        """What stands above the lists: an error, or that there is nothing."""
        if self.c.doing is not Doing.NOTHING:
            return ("", "") if found else ("Checking for updates…", "")
        if self.c.error and self.c.error.code != "CANCELLED":
            return self.c.error.title, f"{self.c.error.what} {self.c.error.next_steps}"
        if self.c.u.required:
            how = "One click downloads the new one and starts it." if self.c.replaces_itself else \
                "Download the new one, close this program, then open the downloaded file."
            return "Update ATSB Flasher first", f"This version no longer writes ATSB firmware. {how} The original firmware can still be written."
        if found:
            return "", ""
        return ("No updates available", f"{APP_NAME} {__version__} and all firmware versions are current.") if self.c.checked else \
            ("Not checked yet", "")

    def _status(self, found: Found, done: int, total: int) -> str:
        if self.c.doing is Doing.CHECK:
            return "Checking for updates…"
        if self.c.doing is Doing.PROGRAM and total and done == total:
            return "Trying the new version…" if self.c.replaces_itself else ""
        if self.c.doing is not Doing.NOTHING:
            return f"{megabytes(done)} of {megabytes(total)}" if total else "Connecting…"
        if self._added:
            return f"{self._added} firmware version{'s' if self._added > 1 else ''} added to the version list."
        return f"{len(found.firmware)} firmware version{'s' if len(found.firmware) > 1 else ''}, {megabytes(found.size)}" if found.firmware else ""

    # -- lists -------------------------------------------------------------------------------------

    def _show_lists(self, found: Found) -> None:
        """Made anew only when they change: progress comes through here many times."""
        have = bool(found.program_file) and self.c.doing is Doing.NOTHING and self.c.u.have_program(found.program_file)
        by_hand = have and (not self.c.replaces_itself or bool(self.c.error) and self.c.error.code == "UPDATE_NOT_INSTALLED")
        now = (found, have if self.c.doing is Doing.NOTHING else self._shown and self._shown[1], by_hand)
        if now == self._shown:
            return
        self._shown = now
        clear(self._lists)
        self.program_button = None
        if found.program:
            self._heading("Program")
            self._table([self._program(found, bool(now[1]), by_hand)])
        if found.firmware or found.later:
            self._heading("Firmware")
            self._table([self._firmware(p) for p in (*found.firmware, *found.later)])

    def _heading(self, text: str) -> None:
        w = label(text, "small", wrap=False)
        w.setContentsMargins(0, theme.S1, 0, 0)
        self._lists.addWidget(w)

    def _table(self, rows: list[QWidget]) -> None:
        frame = QFrame()
        frame.setObjectName("table")
        lay = QVBoxLayout(frame)
        lay.setContentsMargins(1, 1, 1, 1)
        lay.setSpacing(0)
        for i, w in enumerate(rows):
            if i:
                lay.addWidget(line())
            lay.addWidget(w)
        self._lists.addWidget(frame)

    @staticmethod
    def _row(name: str, more: str, info: InfoButton, *right: QWidget) -> QWidget:
        w = QWidget()
        w.setMinimumHeight(theme.ROW)
        lay = QHBoxLayout(w)
        lay.setContentsMargins(theme.S3 + 2, 0, 10, 0)
        lay.setSpacing(theme.S2)
        first, second = ElidedLabel("name").fit(), ElidedLabel("tertiary")
        first.set(name)
        second.set(more)
        lay.addWidget(first)
        lay.addWidget(second, 1)
        for x in right:
            lay.addWidget(x)
        lay.addWidget(info)
        return w

    @staticmethod
    def _size(size: int) -> QWidget:
        w = label(megabytes(size), "secondary", wrap=False)
        w.setFixedWidth(SIZE)
        w.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        return w

    def _program(self, found: Found, have: bool, by_hand: bool) -> QWidget:
        """`by_hand`: it is here, and the user has to put it in its place."""
        p, file = found.program, found.program_file
        name = f"{APP_NAME} {p.version}"
        info = InfoButton(name, lambda: Info(name, (("Installed", __version__),), p.notes or ("No notes for this version.",)))
        if not file:
            return self._row(name, "Not available for this computer", info)
        show = lambda: system.reveal(self.c.u.program_path(file))         # noqa: E731 - one of two actions of one button
        words, act = (SHOW, show) if by_hand else (INSTALL, self.c.install_program) if self.c.replaces_itself else ("Download", self.c.download_program)
        self.program_button = b = button(words, act, "small")
        b.setAccessibleName(f"{words}: {name}")
        return self._row(name, "Downloaded" if have else f"Installed: {__version__}", info, b, self._size(file.size))

    def _firmware(self, p) -> QWidget:
        """`p` is listed with the level that its manifest claims: what counts is decided for the connected box."""
        box = next(d for d in self.s.registry.devices if d.id == p.device)
        name = f"{p.data.get('short') or p.name} {p.version}"
        facts = (("Revision", ", ".join(p.revisions)), *p.data.get("facts", {}).items())
        info = InfoButton(f"{p.name} {p.version}", lambda: Info(f"{p.name} {p.version}", facts, tuple(p.limitations[:3])))
        newer = p in self.c.found.later
        level = QWidget()
        lay = QHBoxLayout(level)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        claimed = p.data.get("level", SIMULATED)
        if not newer:
            level.setFixedWidth(LEVEL)
            lay.addWidget(Mark("ok" if claimed == PROVEN else "warning"))
        lay.addWidget(label(f"Requires {APP_NAME} {p.minimum_manager_version}" if newer else SHORT[claimed], "secondary", wrap=False))
        lay.addStretch(1)
        return self._row(name, box.marketing_name, info, level, self._size(p.size))
