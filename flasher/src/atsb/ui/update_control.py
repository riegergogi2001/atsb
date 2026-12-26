# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""When updates are looked for, downloaded and added to the list: never while a write runs, waits or is checked.

The work is done on a thread of its own, which the scans do not wait for. A write that begins stops it at once, and what it would still
have said is dropped. New firmware joins the list only here, in the thread of the window and while nothing else goes on."""
from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from enum import Enum

from PySide6.QtCore import QObject, Signal

from ..core.errors import ManagerError
from ..platform import self_replace
from ..updates.fetch import Cancel
from ..updates.updater import Found, Updates

log = logging.getLogger(__name__)


class Doing(Enum):
    """What the thread is at."""
    NOTHING = "nothing"
    CHECK = "check"
    FIRMWARE = "firmware"
    PROGRAM = "program"


class UpdateControl(QObject):
    """The one place of the window that starts and stops the work of `Updates`."""
    changed = Signal()                          # something to show
    adopting = Signal()                         # firmware is about to join the list
    adopted = Signal(int)                       # how many packages did
    prepared = Signal(object)                   # self_replace.Prepared: the new program can take the place of this one
    _done = Signal(object, object, object)      # ticket, value, error
    _moved = Signal(object, object, object)     # ticket, bytes there, bytes of all: more than an int of Qt can hold

    def __init__(self, services, busy: Callable[[], bool]):
        """`busy`: a write runs, waits or is checked."""
        super().__init__()
        self.s, self._busy = services, busy
        self.u: Updates = services.updates
        self.doing, self.progress = Doing.NOTHING, (0, 0)
        self.error: ManagerError | None = None      # of the last thing the user asked for
        self.checked = False                        # an answer of the server is there
        self.found: Found = self.u.found() if self.u.enabled else Found()
        self._cancel: Cancel | None = None
        self._asked = False                         # by the user: then an error is said
        self._waiting = False                       # the quiet check has still to be made
        self._behind = False                        # what is here has still to join the list
        self._closed = False
        self._done.connect(self._finished)
        self._moved.connect(self._progress)

    # -- what the user does ------------------------------------------------------------------------

    def check_quietly(self) -> None:
        """At every start. Without an address nobody is contacted. It waits until the disclaimer was accepted: nothing happens behind that
        window."""
        if self.u.enabled:
            self._waiting = True
            self.free_again()

    def check(self) -> None:
        """Ask the server now, and say what goes wrong."""
        self._begin(Doing.CHECK, lambda cancel, notify: self.u.check(cancel))

    def download_firmware(self) -> None:
        """Every new firmware."""
        self._begin(Doing.FIRMWARE, self.u.download_firmware)

    def download_program(self) -> None:
        """The new ATSB Flasher."""
        self._begin(Doing.PROGRAM, self.u.download_program)

    @property
    def replaces_itself(self) -> bool:
        """This program can be changed where it lies. Else the user moves the downloaded file himself."""
        return self_replace.possible(self_replace.running_app())

    def install_program(self) -> None:
        """Download the new ATSB Flasher, try it, and say when it can take the place of this one."""
        version = self.found.program.version

        def work(cancel, notify):
            archive = self.u.download_program(cancel, notify)
            cancel.check()
            return self_replace.prepare(archive, version, self_replace.running_app())
        self._begin(Doing.PROGRAM, work)

    def cancel(self) -> None:
        """What is here already stays."""
        if self._cancel:
            self._stop()
            self._take_over()
            self.changed.emit()

    # -- writes come first -------------------------------------------------------------------------

    def write_first(self) -> None:
        """A write begins: whatever runs here ends now, and nothing is added."""
        if self.doing is Doing.CHECK and not self._asked:
            self._waiting = True
        if self._cancel:
            self._stop()
            self._behind = True
            self.changed.emit()

    def free_again(self) -> None:
        """Nothing is written any more: what had to wait is done."""
        if not (self._waiting or self._behind) or self._closed or self.doing is not Doing.NOTHING or self._busy():
            return
        if self._behind:
            self._take_over()
            self.changed.emit()
        if self._waiting and self.s.terms_accepted:
            self._waiting = False
            self._begin(Doing.CHECK, lambda cancel, notify: self.u.check(cancel), asked=False)

    def close(self) -> None:
        """Returns at once, also if the network does not answer."""
        self._closed = True
        self._stop()

    # -- work --------------------------------------------------------------------------------------

    def _begin(self, doing: Doing, work, asked=True) -> None:
        if self.doing is not Doing.NOTHING or self._closed or not self.u.enabled:
            return
        if self._busy():
            self._waiting = self._waiting or not asked
            self.error = ManagerError("OPERATION_IN_PROGRESS") if asked else self.error
            return self.changed.emit()
        cancel = self._cancel = Cancel()
        self.doing, self.progress, self._asked = doing, (0, 0), asked
        self.error = None if asked else self.error

        def run() -> None:                      # in the thread
            value = error = None
            try:
                value = work(cancel, lambda done, total: self._send(self._moved, cancel, done, total))
            except ManagerError as e:
                error = e
            except Exception as e:              # noqa: BLE001 - reported, never swallowed
                log.exception("update failed")
                error = ManagerError("INTERNAL", repr(e))
            self._send(self._done, cancel, value, error)
        threading.Thread(target=run, name="updates", daemon=True).start()
        self.changed.emit()

    def _send(self, signal, *values) -> None:
        try:
            if not self._closed:
                signal.emit(*values)
        except RuntimeError:                    # the window went in this very moment
            pass

    def _stop(self) -> None:
        if self._cancel:
            self._cancel.now()
        self._cancel, self.doing, self.progress = None, Doing.NOTHING, (0, 0)

    def _progress(self, ticket, done: int, total: int) -> None:
        if ticket is self._cancel and (done, total) != self.progress:
            self.progress = done, total
            self.changed.emit()

    def _finished(self, ticket, value, error) -> None:
        if ticket is not self._cancel:
            return                              # stopped meanwhile
        was, self.doing, self._cancel = self.doing, Doing.NOTHING, None
        if error:
            log.info("updates: %s", error)
        self.error = error if self._asked else None
        self.checked = self.checked or was is Doing.CHECK and not error
        self._take_over()
        self.changed.emit()
        if isinstance(value, self_replace.Prepared):
            self.prepared.emit(value)

    def _take_over(self) -> None:
        """Let what was downloaded join the list, and see what is left."""
        self._behind = self._busy()
        if self._behind:
            return
        if self.u.ready():
            self.adopting.emit()
            self.adopted.emit(len(self.u.adopt()))
        self.found = self.u.found()
