# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""The firmwares of one model: which one is chosen, which version of it is shown, and what the one button below them does.

The rule of the page: a button writes only what it names at that moment, on the box that was there when it was pressed, and only while
“Unplug all XLRs, keep USB” stands beside it. When a click becomes a write is decided in one_click.py; the words of the line are in
write_lines.py."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QFileDialog, QVBoxLayout, QWidget

from ..core.errors import ManagerError
from ..operations.choices import Choice, add_file, first_version, for_revision, versions_for
from ..operations.firmware import DOWNGRADE, POWER, SAFE_AUDIO, is_unfinished
from ..packages.levels import PROVEN
from . import theme, write_lines
from .firmware_table import FirmwareRow, FirmwareTable
from .one_click import CONTROLLER_UPDATE, OneClick, State
from .widgets import FitArea
from .write_bar import WriteBar
from .write_lines import Problem

ACCEPTED = frozenset({SAFE_AUDIO.id, POWER.id})
WRITE, AGAIN, CHECK, CHOOSE, UPDATE = "write", "again", "check", "choose", "update"


class FirmwarePanel(QWidget):
    review = Signal(object)             # Choice that is not proven: its checks are shown first, with their statements to tick
    update_wanted = Signal()            # this program has to be updated before it writes the chosen firmware
    terms_needed = Signal()             # the liability text was never accepted: it is shown instead of a write

    def __init__(self, services, one_click: OneClick):
        super().__init__()
        self.s, self.click = services, one_click
        self.device = self.record = self._definition = None
        self._problem: Problem | None = None
        self._pressed_box = None                    # key of the box on the page when the button was pressed
        self._chosen: dict[str, str] = {}           # name of the chosen firmware, by model
        self._picked: dict[str, str] = {}           # version the user took from the list, by name of the firmware
        self._held: dict[str, str] = {}             # version that was shown when an update came
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.table = FirmwareTable(self._connect_row)
        held = QWidget()
        inner = QVBoxLayout(held)
        inner.setContentsMargins(theme.MARGIN, 0, theme.MARGIN, theme.S3)
        inner.addWidget(self.table)
        self.area = FitArea(held)
        lay.addWidget(self.area)
        self.bar = WriteBar()
        self.bar.write.pressed.connect(self._remember_box)
        self.bar.write.fired.connect(self._act)
        self.bar.write.dropped.connect(self._dropped)
        self.bar.quiet.clicked.connect(lambda: self.click.leave())
        lay.addWidget(self.bar)
        one_click.moved.connect(self._show_bar)

    @property
    def model(self):
        """Definition of the model whose firmwares are shown, or None."""
        return self._definition

    @property
    def rows(self) -> list[FirmwareRow]:
        return self.table.rows

    def _connect_row(self, row: FirmwareRow) -> None:
        row.pressed.connect(lambda: self.choose(row.choice.name))
        row.stepped.connect(lambda step: self._step(row, step))
        row.versions_opened.connect(lambda: self.click.disarm("The list of versions was opened."))
        row.version_picked.connect(lambda version: self._pick(row.choice.name, version))

    # -- choice ----------------------------------------------------------------------------------

    @property
    def _free(self) -> bool:
        """Another firmware may be chosen: nothing waits or runs, and no complete write is still to be read."""
        return self.click.state is State.IDLE or self.click.state is State.ENDED and not (self.click.wrote and self.click.outcome.status == "ok")

    def choose(self, name: str) -> None:
        """By a press on the row or by the arrow keys. It only chooses."""
        if not self._free or not self._definition or name == self._chosen.get(self._definition.id):
            return
        self._chosen[self._definition.id] = name
        if self.click.state is State.ENDED:
            return self.click.leave()               # what was said about the other firmware is answered
        self.click.changed.emit()

    def _step(self, row: FirmwareRow, step: int) -> None:
        shown = [r for r in self.rows if not r.isHidden()]
        other = shown[max(0, min(shown.index(row) + step, len(shown) - 1))]
        self.choose(other.choice.name)
        if other.radio.isChecked():
            other.radio.setFocus()

    def _pick(self, name: str, version: str) -> None:
        self._held.pop(name, None)
        self._picked[name] = version            # dropped at once if its package went while the list was open
        if self._free:
            self._chosen[self._definition.id] = name
        self.click.changed.emit()

    def hold_versions(self) -> None:
        """An update is about to add versions. Every line stays on the one it shows, until the user takes another one from the list or
        starts the program again. It is not a choice of the user: it accepts nothing in his name."""
        for row in self.rows:
            if not row.isHidden() and row.choice and row.choice.version and row.choice.name not in self._picked:
                self._held[row.choice.name] = row.choice.version

    @staticmethod
    def _now(choice: Choice, firmwares) -> Choice | None:
        """The same firmware and version as it is on this computer now."""
        return next((c for versions in firmwares for c in versions if (c.name, c.version) == (choice.name, choice.version)),
                    None)

    @property
    def _retry_offered(self) -> bool:
        return self.click.state is State.ENDED and self.click.can_retry

    @property
    def _bound(self) -> bool:
        """The page belongs to the firmware of the current click."""
        return self._retry_offered or self.click.state in (State.CHECKING, State.ARMED, State.WRITING)

    def _unchanged(self, firmwares) -> bool:
        """The firmware of the current click is still there, with the same file and the same texts."""
        return self._now(self.click.choice, firmwares) == self.click.choice

    def _version_to_show(self, versions: tuple[Choice, ...], row: FirmwareRow) -> Choice:
        """The version of the current click or of the next try, the one the user took from the list, or that of `first_version`. A button
        writes what it names, so the version does not move to a new package while the mouse is on the row or on the button."""
        clicked, name = self.click.choice, versions[0].name
        if self._bound and clicked.name == name:
            return clicked
        wanted = self._picked.get(name)
        if not wanted:                              # held only as long as it fits the box
            wanted = next((c.version for c in versions if c.version == self._held.get(name) and self._fits(c)), None)
        on_it = row.underMouse() or self.bar.write.underMouse() and self._chosen.get(self._definition.id) == name
        if not wanted and on_it and row.choice and row.choice.name == name:
            wanted = row.choice.version
        return next((c for c in versions if c.version == wanted), None) or \
            first_version(tuple(filter(self._fits, versions)) or versions, self.s.registry, self._definition, self.device)

    def _fits(self, choice: Choice) -> bool:
        """Made for the connected stagebox: its model, revision and controller. Without one, everything can be looked at."""
        return not self.device or not choice.refusal(self.s.registry, self.device)

    # -- drawing ---------------------------------------------------------------------------------

    def show_model(self, definition, device, problem: Problem | None = None, revision=None) -> None:
        """`definition`: None if there is no model to show. `device` is the connected stagebox of this model, or None. `problem`: why
        nothing can be written now. `revision`: only what is made for it is listed. None: everything."""
        arrived = device and device.key != self._box
        if definition and definition.enabled and revision and not revision.supported and not problem:
            problem = Problem(f"No firmware for revision {revision.id} yet", tuple(x for x in (revision.note,) if x))
        self.device, self._definition, self._problem = device, definition, problem
        if not definition:
            self.record = None
            self.table.need(0)
            self.area.hide()
            return self._show_bar()
        self.record = self.s.state.device(device.key, definition.id) if device else self.s.state.only_device(definition.id)
        firmwares = for_revision(versions_for(self.s, definition), revision)
        # Both draw the page again, with the end of the click.
        if self.click.state is State.ARMED and not self._unchanged(firmwares):
            return self.click.end_unwritten("The firmware file was changed.")
        if self._retry_offered and not self._unchanged(firmwares):
            return self.click.withdraw_retry()
        there = {(c.name, c.version) for versions in firmwares for c in versions}
        self._picked = {name: v for name, v in self._picked.items() if (name, v) in there}      # gone is gone
        names = [versions[0].name for versions in firmwares]
        if self._bound or self.click.state is State.ENDED and self.click.choice.name in names and self.click.wrote:
            self._chosen[definition.id] = self.click.choice.name
        if self._chosen.get(definition.id) not in names:        # the first one with a file, and it stays: no jump later
            self._chosen[definition.id] = next((v[0].name for v in firmwares if any(c.ready for c in v)), names[0] if names else "")
        if arrived and not self._bound:             # only now: later, one that does not fit may be looked at, and says why
            chosen = next((v for v in firmwares if v[0].name == self._chosen[definition.id]), ())
            fitting = [v[0].name for v in firmwares if any(c.ready and self._fits(c) for c in v)]
            if fitting and not any(map(self._fits, chosen)):
                self._chosen[definition.id] = fitting[0]
        self.table.need(len(firmwares))
        self.area.setVisible(bool(firmwares))
        for versions, row in zip(firmwares, self.rows):
            c = self._version_to_show(versions, row)
            levels = {v.version: v.level(self.s.registry, definition, device) for v in versions if v.version}
            # From the first block to the end of the write the stagebox holds no complete firmware.
            row.show_choice(c, versions, levels, definition.model, None if self.click.writing else self.record)
            row.versions.setEnabled(len(versions) < 2 or (self._free or self.click.state is State.ARMED)
                                    and not (self._retry_offered and c.name == self.click.choice.name))
            row.set_chosen(c.name == self._chosen[definition.id])
        self.table.name_rows()
        self._show_bar()

    def _outdated(self, c: Choice) -> bool:
        """This program must not write `c`: there is a newer one. The way back and the end of a write that broke off stay open."""
        return bool(self.s.updates.required) and not c.is_original and not self._retry_offered and not is_unfinished(self.record)

    def _warning(self, c: Choice) -> str:
        if self._outdated(c):
            return "This version of ATSB Flasher is too old"
        return write_lines.warning(c, self.device, self.record, c.refusal(self.s.registry, self.device) if self.device else "")

    @property
    def _row(self) -> FirmwareRow | None:
        return next((r for r in self.rows if not r.isHidden() and r.choice.name == self._chosen.get(self._definition.id)), None) \
            if self._definition else None

    def _show_bar(self) -> None:
        click, bar, box = self.click, self.bar, self._definition
        busy = click.state in (State.CHECKING, State.WRITING)
        measured = click.writing and bool(click.progress.total)
        bar.show_progress(click.progress.done if measured else 0, click.progress.total if measured else 0, on=busy)
        if busy:
            bar.show_buttons(False)
            return bar.show_line(write_lines.writing(click) if click.writing else write_lines.checking(click))
        if click.state is State.ARMED:
            bar.show_buttons(False, "Cancel")
            return bar.show_line(write_lines.waiting(click, box))
        row = self._row
        kind = self._name_button(row.choice) if row else None
        if click.state is State.ENDED:
            offered = self._retry_offered or self._free and bool(row)
            bar.show_buttons(offered, "" if offered else "Done")
            return bar.show_line(write_lines.ended(click, box, offered, self._problem))
        bar.show_buttons(bool(row))
        if not row:                                 # hidden, and off as well
            bar.write.setEnabled(False)
        bar.show_line(write_lines.ready(box, self.device, row and row.choice, kind == CHOOSE, self._warning(row.choice) if row else "",
                                        self._problem, write_lines.unfinished(self.record)))

    def _name_button(self, c: Choice) -> str:
        """Name the button after what it does with the chosen firmware. Amber only if the click itself writes. Without a box, or with
        another one, there is nothing to press: only a write that broke off may be asked for again before the box is back."""
        proven = c.level(self.s.registry, self._definition, self.device) == PROVEN
        kind = AGAIN if self._retry_offered and c == self.click.choice else UPDATE if self._outdated(c) else CHOOSE if not c.ready else \
            WRITE if proven else CHECK
        words = {WRITE: (f"Write {c.version}", f"Write {c.label}"), AGAIN: ("Write again", f"Write {c.label} again"),
                 CHECK: (f"Check {c.version}…", f"Check {c.label}…"), CHOOSE: ("Select file…", f"Select file for {c.name}…"),
                 UPDATE: ("Update first…", f"Update ATSB Flasher before {c.label}…")}[kind]
        refused = self.device and c.refusal(self.s.registry, self.device)
        self.bar.write.aim((kind, c), *words, "primary" if kind in (WRITE, AGAIN) else "")
        self.bar.write.setEnabled(kind == UPDATE or not self._problem and not refused and (
            kind in (AGAIN, CHOOSE) or self._free and bool(self.device)))
        return kind

    # -- the button ------------------------------------------------------------------------------

    @property
    def _box(self) -> str | None:
        return self.device.key if self.device else None

    def _remember_box(self) -> None:
        self._pressed_box = self._box

    def _dropped(self, target) -> None:
        reason = "The page was closed." if not self.isVisible() else "The stagebox changed." if self._pressed_box != self._box else "The selection changed."
        self.click.end_unwritten(reason, target[1])

    def _act(self, target) -> None:
        """The button was pressed and released on the same `target`. The box belongs to the press too: another one, or none, was
        not on the page when the user decided."""
        kind, choice = target
        if not self.isVisible():                        # the live side or another page came between the press and the release
            return self.click.end_unwritten("The page was closed.", choice)
        if self._pressed_box != self._box:
            return self._dropped(target)
        if kind == UPDATE:
            return self.update_wanted.emit()
        if kind == CHOOSE:
            return self._choose_file(choice)
        if not self.s.terms_accepted:
            return self.terms_needed.emit()
        firmwares = versions_for(self.s, self._definition)
        if kind == AGAIN:                               # the same file as in the click that failed, or nothing
            return self.click.retry() if self._unchanged(firmwares) else self.click.withdraw_retry()
        now = self._now(choice, firmwares)
        if now and now.ready and now != choice:         # a damaged or missing file is refused by the operation, by name
            return self.click.end_unwritten("The firmware file was changed.", choice)
        if kind == CHECK or choice.level(self.s.registry, self._definition, self.device) != PROVEN:
            return self.review.emit(choice)
        # To take an older version from the list is the decision itself, whatever turns out to be in the stagebox.
        picked = self._picked.get(choice.name) == choice.version
        accepted = ACCEPTED | ({DOWNGRADE} if picked or choice.is_older(self.record) else set())
        accepted |= {CONTROLLER_UPDATE} if choice.updates_controller(self.device) else set()
        self.click.click(choice, accepted, self._box)

    def _choose_file(self, choice: Choice) -> None:
        kinds = f"Official update ({' '.join(f'*{x}' for x in choice.wanted.files)})" if choice.wanted else \
            f"Firmware package (*.json *{self.s.backends[self._definition.backend].image_suffix})"
        file, _ = QFileDialog.getOpenFileName(self, f"Select {choice.wanted.title}" if choice.wanted else f"Select the file for {choice.name}", "", kinds)
        if not file:
            return
        try:
            self.setFocus()                 # not back to the button, which now says “Write”
            add_file(self.s, choice, Path(file))
            self.click.leave()              # an earlier message about the file is answered
            self.click.changed.emit()
        except ManagerError as e:
            self.click.report(choice, e)
        except OSError as e:
            self.click.report(choice, ManagerError("PACKAGE_INVALID", str(e),
                                                   what=f"The file could not be copied: {e.strerror}."))
