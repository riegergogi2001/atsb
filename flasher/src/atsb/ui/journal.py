# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""What happened in this session, in plain lines: boxes that came and went, what was asked, how far a write came and how it ended.

Every line also goes into the log file. Only changes are lines: a scan that finds the same writes nothing."""
from __future__ import annotations

import logging
from datetime import datetime

from PySide6.QtCore import QObject, Signal

from .. import APP_NAME, __version__
from ..core.errors import NOTHING_CHANGED, ManagerError
from .one_click import OneClick, State

log = logging.getLogger(__name__)
KEEP = 500
PARTS = 4                   # of a write: a line at the first block, then at every quarter


class Journal(QObject):
    added = Signal(str)

    def __init__(self, services, worker, one_click: OneClick):
        super().__init__()
        self.lines: list[str] = []
        self._click, self._state = one_click, State.IDLE
        self._boxes: dict[str, str] | None = None
        self._said = -1                     # quarter of the write that has its line
        files = sum(p.file.is_file() for p in services.registry.firmware) + len(services.registry.local_firmware()[0])
        self.say(f"{APP_NAME} {__version__} started")
        self.say(f"stageboxes known: {len(services.registry.devices)}, firmware files available: {files}")
        one_click.changed.connect(self._click_changed)
        worker.event.connect(self._progress)

    def write_ended(self, choice, error: ManagerError | None) -> None:
        """With the sum of the file: two builds can have the same version. `error`: why it is incomplete, None if it is."""
        file = f", SHA-256 {choice.short_hash}…" if choice.short_hash else ""
        self.say(f"done: {choice.label} was written{file}" if error is None else
                 f"{'not written' if error.modified == NOTHING_CHANGED else 'incomplete'}: {choice.label}{file}")

    def say(self, text: str) -> None:
        first, second = text[:1], text[1:2]
        start = first.lower() if second.islower() else first            # one style; “USB” and “ATSB” stay as they are
        text = start + text[1:]
        log.info(text)
        text = f"{datetime.now():%H:%M:%S}  {text}"
        self.lines = [*self.lines, text][-KEEP:]
        self.added.emit(text)

    def boxes_seen(self, devices) -> None:
        """Result of a scan; None if it failed."""
        if devices is None:
            return
        now = {d.key: d.name + (f", {d.revision.name.partition(' (')[0]}" if d.revision else "")
               + (f", controller {d.controller_version}" if d.controller_version else "") for d in devices}
        before, self._boxes = self._boxes, now
        if before is None and not now:
            return self.say("USB: no stagebox in update mode")
        for key in now.keys() - (before or {}).keys():
            self.say(f"USB: {now[key]} connected")
        for key in (before or {}).keys() - now.keys():
            self.say(f"USB: {before[key]} disconnected")

    def _click_changed(self) -> None:
        click, before = self._click, self._state
        if click.state is before:
            return
        self._state = click.state
        if click.state is State.CHECKING and before is not State.ARMED:
            self.say(f"write requested: {click.choice.label}")
        elif click.state is State.ARMED and before is not State.ARMED:
            self.say("waiting for the stagebox in update mode, 5 minutes at most")
        elif click.state is State.ENDED and click.outcome[0] == "ok":
            self.write_ended(click.choice, None)
        elif click.state is State.ENDED:
            self.say(click.outcome[1])
        elif click.state is State.IDLE and before is State.ARMED:
            self.say("the pending write was cancelled, nothing was written")

    def _progress(self, event) -> None:
        if not event.total:
            self._said = -1
            return
        quarter = PARTS * event.done // event.total
        if event.done and quarter != self._said:
            self._said = quarter
            self.say(f"{event.stage}: block {event.done} of {event.total} confirmed by the stagebox")
