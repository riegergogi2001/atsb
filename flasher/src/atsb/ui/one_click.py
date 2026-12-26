# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
"""One click, one write: the only place that decides when a firmware chosen on the home page is written.

    idle -> checking -> writing -> ended
               |  no stagebox
               v
             armed -> checking, when exactly one stagebox appears

A click is used up when the write starts: nothing here goes back to armed after a write, and every surprise
(another stagebox, two of them, an unknown revision, a check that asks for more) ends the click without a write.
The checks and the write are those of the operation; this class adds no way around them.
"""
from __future__ import annotations

import logging
import time
from enum import Enum
from typing import NamedTuple

from PySide6.QtCore import QObject, QTimer, Signal

from ..core.errors import NOTHING_CHANGED, ManagerError
from ..core.state import NO_SERIAL
from ..operations.base import Event, Job, failure
from ..operations.choices import Choice

log = logging.getLogger(__name__)
ARMED_SECONDS = 300
ASLEEP_SECONDS = 20         # the clock is looked at every second: a longer gap means that the computer slept
CONTROLLER_UPDATE = "controller-update"      # accepted when the page said that the controller is updated too


class State(Enum):
    IDLE = "idle"
    CHECKING = "checking"
    ARMED = "armed"
    WRITING = "writing"
    ENDED = "ended"


class End(NamedTuple):
    """How a click ended. `title` and `lines` are the whole story, for the (i) and the log. `short`: the same in a few words beside
    the button."""
    status: str                     # ok, warning, blocked
    title: str
    lines: list[str]
    short: str


class OneClick(QObject):
    changed = Signal()                  # another state
    moved = Signal()                    # the same state: time left, progress
    started = Signal()                  # a write runs: nothing else may start, the window stays open
    ended = Signal()

    def __init__(self, services, worker, clock=time.time):
        """`clock` is the wall clock: a monotonic one may stand still while the computer sleeps, and an armed click must
        not survive the night."""
        super().__init__()
        self.s, self.worker, self._clock = services, worker, clock
        self.state = State.IDLE
        self.choice: Choice | None = None
        self.progress = Event("Starting")
        self.outcome = End("ok", "", [], "")
        self.can_retry = False
        self.wrote = False                  # the last click changed the stagebox, completely or not
        self._controller = False            # the write includes the controller
        self._accepted: frozenset[str] = frozenset()
        self._only: str | None = None       # the stagebox the click was meant for, if one was shown
        self._armed_at = self._looked_at = 0.0
        self._ticket: object | None = None  # of the current click: a late answer for an earlier one is ignored
        self._tick = QTimer(self, interval=1000)
        self._tick.timeout.connect(self.check_time)
        worker.event.connect(self._progress)

    @property
    def _box(self):
        """Definition of the model the click is for: its words for what comes after a write."""
        return next(d for d in self.s.registry.devices if d.id == self.choice.device)

    @property
    def box_key(self) -> str | None:
        """The stagebox of the current click, None if it was made without one and none came yet."""
        return self._only

    @property
    def writing(self) -> bool:
        return self.state is State.WRITING

    @property
    def seconds_left(self) -> int:
        return max(0, round(ARMED_SECONDS - (self._clock() - self._armed_at)))

    # -- what the user does ----------------------------------------------------------------------

    def click(self, choice: Choice, accepted: frozenset[str], shown: str | None) -> None:
        """`accepted`: the statements that were on the page. `shown`: key of the stagebox on the page, None without one."""
        if self.state not in (State.IDLE, State.ENDED):
            return
        log.info("one click: %s", choice.label)
        self.choice, self._accepted, self._only, self._armed_at = choice, accepted, shown, 0.0
        self.wrote = False
        self._check()

    def retry(self) -> None:
        """A click of its own, for the same firmware and the same stagebox."""
        if self.state is State.ENDED and self.can_retry:
            named = self._only and not self._only.startswith(NO_SERIAL)     # else it has another key when it is back
            self.click(self.choice, self._accepted, self._only if named else None)

    def withdraw_retry(self) -> None:
        """The very file of the failed click is gone or was changed: what happened stays on the page, without a retry."""
        self.can_retry = False
        self._end(*self.outcome[:2], [*self.outcome.lines, f"It cannot be written again: the file of {self.choice.label} was "
                                                           "changed or removed."], self.outcome.short)

    def leave(self) -> None:
        """Cancel, another page, or the result was read. A write in progress is never touched."""
        if self.state not in (State.WRITING, State.IDLE):
            self._ticket = None
            self._set(State.IDLE)

    def disarm(self, reason: str = "The window was not visible.") -> None:
        """End a waiting click, if there is one. Unlike `leave` it keeps a result, and says why."""
        if self.state in (State.ARMED, State.CHECKING):
            self.end_unwritten(reason)

    def report(self, choice: Choice, error: ManagerError) -> None:
        """Show a problem with a firmware that stopped something before any write."""
        self.choice, self.can_retry, self.wrote = choice, False, False
        self._end("blocked", error.title, [f"{choice.label}: {error.what}", error.next_steps],
                  f"Nothing written: {error.title}")

    # -- waiting ---------------------------------------------------------------------------------

    def check_time(self) -> None:
        if self.state is not State.ARMED:
            return self._tick.stop()
        now, before = self._clock(), self._looked_at
        self._looked_at = now
        if not 0 <= now - self._armed_at < ARMED_SECONDS:         # also a clock that was set back
            return self.end_unwritten("The wait timed out.")
        if now - before > ASLEEP_SECONDS:
            return self.end_unwritten("The computer was asleep.")
        self.moved.emit()

    def devices_seen(self, devices) -> None:
        """Result of a scan. The only way from armed to a write."""
        self.check_time()
        if self.state is not State.ARMED or not devices:
            return
        if len(devices) > 1:
            log.info("one click ended: %d stageboxes", len(devices))
            return self.leave()                     # the page asks which one, as always
        device = devices[0]
        if (self._only and device.key != self._only) or not device.definition or device.definition.id != self.choice.device:
            return self._refuse_other(device)
        self._only = device.key
        self._check()

    # -- checks and write ------------------------------------------------------------------------

    def _check(self) -> None:
        ticket = self._ticket = object()
        self._set(State.CHECKING)
        try:
            op = self.choice.operation(self.s)
        except ManagerError as e:
            return self.report(self.choice, e)
        self.worker.submit(lambda: self._prepare(op), lambda plan, error: self._checked(ticket, op, plan, error))

    def _prepare(self, op):
        """In the background. A stagebox selected earlier that is gone must not hide the one that is there."""
        if self.s.selected_key and self.s.selected_key not in {d.key for d in self.s.scan()}:
            self.s.selected_key = None
        return op.prepare()

    def _checked(self, ticket, op, plan, error) -> None:
        if ticket is not self._ticket:
            return
        error = error or plan.error
        if error and error.code == "NO_DEVICE":
            self._armed_at = self._armed_at or self._clock()
            self._looked_at = self._clock()
            self._tick.start()
            return self._set(State.ARMED)
        if error and error.code == "MULTIPLE_DEVICES":
            return self.leave()
        if error:
            return self.report(self.choice, error)
        if op.device.definition.id != self.choice.device or (self._only and op.device.key != self._only):
            return self._refuse_other(op.device)
        needed = {a.id: a.text for a in plan.acknowledgements}
        if op.updates_controller:
            needed[CONTROLLER_UPDATE] = f"Also updates the controller to {self.choice.controller}."
        if missing := needed.keys() - self._accepted:       # it became known only now: read first, then click again
            self.can_retry = False
            return self._end("warning", "Nothing was written. Review this, then click again.",
                             [f"Selected: {self.choice.label}.", *(needed[i] for i in sorted(missing))],
                             "Review, then click again: " + " ".join(needed[i] for i in sorted(missing)))
        self._only = op.device.key
        self.progress, self._controller = Event("Starting"), op.updates_controller
        self._set(State.WRITING)
        self.started.emit()
        self.worker.submit(lambda: op.run(Job(self.worker.event.emit), set(needed)), self._finished)

    def _progress(self, event: Event) -> None:
        if self.writing:
            self.progress = event
            self.moved.emit()

    def _finished(self, result, error) -> None:
        self.ended.emit()
        error = failure(result, error)
        if error is None:
            self.can_retry, self.wrote = False, True
            also = [f"The controller was updated to {self.choice.controller}."] if self._controller else []
            count = self.progress.total
            return self._end("ok", f"Done. {self.choice.label} is written.",
                             [f"{count} of {count} blocks confirmed by the stagebox.", *also, *self._box.after_write],
                             f"{self.choice.version}{f' and controller {self.choice.controller}' if self._controller else ''} written")
        self.can_retry = True
        if error.modified == NOTHING_CHANGED:
            return self._end("blocked", f"{error.title}. Nothing was written.",
                             [f"Selected: {self.choice.label}.", error.next_steps], f"Nothing written: {error.title}")
        self.wrote = True
        known = error.code != "INTERNAL"
        self._end("blocked", f"Interrupted: {self.choice.label} is incomplete" if known else
                  f"It is not known whether {self.choice.label} is complete", [" ".join(x for x in (error.what, self._box.interrupted or self._box.recovery) if x)],
                  f"Incomplete: {self.choice.version}" if known else f"Possibly incomplete: {self.choice.version}")

    def _refuse_other(self, device) -> None:
        self.can_retry = False
        self._end("blocked", "Another stagebox was detected. Nothing was written.",
                  [f"Connected: {device.name}. Click again to write {self.choice.label} to this one."
                   if device.definition and device.definition.id == self.choice.device else
                   f"Connected: {device.name}. {self.choice.label} was selected for another model."],
                  "Nothing written: another stagebox detected")

    def end_unwritten(self, reason: str, choice: Choice | None = None) -> None:
        """The click is over and nothing was written. `reason` is one sentence for the page. `choice`: what was pressed, if no
        click has begun. A write that runs is left alone, and the end of an incomplete one is never replaced by these words."""
        if self.writing:
            return
        if self.state is State.ENDED and self.wrote:
            more = f"{reason} Nothing more was written."
            return self._end(*self.outcome[:2], [*(x for x in self.outcome.lines if x != more), more], self.outcome.short)
        self.choice = choice or self.choice
        self.can_retry = self.wrote = False
        self._end("warning", f"{reason} Nothing was written.", [f"Selected: {self.choice.label}."], f"Nothing written: {reason[:1].lower()}{reason[1:].rstrip('.')}")

    def _end(self, status: str, title: str, lines: list[str], short: str) -> None:
        log.info("one click ended: %s", title)
        self.outcome = End(status, title, lines, short)
        self._ticket = None
        self._set(State.ENDED)

    def _set(self, state: State) -> None:
        self.state = state
        self.changed.emit()
