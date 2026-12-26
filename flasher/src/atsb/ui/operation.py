# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""Page for one firmware that is not proven: what the write asks for is written out above the button, and the press on it confirms all of
it. The button works a moment after the words are there. Then the progress and the result, in the same place. It looks like the first page: the front, a frame with lines, one bar."""
from __future__ import annotations

import logging

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QPushButton, QVBoxLayout, QWidget

from ..core.errors import ManagerError
from ..operations.base import Job, Outcome, failure
from ..operations.choices import Choice
from ..operations.firmware import UNPROVEN
from . import theme
from .front_view import FrontView
from .info_button import Info, InfoButton
from .widgets import ElidedLabel, FitArea, Mark, clear, label, line, page_layout
from .write_bar import Line, WriteBar
from .write_button import no_arrows
from .write_lines import UNPLUG, UPDATES_CONTROLLER, numbered

log = logging.getLogger(__name__)
WAITING = {"NO_DEVICE", "MULTIPLE_DEVICES"}     # solved by the user outside the program
TITLE = "Not proven on this stagebox"
READ_MS = 1000              # the button stands where “Check …” was: the second click of a double click must not write


class OperationPage(QWidget):
    finished = Signal()
    written = Signal(object, object)        # Choice, ManagerError or None: a write is over, or was refused at its start
    asked = Signal(object)                  # Choice: a write starts

    def __init__(self, services, worker):
        super().__init__()
        self.s, self.worker = services, worker
        self.op = self.result = None
        self.choice: Choice | None = None
        self.acks: set[str] = set()             # the statements on the page, all confirmed by the press on the button
        self.running, self._reviewing = False, False
        self._about = Info()
        outer = page_layout(self)
        head = QHBoxLayout()
        head.setContentsMargins(theme.MARGIN, 0, theme.MARGIN, 0)
        head.setSpacing(10)
        self.title, self.name = label(TITLE, "title", wrap=False), ElidedLabel("secondary", Qt.ElideMiddle)
        self.info = InfoButton("the firmware and its checks", lambda: self._about)
        self.name.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        for part, stretch in ((Mark("warning", 16), 0), (self.title, 0), (self.info, 0), (self.name, 1)):
            head.addWidget(part, stretch)
        top = QWidget()
        top.setLayout(head)
        top.setFixedHeight(theme.HEADER)
        outer.addWidget(top)
        self.front = FrontView()
        held = QVBoxLayout()
        held.setContentsMargins(theme.MARGIN, 0, theme.MARGIN, theme.S4 + 2)
        held.addWidget(self.front)
        outer.addLayout(held, 1)
        self.frame = QFrame()
        self.frame.setObjectName("table")
        self.lines = QVBoxLayout(self.frame)
        self.lines.setContentsMargins(1, 1, 1, 1)
        self.lines.setSpacing(0)
        inner = QWidget()
        lay = QVBoxLayout(inner)
        lay.setContentsMargins(theme.MARGIN, 0, theme.MARGIN, theme.S3)
        lay.addWidget(self.frame)
        self.area = FitArea(inner)
        outer.addWidget(self.area)
        self.bar = WriteBar()
        outer.addWidget(self.bar)
        self.back, self.go = self.bar.quiet, self.bar.write
        self.back.clicked.connect(lambda: self.leave())
        self.go.fired.connect(lambda _: self.run())
        worker.event.connect(self._progress)
        self._poll = QTimer(self, interval=2500)
        self._poll.timeout.connect(self._recheck)

    @property
    def busy(self) -> bool:
        """A firmware is being checked or written here."""
        return self.running or self._reviewing

    @property
    def _box(self):
        """Definition of the model that the firmware is for."""
        return next(d for d in self.s.registry.devices if d.id == self.choice.device)

    # -- check and confirm -----------------------------------------------------------------------

    def open(self, choice: Choice) -> None:
        self.choice, self.result = choice, None
        self.name.set(f"{choice.label}{' (local)' if choice.local else ''}")
        self.front.show_box(self.s.registry.fronts.get(choice.device), self._box.marketing_name)
        self.go.aim(choice, f"Write {choice.version}", f"Write {choice.label}", "primary")
        self.area.hide()
        self.check()

    def check(self) -> None:
        self._reviewing = True
        self.go.reachable(False)
        self.go.setEnabled(False)
        self.bar.show_progress(0, 0, on=False)
        self.bar.show_buttons(True, "Back")
        self.op = op = self.choice.operation(self.s)
        self.worker.submit(op.prepare, lambda plan, error: self._show_plan(op, plan, error))

    def _recheck(self) -> None:
        if self.isVisible() and self._reviewing and self.worker.idle:
            self.check()

    def _show_plan(self, op, plan, error) -> None:
        if op is not self.op or not self.isVisible():
            return
        error, self.acks = error or plan.error, {a.id for a in plan.acknowledgements}
        clear(self.lines)
        self.setFocus()                            # not on a button by itself, least of all on the one that writes
        waiting = error is not None and error.code in WAITING
        self._poll.start() if waiting else self._poll.stop()
        if error:
            self.area.hide()
            return self._show_problem(error)
        # Passed checks stay in the log.
        self._about = Info(plan.title, tuple((k, v) for k, v in plan.summary if "\n" not in v and len(v) < 60),
                           tuple(dict.fromkeys((*self.choice.limits, *(c.detail for c in plan.checks if c.status == "warning")))))
        self.front.show_box(self.s.registry.fronts.get(self.choice.device), self._box.marketing_name, frozenset(("power",)))
        for i, a in enumerate(plan.acknowledgements):
            self._add_line(self._statement(a.text, "warning" if a.id == UNPROVEN else ""), first=not i)
        if op.updates_controller:
            self._add_line(self._statement(f"{UPDATES_CONTROLLER} to {self.choice.controller}", "warning"), first=False)
        self.area.show()
        self.bar.show_line(Line(UNPLUG, Info(), self.choice.fault, "warning" if self.choice.fault else ""))
        QTimer.singleShot(READ_MS, lambda: self._enable(op))

    def _enable(self, op) -> None:
        """The words of `op` have been there long enough, if they still are."""
        if op is self.op and self._reviewing and self.isVisible():
            self.go.reachable(True)
            self.go.setEnabled(True)

    @staticmethod
    def _statement(text: str, mark: str) -> QWidget:
        w = QWidget()
        lay = QHBoxLayout(w)
        lay.setSpacing(theme.S3)
        lay.addWidget(Mark(mark), 0, Qt.AlignVCenter)
        lay.addWidget(label(text, "strong" if mark else ""), 1)
        return w

    def _add_line(self, w: QWidget, first: bool) -> None:
        if not first:
            self.lines.addWidget(line())
        w.setMinimumHeight(theme.ROW)
        w.layout().setContentsMargins(13, 7, 13, 7)
        self.lines.addWidget(w)

    def _show_problem(self, e: ManagerError) -> None:
        steps = numbered(self._box.update_mode) if e.code == "NO_DEVICE" else ()
        self.bar.show_line(Line("" if e.code != "NO_DEVICE" else self._box.connect_line, Info(e.title, lines=(e.what, *(steps or (e.next_steps,)))),
                                e.title, "warning" if e.code in WAITING else "blocked"))

    # -- run -------------------------------------------------------------------------------------

    def run(self) -> None:
        self._poll.stop()
        self.running, self._reviewing = True, False
        self.area.setEnabled(False)
        self.show_running()
        self.asked.emit(self.choice)
        self.window().operation_started()
        op, acks = self.op, self.acks
        self.worker.submit(lambda: op.run(Job(self.worker.event.emit), acks), self._finish)

    def show_running(self, done: int = 0, total: int = 0) -> None:
        self.bar.show_buttons(False)
        self.bar.show_progress(done, total)
        self.bar.show_line(Line("Do not switch off", Info(self.choice.label, (("Block", f"{done} of {total}"),) if total else (),
                                                          ("Keep power and USB connected until writing has finished.",))))

    def _progress(self, e) -> None:
        if self.running:
            self.show_running(e.done, e.total)

    # -- result ----------------------------------------------------------------------------------

    def _finish(self, result, error) -> None:
        self.running = False
        self.window().operation_ended()
        self.result, error = result, failure(result, error)
        self.written.emit(self.choice, error)
        self.bar.show_progress(0, 0, on=False)
        self.area.setEnabled(True)
        clear(self.lines)
        self.acks = set()
        if error:
            return self._show_failure(error)
        self.bar.show_buttons(False, "Done")
        also = f" and controller {self.choice.controller}" if self.op.updates_controller else ""
        self.bar.show_line(Line(self._box.done_line or self._box.after_write[0], Info(result.headline, lines=(
            *(c.detail for c in result.components), *result.next_steps)), f"{self.choice.version}{also} written", "ok"))
        self._ask_for_the_start()

    def _show_failure(self, error: ManagerError) -> None:
        self.area.hide()
        steps = self.result.next_steps if self.result else [error.next_steps]
        untouched = error.modified == ManagerError("NO_DEVICE").modified
        short = f"Nothing written: {error.title}" if untouched else f"Incomplete: {self.choice.version}"
        self.bar.show_buttons(False, "Back")
        self.bar.show_line(Line("" if untouched else "Check again, then write it again", Info(error.title, lines=(
            f"{error.what} {error.modified}", *steps)), short, "blocked"))
        self._show_again()

    def _show_again(self) -> None:
        """Back to the checks and their statements before another write."""
        again = no_arrows(QPushButton("Check again"))
        again.setAutoDefault(False)
        again.clicked.connect(lambda: self.check())
        self._add_answers("The write did not finish." if not self.result or self.result.outcome is Outcome.FAILED else "Stopped.", again)

    def _ask_for_the_start(self) -> None:
        """Only the user can see the stagebox start: the answer is recorded, and none is needed."""
        if not self.result.device_key:
            return self.area.hide()
        buttons = []
        for words, ok in (("Yes", True), ("No", False)):
            b = no_arrows(QPushButton(words))
            b.setAutoDefault(False)
            b.clicked.connect(lambda _=False, ok=ok: self._startup(ok))
            buttons.append(b)
        self._add_answers("Does the stagebox start normally?", *buttons)

    def _add_answers(self, question: str, *buttons: QPushButton) -> None:
        clear(self.lines)
        w = QWidget()
        lay = QHBoxLayout(w)
        lay.setSpacing(theme.S2)
        lay.addWidget(label(question), 1)
        for b in buttons:
            lay.addWidget(b)
        self._add_line(w, first=True)
        self.area.show()

    def _startup(self, ok: bool) -> None:
        self.s.state.set_device(self.result.device_key, status="confirmed" if ok else "startup_failed")
        log.info("start-up reported by the user: %s", "normal" if ok else "failed")
        self.setFocus()
        if ok:
            return self._add_answers("Recorded: the stagebox starts normally.")
        self._add_answers("Recorded: the stagebox does not start.")
        self.bar.show_line(Line("Write it again, or restore the original", Info("The stagebox does not start", lines=(
            self._box.recovery, *numbered(self._box.update_mode), "If it still does not start, restore the original firmware.")),
            "It does not start", "blocked"))

    def leave(self) -> None:
        if self.running:
            return
        self._poll.stop()
        self.op, self._reviewing = None, False
        clear(self.lines)
        self.acks = set()
        self.finished.emit()
