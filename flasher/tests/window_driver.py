"""Drives the real window without a screen, for the tests of the pages. Offers the fixture `open_window`.

ATSB_SHOTS=folder saves a picture of each state for visual review."""
import os
import sys
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")
from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
from PySide6.QtGui import QFont  # noqa: E402
from PySide6.QtWidgets import QDialog, QLabel, QPushButton  # noqa: E402

from atsb.operations.firmware import DOWNGRADE  # noqa: E402
from atsb.ui import motion, operation  # noqa: E402
from atsb.ui.firmware_panel import ACCEPTED  # noqa: E402
from atsb.ui.info_button import InfoButton  # noqa: E402
from atsb.ui.main import MainWindow, create_app  # noqa: E402
from atsb.ui.menu_button import MenuButton  # noqa: E402
from atsb.ui.widgets import ElidedLabel  # noqa: E402

SHOTS = os.environ.get("ATSB_SHOTS")
operation.READ_MS = 50              # test_interface.py has one with the real time
motion.enabled = False              # what counts is the end of a movement; test_motion.py looks at the way


class Driver:
    def __init__(self, window, usb):
        self.w, self.op, self.usb = window, window.operation, usb

    def wait(self, until=lambda: False, ms=8000):
        loop, t = QEventLoop(), QTimer()
        left = [ms]

        def tick():
            left[0] -= 10
            if until() or left[0] <= 0:
                loop.quit()
        t.timeout.connect(tick)
        t.start(10)
        loop.exec()
        t.stop()
        return until()

    def idle(self):
        assert self.wait(lambda: self.w.worker.idle)
        self.wait(ms=40)                   # let Qt show the new widgets

    def shot(self, name):
        self.wait(ms=60)
        if SHOTS:
            Path(SHOTS).mkdir(exist_ok=True, parents=True)
            self.w.grab().save(f"{SHOTS}/{name}.png")

    @property
    def bar(self):
        """The line and the button below the firmwares."""
        return self.w.home.choices.bar

    def text(self):
        """Every visible word of the page, also what a narrow column shortens. The words of the button that writes are the last
        line."""
        words = [b.text() for b in self.w.pages.findChildren(MenuButton) if b.isVisible()]
        return "\n".join([*self._words(self.w.pages), *words, *([self.bar.write.accessibleName()] if self.bar.write.isVisible() else [])])

    def seen(self):
        """The words at the bottom exactly as they can be read: shortened where they do not fit. For everything that keeps people and
        gear safe, which must never be only behind an (i) or cut off."""
        bar = self.op.bar if self.op.isVisible() else self.bar
        return "  ".join(x.text() for x in (bar.head, bar.words) if x.isVisible())

    def behind(self):
        """What every visible (i) of the page says when it is opened."""
        return "\n".join(b._info().text() for b in self.w.pages.findChildren(InfoButton) if b.isVisible())

    def said(self):
        return f"{self.text()}\n{self.behind()}"

    @staticmethod
    def _words(root):
        return [x.accessibleName() if isinstance(x, ElidedLabel) else x.text() for x in root.findChildren(QLabel) if x.isVisible()]

    def box_name(self):
        """Maker and model of the stagebox on the page."""
        return self.w.home.header.box.text()

    def entries(self):
        """The menu at the top: {name and small words: entry}."""
        return {f"{e.name} {e.more}".strip(): e for e in self.w.home.header.heading.entries if e.choose}

    def pick_box(self, name):
        e = next(e for words, e in self.entries().items() if name in words)
        assert e.enabled, name
        e.choose()
        self.idle()

    def message(self):
        """What was said last on the page: the journal."""
        return "\n".join(self.w.journal.lines[-3:])

    # -- the firmwares: a row is chosen, then the one button does what it names -------------------

    def rows(self):
        return {r.choice.name: r for r in self.w.home.choices.rows if r.isVisible()}

    def button_for(self, name):
        """Choose a firmware as the mouse does, and return the button with its new name."""
        self.rows()[name].pressed.emit()
        b = self.bar.write
        assert name in b.accessibleName() or not b.isVisible(), (name, b.accessibleName())
        return b

    def can(self, name):
        b = self.button_for(name)
        return b.isVisible() and b.isEnabled()

    def _press(self, name, first, last=""):
        b = self.button_for(name)
        assert b.accessibleName().startswith(f"{first} {name}") and b.accessibleName().endswith(last), b.accessibleName()
        assert b.isVisible() and b.isEnabled(), name
        b.click()
        self.idle()

    def write(self, name):
        self._press(name, "Write")

    def check(self, name):
        self._press(name, "Check", "…")

    def choose_file(self, name):
        self._press(name, "Select file for", "…")

    def again_offered(self):
        b = self.bar.write
        return b.isVisible() and b.accessibleName().endswith(" again")

    def again(self):
        assert self.again_offered()
        self.bar.write.click()
        self.idle()

    def start(self):
        """The button of the checks page."""
        assert self.op.go.isVisible() and self.op.go.isEnabled() and self.op.go.accessibleName() == f"Write {self.op.choice.label}"
        self.op.go.click()
        self.idle()

    def arm(self, name):
        """A click that waits for the box, as after a box that went between the last scan and the press."""
        panel = self.w.home.choices
        self.button_for(name)
        choice = self.rows()[name].choice
        picked = {DOWNGRADE} if panel._picked.get(name) == choice.version or choice.is_older(panel.record) else set()
        self.w.one_click.click(choice, ACCEPTED | picked, None)
        self.idle()

    def click(self, name):
        b = next(b for b in self.w.findChildren(QPushButton) if b.isVisible() and name in (b.text(), b.accessibleName()))
        assert b.isEnabled(), name
        b.click()
        self.idle()

    def connect(self, *units):
        """What a periodic scan finds: no button is needed."""
        self.usb.devices[:] = units
        self.w._poll()
        self.idle()

    def read_all(self):
        """The time that the page gives for its statements goes by."""
        self.wait(self.op.go.isEnabled, ms=2000)


@pytest.fixture
def open_window(monkeypatch, usb):
    """Opens the window on given services, without its timer: the tests decide when a scan happens."""
    app = create_app()
    if sys.platform == "darwin":
        font = QFont("Helvetica Neue")
        font.setPixelSize(13)                     # same size as the application, fixed family for stable pictures
        app.setFont(font)
    errors, windows = [], []
    monkeypatch.setattr(sys, "excepthook", lambda k, v, t: errors.append(v))

    def make(services):
        log = services.paths.logs / "x.log"
        log.write_text("SIMULATED session\n")
        w = MainWindow(services, log, poll=False)
        windows.append(w)
        w.show()
        d = Driver(w, usb)
        d.idle()
        return d
    yield make
    for w in windows:
        w.operation.running = False
        for dialog in w.findChildren(QDialog):      # an open one would refuse a dropped file in the next test
            dialog.close()
        w.close()
    assert not errors
